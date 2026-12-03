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
    def market_value(self) -> float:
        return self.units * self.unit_price


class PortFolio(BaseModel):
    """Portfolio containing a list of positions"""

    account_id: str
    positions: list[Position]
