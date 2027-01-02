import re
from typing import Any

import polars as pl

TRANSACTION_LEDGER_UNNESTED_SCHEMA = pl.Schema(
    {
        "id": pl.String,
        "security.ticker": pl.String,
        "security.isin": pl.String,
        "security.name": pl.String,
        "security.type": pl.String,
        "transaction_date": pl.Datetime("us", time_zone="UTC"),
        "transaction_type": pl.String,
        "data_source": pl.String,
        "units": pl.Int64,
        "unit_price": pl.Decimal(38, 10),
        "currency": pl.String,
        "amount": pl.Decimal(38, 10),
    }
)


def _to_row(data: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    """Flatten nested dicts into dotted keys: {"security": {"isin": ..}} -> {"security.isin": ..}."""
    row: dict[str, Any] = {}
    for key, value in data.items():
        if isinstance(value, dict):
            row |= _to_row(value, f"{prefix}{key}.")
        else:
            row[f"{prefix}{key}"] = value
    return row


def _from_row(row: dict[str, Any]) -> dict[str, Any]:
    """Rebuild nested dicts from dotted keys: {"security.isin": ..} -> {"security": {"isin": ..}}."""
    nested: dict[str, Any] = {}
    for key, value in row.items():
        *parents, leaf = re.split(r"\.", key)
        node = nested
        for parent in parents:
            node = node.setdefault(parent, {})
        node[leaf] = value
    return nested
