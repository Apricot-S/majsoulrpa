import pytest

from majsoulrpa.screens.match import LiujuEvent, LiujuType, NewRoundEvent
from majsoulrpa.screens.match._action import decode_live_action
from majsoulrpa.screens.match._metadata import decode_match_metadata
from majsoulrpa.screens.match.store import MatchStateStore
from tests.screens.match._support import (
    SELF_ACCOUNT_ID,
    _auth_game,
    _live_new_round_action,
)


def test_finished_round_rejects_another_event_and_accepts_next_round() -> None:
    metadata = decode_match_metadata(_auth_game(), SELF_ACCOUNT_ID)
    opening, _, _ = decode_live_action(_live_new_round_action(step=0))
    assert isinstance(opening, NewRoundEvent)
    store = MatchStateStore()
    store.initialize(metadata, None, opening, None)
    terminal = store.apply_event(
        LiujuEvent(action_step=1, type=LiujuType.SIFENGLIANDA, seat=None),
        None,
    )
    duplicate = LiujuEvent(
        action_step=2, type=LiujuType.SIFENGLIANDA, seat=None
    )

    with pytest.raises(ValueError, match="terminal round"):
        store.apply_event(duplicate, None)

    assert store.state is terminal
    next_round, _, _ = decode_live_action(_live_new_round_action(step=0, ju=1))
    updated = store.apply_event(next_round, None)
    assert updated.version == terminal.version + 1
    assert updated.round.generation == terminal.round.generation + 1
    assert updated.round.events == (next_round,)
