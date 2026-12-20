from akamai.schemas import _from_row, _to_row


def test_to_row_and_from_row_roundtrip() -> None:
    nested = {"id": "1", "security": {"ticker": "VOC", "stock": {"company": "VOC"}}}

    row = _to_row(nested)

    assert row == {"id": "1", "security.ticker": "VOC", "security.stock.company": "VOC"}
    assert _from_row(row) == nested
