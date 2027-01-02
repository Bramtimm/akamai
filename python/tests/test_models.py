import datetime
from decimal import Decimal

import pytest
from akamai.enums import Currency, DataSource, PriceType, TransactionType
from akamai.models import (
    ETF,
    CashTransaction,
    CurrencyConversionRate,
    CurrencyConversionRates,
    Portfolio,
    Position,
    Price,
    PriceQuote,
    Stock,
    Trade,
    TransactionLedger,
)


@pytest.fixture
def trade_fixture():
    trade_dict = {
        "id": "1",
        "security": {
            "ticker": "VOC",
            "isin": "VOC123",
            "name": "VOC Company",
            "type": "stock",
        },
        "transaction_date": "1670-06-01T00:00:00",
        "units": 100,
        "unit_price": Decimal("10.0"),
        "currency": "Euro",
        "data_source": "manual",
        "transaction_type": "buy",
    }

    return trade_dict


@pytest.fixture
def portfolio_fixture(trade_fixture: dict) -> Portfolio:
    trade = Trade(**trade_fixture)
    portfolio = Portfolio(
        account_id="VOC", positions=[], transaction_ledger=TransactionLedger()
    )
    portfolio.add_trade(trade)
    return portfolio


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


def test_trade_schema(trade_fixture: dict) -> None:
    trade = Trade(**trade_fixture)

    assert trade.security.ticker == "VOC"
    assert trade.units == 100


def test_portfolio_schema(trade_fixture: dict) -> None:
    trade = Trade(**trade_fixture)
    portfolio = Portfolio(
        account_id="VOC", positions=[], transaction_ledger=TransactionLedger()
    )
    portfolio.add_trade(trade)

    assert portfolio.account_id == "VOC"
    assert portfolio.positions[0].security.ticker == "VOC"
    assert portfolio.total_market_value_per_currency[Currency.EUR] == Decimal("1000.0")


def test_show_positions(trade_fixture: dict) -> None:
    trade = Trade(**trade_fixture)
    portfolio = Portfolio(
        account_id="VOC", positions=[], transaction_ledger=TransactionLedger()
    )
    portfolio.add_trade(trade)
    df = portfolio.show_positions()

    assert df.height == 1
    assert df["security.ticker"][0] == "VOC"
    assert df["security.type"][0] == "stock"
    assert df["units"][0] == 100
    assert df["price.amount"][0] == Decimal("10.0")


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
    trade_fixture: dict, currency_conversion_rate_fixture: CurrencyConversionRate
) -> None:
    position = Position.from_trade(Trade(**trade_fixture), account_id="VOC")
    trade_dollar_data = trade_fixture.copy()
    trade_dollar_data["currency"] = Currency.USD
    position_dollar = Position.from_trade(Trade(**trade_dollar_data), account_id="VOC")

    portfolio = Portfolio(
        account_id="VOC",
        positions=[position, position_dollar],
        transaction_ledger=TransactionLedger(),
    )
    conversion_rates = CurrencyConversionRates(
        conversion_rates=[currency_conversion_rate_fixture]
    )

    total_market_value = portfolio.total_market_value_in_currency(
        Currency.EUR, currency_conversion_rates=conversion_rates
    )
    assert total_market_value[Currency.EUR] == Decimal("2500.0")


def test_apply_quote(trade_fixture) -> None:
    position = Position.from_trade(Trade(**trade_fixture), account_id="VOC")
    new_price = Decimal("15.0")
    new_date = datetime.datetime(year=2026, month=1, day=1, tzinfo=datetime.UTC)
    position.apply_quote(
        PriceQuote(
            security=position.security,
            price=Price(
                amount=new_price,
                price_type=PriceType.MARKET,
                currency=position.currency,
                as_of=new_date,
            ),
        )
    )

    assert position.price.amount == new_price
    assert position.price.as_of == new_date


def test_apply_quote_on_wrong_security(portfolio_fixture) -> None:

    quote = PriceQuote(
        security=ETF(ticker="EIC", isin="EIC123"),
        price=Price(
            amount=Decimal("15.0"),
            price_type=PriceType.MARKET,
            currency=portfolio_fixture.positions[0].currency,
            as_of=datetime.datetime(year=2026, month=1, day=1, tzinfo=datetime.UTC),
        ),
    )

    with pytest.raises(ValueError):
        portfolio_fixture.positions[0].apply_quote(quote)


def test_show_transactions(portfolio_fixture: Portfolio) -> None:
    df = portfolio_fixture.transaction_ledger.show_transactions()

    assert df.height == 1
    assert "security.ticker" in df.columns
    assert df["security.ticker"][0] == "VOC"


def test_ledger_parquet_roundtrip(
    portfolio_fixture: Portfolio, trade_fixture: dict, tmp_path
) -> None:
    etf_trade = trade_fixture | {
        "id": "2",
        "security": {"ticker": "EIC", "isin": "EIC123", "type": "etf"},
    }
    portfolio_fixture.add_trade(Trade.model_validate(etf_trade))
    ledger = portfolio_fixture.transaction_ledger
    file_path = str(tmp_path / "ledger.parquet")

    ledger.save_parquet(file_path)

    loaded = TransactionLedger.from_parquet(file_path)
    assert loaded == ledger
    assert [type(t.security) for t in loaded.transactions if isinstance(t, Trade)] == [
        Stock,
        ETF,
    ]


def test_portfolio_from_transaction_ledger(trade_fixture: dict) -> None:
    ledger = TransactionLedger(transactions=[Trade(**trade_fixture)])

    portfolio = Portfolio.from_transaction_ledger(ledger, account_id="VOC")

    assert portfolio.positions[0].units == 100
    assert portfolio.transaction_ledger == ledger


def test_adding_cash_deposit(portfolio_fixture: Portfolio) -> None:
    deposit = CashTransaction(
        id="1",
        transaction_date=datetime.datetime(
            year=2026, month=1, day=1, tzinfo=datetime.UTC
        ),
        transaction_type=TransactionType.DEPOSIT,
        data_source=DataSource.MANUAL,
        currency=Currency.USD,
        amount=Decimal("1000.0"),
    )
    portfolio_fixture.add_cash_transaction(deposit)
    cash_balances = portfolio_fixture.transaction_ledger.cash_balances()
    assert cash_balances[Currency.USD] == Decimal("1000.0")
