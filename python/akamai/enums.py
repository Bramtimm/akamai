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


class TransactionType(StrEnum):
    BUY = "buy"
    SELL = "sell"


class DataSource(StrEnum):
    MANUAL = "manual"
