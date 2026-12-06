import pytest

from majsoulrpa.assets.protocol import liqi_pb2
from majsoulrpa.screens.match import (
    LiujuEvent,
    LiujuType,
    NewRoundEvent,
    StartMatchEvent,
)
from majsoulrpa.screens.match._action import decode_live_action
from majsoulrpa.screens.match._metadata import decode_match_metadata
from majsoulrpa.screens.match.store import MatchStateStore
from tests.screens.match._support import (
    SELF_ACCOUNT_ID,
    _auth_game,
    _live_discard_action,
    _live_new_round_action,
)


@pytest.mark.parametrize(
    ("start", "expected_step"),
    [(None, 0), (StartMatchEvent(action_step=0), 1)],
    ids=["without-start", "with-start"],
)
def test_initialize_rejects_inconsistent_opening_step(
    start: StartMatchEvent | None, expected_step: int
) -> None:
    metadata = decode_match_metadata(_auth_game(), SELF_ACCOUNT_ID)
    invalid, _, _ = decode_live_action(
        _live_new_round_action(step=1 - expected_step)
    )
    valid, _, _ = decode_live_action(
        _live_new_round_action(step=expected_step)
    )
    assert isinstance(invalid, NewRoundEvent)
    assert isinstance(valid, NewRoundEvent)
    store = MatchStateStore()

    with pytest.raises(ValueError, match=f"must be step {expected_step}"):
        store.initialize(metadata, start, invalid, None)

    assert store.state is None
    state = store.initialize(metadata, start, valid, None)
    assert state.round.events == (
        (valid,) if start is None else (start, valid)
    )


@pytest.mark.parametrize(
    "invalid_step", [1, 0, 3], ids=["duplicate", "rollback", "gap"]
)
def test_invalid_live_step_preserves_snapshot(invalid_step: int) -> None:
    metadata = decode_match_metadata(_auth_game(), SELF_ACCOUNT_ID)
    opening, _, _ = decode_live_action(_live_new_round_action(step=0, ju=1))
    assert isinstance(opening, NewRoundEvent)
    store = MatchStateStore()
    store.initialize(metadata, None, opening, None)
    discard, _, _ = decode_live_action(
        _live_discard_action(step=1, seat=1, tile="1m", moqie=False)
    )
    before = store.apply_event(discard, None)
    terminal = LiujuEvent(
        action_step=2, type=LiujuType.SIFENGLIANDA, seat=None
    )
    invalid = LiujuEvent(
        action_step=invalid_step, type=terminal.type, seat=None
    )

    diagnostic = f"Expected step 2, got {invalid_step}"
    with pytest.raises(ValueError, match=diagnostic):
        store.apply_event(invalid, None)

    assert store.state is before
    updated = store.apply_event(terminal, None)
    assert updated.version == before.version + 1
    assert updated.round.events == (*before.round.events, terminal)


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


def test_next_round_candidate_failure_preserves_finished_round() -> None:
    metadata = decode_match_metadata(_auth_game(), SELF_ACCOUNT_ID)
    opening, _, _ = decode_live_action(_live_new_round_action(step=0))
    assert isinstance(opening, NewRoundEvent)
    store = MatchStateStore()
    store.initialize(metadata, None, opening, None)
    terminal = store.apply_event(
        LiujuEvent(action_step=1, type=LiujuType.SIFENGLIANDA, seat=None),
        None,
    )
    next_round, specification, _ = decode_live_action(
        _live_new_round_action(
            step=0,
            ju=1,
            operation=liqi_pb2.OptionalOperationList(
                operation_list=[liqi_pb2.OptionalOperation(type=1)],
            ),
        )
    )
    assert specification is not None

    with pytest.raises(ValueError, match="Only the dealer can discard"):
        store.apply_event(next_round, specification)

    assert store.state is terminal
    updated = store.apply_event(next_round, None)
    assert updated.version == terminal.version + 1
    assert updated.round.generation == terminal.round.generation + 1
