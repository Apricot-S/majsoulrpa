from dataclasses import replace

import pytest
from pydantic import JsonValue

from majsoulrpa.screens.match import (
    DapaiEvent,
    validate_seat,
    validate_tile,
)


def test_dapai_event_from_dict() -> None:
    event = DapaiEvent.from_dict(
        2,
        {
            "seat": 0,
            "tile": "9s",
            "moqie": False,
            "is_liqi": False,
            "is_wliqi": False,
            "doras": ["3p"],
        },
    )

    assert event == DapaiEvent(
        action_step=2,
        seat=validate_seat(0),
        tile=validate_tile("9s"),
        moqie=False,
        liqi=False,
        wliqi=False,
        dora_indicators=(validate_tile("3p"),),
    )


def test_dapai_event_limits_dora_indicators() -> None:
    data: dict[str, JsonValue] = {
        "seat": 0,
        "tile": "9s",
        "moqie": False,
        "is_liqi": False,
        "is_wliqi": False,
        "doras": [],
    }
    event = DapaiEvent.from_dict(2, data)
    assert event.dora_indicators == ()

    data["doras"] = ["3p"] * 5
    assert len(DapaiEvent.from_dict(2, data).dora_indicators) == 5

    data["doras"] = ["3p"] * 6
    with pytest.raises(ValueError, match="at most five"):
        DapaiEvent.from_dict(2, data)
    with pytest.raises(ValueError, match="at most five"):
        replace(event, dora_indicators=(validate_tile("3p"),) * 6)


@pytest.mark.parametrize(
    "data",
    [
        {
            "seat": 4,
            "tile": "9s",
            "moqie": False,
            "is_liqi": False,
            "is_wliqi": False,
            "doras": [],
        },
        {
            "seat": 0,
            "tile": "9s",
            "moqie": False,
            "is_liqi": True,
            "is_wliqi": True,
            "doras": [],
        },
    ],
)
def test_dapai_event_rejects_invalid_fields(
    data: dict[str, JsonValue],
) -> None:
    with pytest.raises((TypeError, ValueError)):
        DapaiEvent.from_dict(2, data)
