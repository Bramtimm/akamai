import datetime
from decimal import Decimal

import polars as pl
from pydantic import BaseModel, ConfigDict

from .enums import Currency, PositionType, SecurityType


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

    ticker: str
    isin: str
    name: str | None = None


class Stock(Security):
    """Stock"""

    type: SecurityType = SecurityType.STOCK


class ETF(Security):
    """Exchange-Traded Fund"""

    type: SecurityType = SecurityType.ETF


class Position(BaseModel):
    """Loosely based on INVOPS OFX"""

    model_config = ConfigDict(frozen=True)

    security: Security
    held_in_account: str
    position_type: PositionType
    units: int
    unit_price: Decimal
    price_as_of: datetime.datetime
    opened_at: datetime.datetime
    closed_at: datetime.datetime | None = None
    currency: Currency
    edit: str

    @property
    def market_value(self) -> dict[Currency, Decimal]:
        """Calculate the market value of the position."""
        return {self.currency: self.units * self.unit_price}


class Portfolio(BaseModel):
    """Portfolio containing a list of positions."""

    account_id: str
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

    def show_positions(self) -> pl.DataFrame:
        """Returns a polars DataFrame of all positions in the portfolio."""

        positions = [
            position.model_dump(serialize_as_any=True) for position in self.positions
        ]
        return pl.DataFrame(positions).unnest("security")
