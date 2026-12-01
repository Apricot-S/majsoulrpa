from dataclasses import FrozenInstanceError, replace

import pytest

from majsoulrpa.screens.match import (
    Angang,
    Babei,
    Chi,
    Daminggang,
    Dapai,
    Fulu,
    Jiagang,
    MatchOrigin,
    MatchPlayer,
    MatchRank,
    MatchState,
    NewRoundEvent,
    Peng,
    RoundState,
    validate_seat,
    validate_tile,
)


def _round_state(player_count: int = 4) -> RoundState:
    event = NewRoundEvent(
        action_step=0,
        chang=0,
        ju=validate_seat(0),
        ben=0,
        liqibang=0,
        dora_indicators=(validate_tile("1p"),),
        left_tile_count=69,
        scores=(25000,) * player_count,
        shoupai=(validate_tile("1m"),) * 13,
        zimopai=None,
    )
    return RoundState(
        generation=1,
        step=0,
        chang=event.chang,
        ju=event.ju,
        ben=event.ben,
        liqibang=event.liqibang,
        dora_indicators=event.dora_indicators,
        left_tile_count=event.left_tile_count,
        scores=event.scores,
        shoupai=event.shoupai,
        zimopai=event.zimopai,
        he=((),) * player_count,
        fulu=((),) * player_count,
        babei=((),) * player_count,
        liqi=(False,) * player_count,
        wliqi=(False,) * player_count,
        first_draw=(True,) * player_count,
        yifa=(False,) * player_count,
        lingshang_zimo=(False,) * player_count,
        pending_action_target=None,
        operation_candidates=None,
        events=(event,),
    )


def _match_state(player_count: int = 4) -> MatchState:
    players = tuple(
        MatchPlayer(
            seat=validate_seat(seat),
            account_id=100001 + seat,
            name=f"synthetic-player-{seat}",
            level4=MatchRank(id=10101, score=0),
            level3=MatchRank(id=20101, score=0),
        )
        for seat in range(player_count)
    )
    return MatchState(
        version=1,
        match_id="synthetic-match-id",
        origin=MatchOrigin.FRIENDLY,
        origin_id=12345,
        self_seat=validate_seat(0),
        players=players,
        round=_round_state(player_count),
    )


class TestRoundState:
    def test_liqi_and_wliqi_must_not_both_be_true_for_the_same_seat(
        self,
    ) -> None:
        state = _round_state()
        liqi = (True, False, False, False)
        wliqi = (False, True, False, False)

        updated = replace(state, liqi=liqi, wliqi=wliqi)

        assert updated.liqi == liqi
        assert updated.wliqi == wliqi
        with pytest.raises(ValueError, match="liqi and wliqi"):
            replace(updated, wliqi=liqi)

    @pytest.mark.parametrize("player_count", [3, 4])
    def test_accepts_last_participant_as_dealer_and_pending_target(
        self, player_count: int
    ) -> None:
        state = _round_state(player_count)
        last_seat = validate_seat(player_count - 1)
        target = (last_seat, validate_tile("4z"))

        updated = replace(state, ju=last_seat, pending_action_target=target)

        assert updated.ju == last_seat
        assert updated.pending_action_target == target

    def test_three_player_round_rejects_fourth_seat(self) -> None:
        state = _round_state(3)

        with pytest.raises(ValueError, match="ju"):
            replace(state, ju=validate_seat(3))
        with pytest.raises(ValueError, match="pending_action_target"):
            replace(
                state,
                pending_action_target=(validate_seat(3), validate_tile("4z")),
            )

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("chang", -1),
            ("chang", 3),
            ("ben", -1),
            ("liqibang", -1),
            ("left_tile_count", -1),
            ("left_tile_count", 70),
        ],
    )
    def test_rejects_round_metadata_outside_event_ranges(
        self, field: str, value: int
    ) -> None:
        state = _round_state()

        with pytest.raises(ValueError, match=field):
            replace(state, **{field: value})

    @pytest.mark.parametrize("count", [0, 6])
    def test_rejects_invalid_dora_count(self, count: int) -> None:
        state = _round_state()

        with pytest.raises(ValueError, match="dora_indicators"):
            replace(state, dora_indicators=(validate_tile("1p"),) * count)

    def test_accepts_round_metadata_boundaries(self) -> None:
        state = _round_state()

        updated = replace(
            state,
            chang=2,
            ben=100,
            liqibang=100,
            left_tile_count=0,
            dora_indicators=(validate_tile("1p"),) * 5,
            scores=(-1000, 25000, 25000, 51000),
        )

        assert updated.chang == 2
        assert updated.ben == 100
        assert updated.liqibang == 100
        assert updated.left_tile_count == 0
        assert len(updated.dora_indicators) == 5
        assert updated.scores[0] == -1000
        assert updated.pending_action_target is None

    @pytest.mark.parametrize(
        ("field", "value", "message"),
        [
            ("generation", 0, "generation"),
            ("step", -1, "nonnegative"),
            ("step", 1, "final event"),
        ],
    )
    def test_preserves_generation_and_step_validation(
        self, field: str, value: int, message: str
    ) -> None:
        state = _round_state()

        with pytest.raises(ValueError, match=message):
            replace(state, **{field: value})

    def test_requires_an_event_at_the_current_step(self) -> None:
        state = _round_state()

        with pytest.raises(ValueError, match="final event"):
            replace(state, events=())

    @pytest.mark.parametrize(
        "field",
        [
            "scores",
            "he",
            "fulu",
            "babei",
            "liqi",
            "wliqi",
            "first_draw",
            "yifa",
            "lingshang_zimo",
        ],
    )
    def test_seat_collections_must_match_player_count(
        self, field: str
    ) -> None:
        state = _round_state()

        with pytest.raises(ValueError, match="seat collections"):
            replace(state, **{field: ()})


class TestMatchState:
    def test_self_seat_must_be_human_but_other_seats_can_be_cpu(self) -> None:
        state = _match_state()
        cpu = replace(state.players[1], name="")
        players = (state.players[0], cpu, *state.players[2:])

        updated = replace(state, players=players)

        assert updated.players[1].is_cpu
        with pytest.raises(ValueError, match=r"Self seat.*human"):
            replace(updated, self_seat=cpu.seat)

    @pytest.mark.parametrize("field", ["version", "origin_id"])
    def test_requires_positive_version_and_origin_id(self, field: str) -> None:
        state = _match_state()

        with pytest.raises(ValueError, match="positive"):
            replace(state, **{field: 0})

    def test_requires_match_identity(self) -> None:
        state = _match_state()

        with pytest.raises(ValueError, match="Match ID"):
            replace(state, match_id="")

    def test_players_must_be_in_seat_order(self) -> None:
        state = _match_state()

        with pytest.raises(ValueError, match="ordered by seat"):
            replace(state, players=tuple(reversed(state.players)))

    def test_player_account_ids_must_be_unique(self) -> None:
        state = _match_state()
        duplicate = replace(
            state.players[1], account_id=state.players[0].account_id
        )

        with pytest.raises(ValueError, match="account IDs must be unique"):
            replace(
                state,
                players=(state.players[0], duplicate, *state.players[2:]),
            )

    def test_player_count_and_round_count_must_agree(self) -> None:
        state = _match_state()

        with pytest.raises(ValueError, match="three or four"):
            replace(state, players=state.players[:2])
        with pytest.raises(ValueError, match="equal lengths"):
            replace(state, round=_round_state(3))

    def test_three_player_match_rejects_fourth_self_seat(self) -> None:
        state = _match_state(3)

        with pytest.raises(ValueError, match="Self seat"):
            replace(state, self_seat=validate_seat(3))

    def test_replacing_snapshot_preserves_previous_values(self) -> None:
        state = _match_state()
        updated_round = replace(state.round, ben=1)
        updated = replace(state, version=2, round=updated_round)

        assert state.version == 1
        assert state.round.ben == 0
        assert updated.round.ben == 1
        assert updated.players is state.players
        assert updated.round.events is state.round.events
        for value, field in (
            (state, "version"),
            (state.round, "ben"),
            (state.players[0], "name"),
            (state.players[0].level4, "score"),
        ):
            with pytest.raises(FrozenInstanceError):
                _replace_field(value, field, replacement=None)


class TestMatchPlayerAndRank:
    @pytest.mark.parametrize(("rank_id", "score"), [(0, 0), (10101, -1)])
    def test_rank_requires_positive_id_and_nonnegative_score(
        self, rank_id: int, score: int
    ) -> None:
        with pytest.raises(ValueError, match="Match rank"):
            MatchRank(id=rank_id, score=score)

    def test_player_requires_positive_account_id(self) -> None:
        player = _match_state().players[0]

        with pytest.raises(ValueError, match="account ID must be positive"):
            replace(player, account_id=0)

    @pytest.mark.parametrize("field", ["level4", "level3"])
    def test_cpu_requires_displayed_beginner_rank(self, field: str) -> None:
        cpu = replace(_match_state().players[0], name="")
        rank = replace(getattr(cpu, field), score=1)

        with pytest.raises(ValueError, match="CPU match player"):
            replace(cpu, **{field: rank})


def _replace_field(value: object, name: str, replacement: object) -> None:
    setattr(value, name, replacement)


def test_fulu_is_a_union_of_concrete_state_types() -> None:
    assert Fulu.__value__ == Chi | Peng | Daminggang | Angang | Jiagang


def test_babei_preserves_moqie_without_joining_fulu_union() -> None:
    babei = Babei(moqie=True)

    assert babei.moqie
    assert Babei not in Fulu.__value__.__args__


def test_concrete_fulu_preserves_variant_specific_fields() -> None:
    from_seat = validate_seat(3)
    tile = validate_tile("1m")
    chi_consumed = (validate_tile("2m"), validate_tile("3m"))
    peng_consumed = (validate_tile("1m"), validate_tile("1m"))
    gang_consumed = (*peng_consumed, validate_tile("1m"))
    angang_consumed = (
        validate_tile("0m"),
        validate_tile("5m"),
        validate_tile("5m"),
        validate_tile("5m"),
    )

    assert (
        Chi(
            from_seat=from_seat,
            tile=tile,
            consumed=chi_consumed,
        ).consumed
        == chi_consumed
    )
    assert (
        Peng(
            from_seat=from_seat,
            tile=tile,
            consumed=peng_consumed,
        ).tile
        == tile
    )
    assert (
        Daminggang(
            from_seat=from_seat,
            tile=tile,
            consumed=gang_consumed,
        ).from_seat
        == from_seat
    )
    assert Angang(consumed=angang_consumed).consumed == angang_consumed
    jiagang = Jiagang(
        from_seat=from_seat,
        tile=validate_tile("5m"),
        consumed=(validate_tile("0m"), validate_tile("5m")),
        added=validate_tile("5m"),
    )
    assert jiagang.consumed == ("0m", "5m")
    assert jiagang.added == "5m"


def test_dapai_babei_and_concrete_fulu_are_frozen() -> None:
    dapai = Dapai(
        tile=validate_tile("1m"),
        moqie=False,
        liqi=False,
        wliqi=False,
    )
    chi = Chi(
        from_seat=validate_seat(3),
        tile=validate_tile("1m"),
        consumed=(validate_tile("2m"), validate_tile("3m")),
    )
    babei = Babei(moqie=False)

    with pytest.raises(FrozenInstanceError):
        _replace_field(dapai, "moqie", replacement=True)
    with pytest.raises(FrozenInstanceError):
        _replace_field(babei, "moqie", replacement=True)
    with pytest.raises(FrozenInstanceError):
        _replace_field(
            chi,
            "tile",
            replacement=validate_tile("4m"),
        )
