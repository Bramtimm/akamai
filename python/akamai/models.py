import datetime
from decimal import Decimal
from typing import Annotated, Literal

import polars as pl
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, computed_field

from akamai import schemas
from akamai.schemas import _from_row, _to_row

from .enums import (
    Currency,
    DataSource,
    PositionType,
    PriceType,
    SecurityType,
    TransactionType,
)


def _as_utc(value: datetime.datetime) -> datetime.datetime:
    """Treat naive datetimes as UTC and convert aware ones to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=datetime.UTC)
    return value.astimezone(datetime.UTC)


UTCDatetime = Annotated[datetime.datetime, AfterValidator(_as_utc)]


class CurrencyConversionRate(BaseModel):
    """Represents a currency conversion rate."""

    from_currency: Currency
    to_currency: Currency
    conversion_rate: Decimal
    conversion_rate_as_of: UTCDatetime
    exchange: str

    def convert_currency(self, amount: Decimal) -> Decimal:
        """Convert an amount from the from_currency to the to_currency using the conversion rate."""
        return amount * self.conversion_rate


class CurrencyConversionRates(BaseModel):
    """Represents a collection of currency conversion rates."""

    conversion_rates: list[CurrencyConversionRate]

    def convert_currency(
        self, amount: Decimal, from_currency: Currency, to_currency: Currency
    ) -> Decimal:
        """Convert an amount from one currency to another using the available conversion rates."""
        for conversion_rate in self.conversion_rates:
            if (
                conversion_rate.from_currency == from_currency
                and conversion_rate.to_currency == to_currency
            ):
                return conversion_rate.convert_currency(amount)

        raise ValueError(
            f"No conversion rate found for {from_currency} to {to_currency}"
        )


class Security(BaseModel):
    """Financial Security"""

    model_config = ConfigDict(frozen=True)

    ticker: str
    isin: str
    name: str | None = None


class Stock(Security):
    """Stock"""

    type: Literal[SecurityType.STOCK] = SecurityType.STOCK


class ETF(Security):
    """Exchange-Traded Fund"""

    type: Literal[SecurityType.ETF] = SecurityType.ETF


# Any concrete security; pydantic picks the child class from the "type" field.
# Add new Security subclasses here.
AnySecurity = Annotated[Stock | ETF, Field(discriminator="type")]


class Price(BaseModel):
    """Represents the price object"""

    model_config = ConfigDict(frozen=True)

    amount: Decimal
    price_type: PriceType
    currency: Currency
    as_of: UTCDatetime


class PriceQuote(BaseModel):
    """Represents a price quote for a security."""

    security: AnySecurity
    price: Price


class Transaction(BaseModel):
    """Represents a financial transaction.

    For instance, buying or selling a security.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    transaction_date: UTCDatetime
    transaction_type: TransactionType
    data_source: DataSource
    currency: Currency

    @property
    def cash_balance_effect(self) -> Decimal:
        """Calculate the cash balance change for the transaction."""
        return Decimal(0)


class CashTransaction(Transaction):
    """Represents a cash transaction, which is a specific type of transaction."""

    transaction_type: Literal[TransactionType.DEPOSIT, TransactionType.WITHDRAWAL]
    amount: Decimal

    @property
    def cash_balance_effect(self) -> Decimal:
        """Calculate the cash balance change for the cash transaction."""
        if self.transaction_type == TransactionType.DEPOSIT:
            return self.amount
        elif self.transaction_type == TransactionType.WITHDRAWAL:
            return -self.amount
        return Decimal(0)


class Trade(Transaction):
    """Represents a trade, which is a specific type of transaction."""

    model_config = ConfigDict(frozen=True)

    security: AnySecurity
    transaction_type: Literal[TransactionType.BUY, TransactionType.SELL]
    units: int
    unit_price: Decimal

    @computed_field
    @property
    def amount(self) -> Decimal:
        """Calculate the total amount of the trade."""
        return self.units * self.unit_price

    @property
    def cash_balance_effect(self) -> Decimal:
        """Calculate the cash charge for the trade."""
        if self.transaction_type == TransactionType.BUY:
            return -(self.units * self.unit_price)
        elif self.transaction_type == TransactionType.SELL:
            return self.units * self.unit_price
        return Decimal(0)


# Union type for any transaction, used for type hinting and discriminated unions.
AnyTransaction = Annotated[
    CashTransaction | Trade, Field(discriminator="transaction_type")
]


class Position(BaseModel):
    """Loosely based on INVOPS OFX"""

    security: AnySecurity
    held_in_account: str
    position_type: PositionType
    units: int
    price: Price
    acquisition_cost: Decimal
    opened_at: UTCDatetime
    closed_at: UTCDatetime | None = None
    currency: Currency
    data_source: DataSource

    @property
    def average_acquisition_cost(self) -> Decimal:
        """Calculate the average acquisition cost per unit."""
        return self.acquisition_cost / self.units

    @property
    def market_value(self) -> dict[Currency, Decimal]:
        """Calculate the market value of the position."""
        return {self.currency: self.units * self.price.amount}

    @property
    def unrealized_gain_loss(self) -> dict[Currency, Decimal]:
        """Calculate the unrealized gain or loss of the position."""
        return {self.currency: (self.units * self.price.amount) - self.acquisition_cost}

    def apply_quote(self, price_quote: PriceQuote):
        """Apply a new price quote to the position."""
        if price_quote.security.isin != self.security.isin:
            raise ValueError(
                "Price quote does not match the security of this position."
            )
        if price_quote.price.currency != self.currency:
            raise ValueError(
                "Price quote currency does not match the position currency."
            )
        if price_quote.price.as_of < self.price.as_of:
            return
        self.price = price_quote.price

    def adjust_position(self, trade: Trade):
        if trade.transaction_type == TransactionType.BUY:
            self.units = self.units + trade.units
            self.acquisition_cost = self.acquisition_cost + (
                trade.units * trade.unit_price
            )
        elif trade.transaction_type == TransactionType.SELL:
            self.units = self.units - trade.units
            self.acquisition_cost = self.acquisition_cost - (
                trade.units * self.average_acquisition_cost
            )

    @classmethod
    def from_trade(cls, trade: Trade, account_id: str) -> "Position":
        return cls(
            security=trade.security,
            held_in_account=account_id,
            position_type=PositionType.LONG
            if trade.transaction_type == TransactionType.BUY
            else PositionType.SHORT,
            units=trade.units,
            price=Price(
                amount=trade.unit_price,
                price_type=PriceType.MARKET,
                currency=trade.currency,
                as_of=trade.transaction_date,
            ),
            acquisition_cost=trade.units * trade.unit_price,
            opened_at=trade.transaction_date,
            closed_at=None,
            currency=trade.currency,
            data_source=trade.data_source,
        )


class CashPosition(BaseModel):
    """Represents a cash position in the portfolio."""

    model_config = ConfigDict(frozen=True)
    account_id: str
    currency: Currency
    amount: Decimal


class TransactionLedger(BaseModel):
    transactions: list[AnyTransaction] = []

    @property
    def transactions_df(self) -> pl.DataFrame:
        return pl.DataFrame(
            [
                _to_row(trade.model_dump(serialize_as_any=True))
                for trade in self.transactions
            ],
            schema=schemas.TRANSACTION_LEDGER_UNNESTED_SCHEMA,
        )

    def cash_balances(self) -> dict[Currency, Decimal]:
        balances: dict[Currency, Decimal] = {}
        for transaction in self.transactions:
            balances.setdefault(transaction.currency, Decimal("0"))
            balances[transaction.currency] += transaction.cash_balance_effect
        return balances

    def add_transaction(self, transaction: AnyTransaction) -> None:
        self.transactions.append(transaction)

    def show_transactions(self) -> pl.DataFrame:
        """Returns a polars DataFrame of the transactions."""

        return self.transactions_df

    def save_parquet(self, file_path: str) -> None:
        self.transactions_df.write_parquet(file_path)

    @classmethod
    def from_parquet(cls, file_path: str) -> "TransactionLedger":
        df = pl.read_parquet(file_path)

        return cls.model_validate(
            {"transactions": [_from_row(row) for row in df.to_dicts()]}
        )


class Portfolio(BaseModel):
    """Portfolio containing a list of positions."""

    account_id: str
    transaction_ledger: TransactionLedger
    positions: list[Position]

    @property
    def cash_positions(self) -> list[CashPosition]:
        """Return the list of cash positions in currency in the portfolio."""

        return [
            CashPosition(account_id=self.account_id, currency=currency, amount=amount)
            for currency, amount in self.transaction_ledger.cash_balances().items()
        ]

    @property
    def total_market_value_per_currency(self) -> dict[Currency, Decimal]:
        """Calculate the total market value of the portfolio grouped by currency."""
        market_values: dict[Currency, Decimal] = {}
        for currency in {position.currency for position in self.positions}:
            market_values[currency] = sum(
                (
                    position.market_value[currency]
                    for position in self.positions
                    if position.currency == currency
                ),
                Decimal("0"),
            )

        return market_values

    def find_position(self, security: AnySecurity) -> Position | None:
        """Find a position by its security identifier."""
        for position in self.positions:
            if position.security == security:
                return position
        return None

    def add_cash_transaction(self, cash_transaction: CashTransaction) -> None:
        """Add a cash transaction to the transaction ledger."""

        self.transaction_ledger.add_transaction(cash_transaction)

    def add_trade(self, trade: Trade) -> None:
        """Add a trade to the transaction ledger."""

        position = self.find_position(trade.security)

        if trade.transaction_type == TransactionType.BUY:
            if position is not None:
                position.adjust_position(trade)
            else:
                self.positions.append(
                    Position.from_trade(trade, account_id=self.account_id)
                )
        elif trade.transaction_type == TransactionType.SELL:
            if position is not None:
                position.adjust_position(trade)
            else:
                raise ValueError("Cannot sell a security that is not in the portfolio.")

        self.transaction_ledger.add_transaction(trade)

    def total_market_value_in_currency(
        self, currency: Currency, currency_conversion_rates: CurrencyConversionRates
    ) -> dict[Currency, Decimal]:
        """Calculate the total market value of the portfolio in a specific currency."""

        market_value: Decimal = Decimal("0")

        for curr in self.total_market_value_per_currency.keys():
            if curr != currency:
                market_value += currency_conversion_rates.convert_currency(
                    self.total_market_value_per_currency[curr], curr, currency
                )
            else:
                market_value += self.total_market_value_per_currency[curr]

        return {currency: market_value}

    @property
    def total_unrealized_gains_per_currency(self) -> dict[Currency, Decimal]:
        """Calculate the total unrealized gains of the portfolio per currency."""

        unrealized_gains: dict[Currency, Decimal] = {}

        for position in self.positions:
            gain = position.unrealized_gain_loss
            if gain is not None:
                if position.currency not in unrealized_gains:
                    unrealized_gains[position.currency] = Decimal("0")
                unrealized_gains[position.currency] += gain[position.currency]

        return unrealized_gains

    def show_positions(self) -> pl.DataFrame:
        """Returns a polars DataFrame of all positions in the portfolio."""

        return pl.DataFrame(
            [
                _to_row(position.model_dump(serialize_as_any=True))
                for position in self.positions
            ]
        )

    @classmethod
    def from_transaction_ledger(
        cls, transaction_ledger: TransactionLedger, account_id: str
    ) -> "Portfolio":
        """Create a Portfolio instance from a TransactionLedger."""
        portfolio = cls(
            account_id=account_id,
            transaction_ledger=TransactionLedger(transactions=[]),
            positions=[],
        )
        for transaction in sorted(
            transaction_ledger.transactions, key=lambda t: t.transaction_date
        ):
            if isinstance(transaction, Trade):
                portfolio.add_trade(transaction)
            elif isinstance(transaction, CashTransaction):
                portfolio.add_cash_transaction(transaction)

        return portfolio
