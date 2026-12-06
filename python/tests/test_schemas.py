from decimal import Decimal

import polars as pl
import pytest
from akamai.enums import Currency
from akamai.schemas import Portfolio, Position
from polars.testing import assert_frame_equal


@pytest.fixture
def position_fixture():
    position_dict = {
        "security_id": "VOC",
        "symbol": "JPCOEN",
        "held_in_account": "VOC",
        "position_type": "long",
        "units": 100,
        "unit_price": Decimal("10.0"),
        "price_as_of": "1670-06-01T00:00:00",
        "currency": "Euro",
    }

    return position_dict


def test_position_schema(position_fixture: dict) -> None:
    position = Position(**position_fixture)

    assert position.security_id == "VOC"
    assert position.market_value[Currency.EUR] == Decimal("1000.0")


def test_portfolio_schema(position_fixture: dict) -> None:
    position = Position(**position_fixture)
    portfolio = Portfolio(account_id="VOC", positions=[position])

    assert portfolio.account_id == "VOC"
    assert portfolio.positions[0].security_id == "VOC"
    assert portfolio.total_market_value_per_currency[Currency.EUR] == Decimal("1000.0")


def test_show_positions(position_fixture: dict) -> None:
    position = Position(**position_fixture)
    portfolio = Portfolio(account_id="VOC", positions=[position])
    df = portfolio.show_positions()

    expected_df = pl.DataFrame([Position(**position_fixture).model_dump()])
    assert_frame_equal(df, expected_df)
