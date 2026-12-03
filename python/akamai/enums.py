from enum import StrEnum


class PositionType(StrEnum):
    LONG = "long"
    SHORT = "short"


class Currency(StrEnum):
    USD = "US dollar"
    EUR = "Euro"
