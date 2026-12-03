import pytest

from python.akamai.schemas import Position


@pytest.fixture
def position_fixture():
    position_dict = {
        "security_id": "VOC",
        "held_in_account": "VOC",
        "position_type": "long",
        "units": 100,
        "unit_price": 10.0,
        "price_as_of": "1670-06-01T00:00:00",
        "currency": "EUR",
    }

    return position_dict


def test_position_schema(position_fixture: dict) -> None:
    position = Position(**position_fixture)

    assert position.security_id == "VOC"
    assert position.market_value == 100.0
