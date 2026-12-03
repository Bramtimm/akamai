import datetime

from pydantic import BaseModel, ConfigDict

from python.akamai.enums import Currency, PositionType


class Position(BaseModel):
    """Loosely based on INVOPS OFX"""

    model_config = ConfigDict(frozen=True)

    security_id: str
    held_in_account: str
    position_type: PositionType
    units: int
    unit_price: float
    price_as_of: datetime.datetime
    currency: Currency

    @property
    def market_value(self) -> dict[Currency, float]:
        """Calculate the market value of the position."""
        return {self.currency: self.units * self.unit_price}


class Portfolio(BaseModel):
    """Portfolio containing a list of positions."""

    account_id: str
    positions: list[Position]

    @property
    def total_market_value_per_currency(self) -> dict[Currency, float]:
        """Calculate the total market value of the portfolio grouped by currency."""
        market_values: dict[Currency, float] = {}
        for currency in {position.currency for position in self.positions}:
            market_values[currency] = sum(
                position.market_value[currency]
                for position in self.positions
                if position.currency == currency
            )

        return market_values
