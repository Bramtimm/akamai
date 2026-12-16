import datetime
from decimal import Decimal
from typing import Literal

import polars as pl
from pydantic import BaseModel, ConfigDict

from .enums import (
    Currency,
    DataSource,
    PositionType,
    PriceType,
    SecurityType,
    TransactionType,
)


class CurrencyConversionRate(BaseModel):
    """Represents a currency conversion rate."""

    from_currency: Currency
    to_currency: Currency
    conversion_rate: Decimal
    conversion_rate_as_of: datetime.datetime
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

    type: SecurityType = SecurityType.STOCK


class ETF(Security):
    """Exchange-Traded Fund"""

    type: SecurityType = SecurityType.ETF


class Price(BaseModel):
    """Represents the price object"""

    model_config = ConfigDict(frozen=True)

    price: Decimal
    price_type: PriceType
    currency: Currency
    as_of: datetime.datetime


class PriceQuote(BaseModel):
    """Represents a price quote for a security."""

    security: Security
    price: Price


class Transaction(BaseModel):
    """Represents a financial transaction.

    For instance, buying or selling a security.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    security: Security
    transaction_date: datetime.datetime
    transaction_type: TransactionType
    data_source: DataSource


class Trade(Transaction):
    """Represents a trade, which is a specific type of transaction."""

    model_config = ConfigDict(frozen=True)

    transaction_type: Literal[TransactionType.BUY, TransactionType.SELL]
    units: int
    unit_price: Decimal
    currency: Currency


class Position(BaseModel):
    """Loosely based on INVOPS OFX"""

    security: Security
    held_in_account: str
    position_type: PositionType
    units: int
    price: Price
    acquisition_cost: Decimal
    opened_at: datetime.datetime
    closed_at: datetime.datetime | None = None
    currency: Currency
    data_source: DataSource

    @property
    def average_acquisition_cost(self) -> Decimal:
        """Calculate the average acquisition cost per unit."""
        return self.acquisition_cost / self.units

    @property
    def market_value(self) -> dict[Currency, Decimal]:
        """Calculate the market value of the position."""
        return {self.currency: self.units * self.price.price}

    @property
    def unrealized_gain_loss(self) -> dict[Currency, Decimal]:
        """Calculate the unrealized gain or loss of the position."""
        return {self.currency: (self.units * self.price.price) - self.acquisition_cost}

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
                price=trade.unit_price,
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


class Portfolio(BaseModel):
    """Portfolio containing a list of positions."""

    account_id: str
    transaction_ledger: list[Trade]
    positions: list[Position]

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

    def find_position(self, security: Security) -> Position | None:
        """Find a position by its security identifier."""
        for position in self.positions:
            if position.security == security:
                return position
        return None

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

        self.transaction_ledger.append(trade)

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

        positions = [
            position.model_dump(serialize_as_any=True, exclude={"price": {"currency"}})
            for position in self.positions
        ]
        df = pl.DataFrame(positions).unnest("security", "price")
        return df

    def show_transaction_ledger(self) -> pl.DataFrame:
        """Returns a polars DataFrame of the transaction ledger."""

        transactions = [
            trade.model_dump(serialize_as_any=True) for trade in self.transaction_ledger
        ]
        return pl.DataFrame(transactions).unnest("security")
