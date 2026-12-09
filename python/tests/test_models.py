from decimal import Decimal

import polars as pl
import pytest
from akamai.enums import Currency
from akamai.models import (
    CurrencyConversionRate,
    CurrencyConversionRates,
    Portfolio,
    Position,
)
from polars.testing import assert_frame_equal


@pytest.fixture
def position_fixture():
    position_dict = {
        "security": {
            "ticker": "VOC",
            "isin": "VOC123",
            "name": "VOC Company",
            "type": "stock",
        },
        "opened_at": "1670-06-01T00:00:00",
        "held_in_account": "VOC",
        "position_type": "long",
        "units": 100,
        "unit_price": Decimal("10.0"),
        "price_as_of": "1670-06-01T00:00:00",
        "currency": "Euro",
        "edit": "manual",
    }

    return position_dict


@pytest.fixture
def currency_conversion_rate_fixture() -> CurrencyConversionRate:
    currency_conversion_rate_fixture = {
        "from_currency": "US dollar",
        "to_currency": "Euro",
        "conversion_rate": Decimal("1.5"),
        "conversion_rate_as_of": "1670-06-05T20:22:00",
        "exchange": "Amsterdam",
    }

    return CurrencyConversionRate(**currency_conversion_rate_fixture)


def test_position_schema(position_fixture: dict) -> None:
    position = Position(**position_fixture)

    assert position.security.ticker == "VOC"
    assert position.market_value[Currency.EUR] == Decimal("1000.0")


def test_portfolio_schema(position_fixture: dict) -> None:
    position = Position(**position_fixture)
    portfolio = Portfolio(account_id="VOC", positions=[position])

    assert portfolio.account_id == "VOC"
    assert portfolio.positions[0].security.ticker == "VOC"
    assert portfolio.total_market_value_per_currency[Currency.EUR] == Decimal("1000.0")


def test_show_positions(position_fixture: dict) -> None:
    position = Position(**position_fixture)
    portfolio = Portfolio(account_id="VOC", positions=[position])
    df = portfolio.show_positions()

    expected_df = pl.DataFrame(
        [Position(**position_fixture).model_dump(serialize_as_any=True)]
    ).unnest("security")
    assert_frame_equal(df, expected_df)


def test_currency_conversion(
    currency_conversion_rate_fixture: CurrencyConversionRate,
) -> None:

    amount = Decimal("100.0")

    converted_amount = currency_conversion_rate_fixture.convert_currency(amount)
    assert converted_amount == Decimal("150.0")


def test_currency_conversion_rates(
    currency_conversion_rate_fixture: CurrencyConversionRate,
) -> None:
    conversion_rates = CurrencyConversionRates(
        conversion_rates=[currency_conversion_rate_fixture]
    )

    amount = Decimal("100.0")
    converted_amount = conversion_rates.convert_currency(
        amount, from_currency=Currency.USD, to_currency=Currency.EUR
    )
    assert converted_amount == Decimal("150.0")


def test_total_market_value_in_currency(
    position_fixture: dict, currency_conversion_rate_fixture: CurrencyConversionRate
) -> None:
    position = Position(**position_fixture)
    position_dollar_data = position_fixture.copy()
    position_dollar_data["currency"] = Currency.USD
    position_dollar = Position(**position_dollar_data)

    portfolio = Portfolio(account_id="VOC", positions=[position, position_dollar])
    conversion_rates = CurrencyConversionRates(
        conversion_rates=[currency_conversion_rate_fixture]
    )

    total_market_value = portfolio.total_market_value_in_currency(
        Currency.EUR, currency_conversion_rates=conversion_rates
    )
    assert total_market_value[Currency.EUR] == Decimal("2500.0")
