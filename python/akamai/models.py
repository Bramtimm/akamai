import datetime
from decimal import Decimal

import polars as pl
from pydantic import BaseModel, ConfigDict

from .enums import Currency, PositionType


class Position(BaseModel):
    """Loosely based on INVOPS OFX"""

    model_config = ConfigDict(frozen=True)

    security_id: str
    symbol: str
    held_in_account: str
    position_type: PositionType
    units: int
    unit_price: Decimal
    price_as_of: datetime.datetime
    currency: Currency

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

    def show_positions(self) -> pl.DataFrame:
        """Returns a polars DataFrame of all positions in the portfolio."""
        return pl.DataFrame([position.model_dump() for position in self.positions])


class CurrencyConversion(BaseModel):
    """Represents a currency conversion rate."""

    from_currency: Currency
    to_currency: Currency
    conversion_rate: Decimal
    conversion_rate_as_of: datetime.datetime
    exchange: str
