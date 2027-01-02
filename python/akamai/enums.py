from enum import StrEnum


class PositionType(StrEnum):
    LONG = "long"
    SHORT = "short"


class SecurityType(StrEnum):
    STOCK = "stock"
    ETF = "etf"


class Currency(StrEnum):
    USD = "US dollar"
    EUR = "Euro"
    GBX = "British Penny Sterling"


class TransactionType(StrEnum):
    BUY = "buy"
    SELL = "sell"
    DEPOSIT = "deposit"
    WITHDRAWAL = "withdrawal"


class PriceType(StrEnum):
    MARKET = "market"


class DataSource(StrEnum):
    MANUAL = "manual"
