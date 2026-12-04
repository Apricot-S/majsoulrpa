import pytest

from majsoulrpa.screens.match import (
    ChiEvent,
    LiqiSuccess,
    validate_seat,
    validate_tile,
)


def test_chi_event_decodes_action_chi_peng_gang() -> None:
    event = ChiEvent.from_dict(
        3,
        {
            "seat": 1,
            "type": 0,
            "tiles": ["2m", "3m", "1m"],
            "froms": [1, 1, 0],
            "liqi": {
                "seat": 0,
                "score": 24000,
                "liqibang": 1,
                "failed": False,
            },
        },
    )

    assert event == ChiEvent(
        action_step=3,
        seat=validate_seat(1),
        from_seat=validate_seat(0),
        tile=validate_tile("1m"),
        consumed=(
            validate_tile("2m"),
            validate_tile("3m"),
        ),
        liqi_success=LiqiSuccess(
            seat=validate_seat(0),
            score=24000,
            liqibang=1,
            failed=False,
        ),
    )


def test_chi_event_preserves_red_five_in_consumed_tiles() -> None:
    event = ChiEvent.from_dict(
        3,
        {
            "seat": 0,
            "type": 0,
            "tiles": ["4p", "0p", "6p"],
            "froms": [0, 0, 3],
        },
    )

    assert event.from_seat == 3
    assert event.tile == "6p"
    assert event.consumed == ("4p", "0p")


@pytest.mark.parametrize(
    ("froms", "diagnostic"),
    [
        ([0, 2, 3], "first two chi tiles"),
        ([0, 0, 0], "different players"),
    ],
    ids=["foreign-consumed-tile", "self-claimed-discard"],
)
def test_chi_event_rejects_inconsistent_sources(
    froms: list[int], diagnostic: str
) -> None:
    with pytest.raises(ValueError, match=diagnostic):
        ChiEvent.from_dict(
            3,
            {
                "seat": 0,
                "type": 0,
                "tiles": ["4p", "0p", "6p"],
                "froms": [*froms],
            },
        )


def test_chi_event_rejects_tiles_that_do_not_form_a_sequence() -> None:
    with pytest.raises(ValueError, match="sequence"):
        ChiEvent.from_dict(
            3,
            {
                "seat": 1,
                "type": 0,
                "tiles": ["2m", "4m", "1m"],
                "froms": [1, 1, 0],
            },
        )
