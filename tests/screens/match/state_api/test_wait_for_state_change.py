import asyncio
import logging
from collections.abc import Sequence
from dataclasses import replace
from random import Random
from types import SimpleNamespace

import pytest

from majsoulrpa.assets.protocol import liqi_pb2
from majsoulrpa.assets.templates.match import (
    HULE_CONFIRM_SETTINGS_PATH,
    HULE_CONFIRM_TEMPLATE_PATH,
    LIUJU_CONFIRM_SETTINGS_PATH,
    LIUJU_CONFIRM_TEMPLATE_PATH,
    MATCH_RESULT_CONFIRM_SETTINGS_PATH,
    MATCH_RESULT_CONFIRM_TEMPLATE_PATH,
    ROUND_RESULT_CONFIRM_SETTINGS_PATH,
    ROUND_RESULT_CONFIRM_TEMPLATE_PATH,
    SEAT_INDICATOR_SETTINGS_PATH,
    SEAT_INDICATOR_TEMPLATE_PATHS,
)
from majsoulrpa.presentation import Region
from majsoulrpa.screens.errors import (
    ScreenInconsistentMessageError,
    ScreenInvalidArgumentError,
)
from majsoulrpa.screens.match import LiujuEvent, MatchScreen, NewRoundEvent
from majsoulrpa.sniffer.events import DecodedSnifferMessage
from majsoulrpa.sniffer.message_queue import SnifferMessageQueue
from tests.screens._support import (
    BrowserControllerSpy,
    ScreenContext,
    _message_queue,
    _notice,
    _request_response,
    _synthetic_blank_screenshot,
    _synthetic_template_screenshot,
)
from tests.screens.match._support import (
    SELF_ACCOUNT_ID,
    _auth_game,
    _live_deal_action,
    _live_discard_action,
    _live_hule_action,
    _live_liuju_action,
    _live_new_round_action,
    _live_no_tile_action,
)


@pytest.mark.parametrize("with_deferred_notifications", [False, True])
def test_ui_progress_is_restored_before_remaining_prepend_messages(
    *,
    with_deferred_notifications: bool,
) -> None:
    notifications = (
        [
            _notice(".lq.NotifyGameEndResult"),
            _request_response(".lq.Lobby.fetchRoom", {}),
            _notice(".lq.NotifyGameEndResult"),
        ]
        if with_deferred_notifications
        else []
    )
    progress = _live_deal_action(step=1, seat=1, tile="1m", left_tile_count=60)
    remaining = _notice(".lq.Remaining")
    queue = _message_queue()
    queue.prepend_many([*notifications, progress, remaining])
    screen = _screen(BrowserControllerSpy(b"synthetic"), queue)
    deferred: list[DecodedSnifferMessage] = []

    assert (
        asyncio.run(
            screen._prepend_pending_action_while_waiting_for_ui(
                deferred_exit_messages=deferred
                if with_deferred_notifications
                else None,
            )
        )
        is True
    )

    for expected in [*notifications, progress, remaining]:
        assert queue.get_nowait() is expected
    assert deferred == []


def test_reward_scan_rejects_invalid_notification_and_restores_queue() -> None:
    room = _request_response(".lq.Lobby.fetchRoom", {})
    reward = _request_response(".lq.NotifyActivityRewardV2", {})
    following = _notice(".lq.Remaining")
    queue = _message_queue(room, reward, following)
    screen = _screen(BrowserControllerSpy(b"synthetic"), queue)

    with pytest.raises(
        ScreenInconsistentMessageError, match="after the match"
    ):
        asyncio.run(screen._consume_pending_activity_reward())

    assert queue.get_nowait() is room
    assert queue.get_nowait() is following
    assert queue.get_nowait() is None


def test_ui_wait_rejects_invalid_game_end_message() -> None:
    message = _request_response(".lq.NotifyGameEndResult", {})
    queue = _message_queue(message)
    screen = _screen(BrowserControllerSpy(b"synthetic"), queue)
    deferred: list[DecodedSnifferMessage] = []

    with pytest.raises(
        ScreenInconsistentMessageError, match="while waiting for UI"
    ):
        asyncio.run(
            screen._prepend_pending_action_while_waiting_for_ui(
                deferred_exit_messages=deferred,
            )
        )

    assert deferred == []
    assert not screen._game_end_notified


def test_wait_for_state_change_returns_terminal_state_before_capture() -> None:
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0, ju=0),
    )
    browser = BrowserControllerSpy(b"result-screen")
    screen = _screen(browser, messages)
    asyncio.run(screen.before_callback())
    previous = asyncio.run(screen.get_state())
    messages.enqueue(_live_liuju_action(step=1, type_=1, seat=0))

    state = asyncio.run(screen.wait_for_state_change(previous))

    assert state is not None
    assert isinstance(state.round.events[-1], LiujuEvent)
    assert browser.screenshot_count == 0
    assert browser.clicked_points == []


def test_wait_for_state_change_clicks_liuju_and_match_result_confirmations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    confirmation = _synthetic_template_screenshot(
        template_path=LIUJU_CONFIRM_TEMPLATE_PATH,
        settings_path=LIUJU_CONFIRM_SETTINGS_PATH,
    )
    round_result_confirmation = _round_result_confirmation()
    match_result_confirmation = _match_result_confirmation()
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0, ju=0),
        _live_liuju_action(step=1, type_=1, seat=0),
        ".lq.NotifyGameEndResult",
    )
    browser = BrowserControllerSpy(
        confirmation,
        round_result_confirmation,
        match_result_confirmation,
    )
    screen = _screen(browser, messages)
    sleeps: list[float] = []

    async def record_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(asyncio, "sleep", record_sleep)
    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())

    state = asyncio.run(screen.wait_for_state_change(terminal))

    assert sleeps == []
    assert state is None
    assert screen._stale
    assert len(browser.clicked_points) == 3


@pytest.mark.parametrize("early_return", [False, True])
def test_match_result_wait_puts_back_fetch_room_and_clicks_confirmation(
    monkeypatch: pytest.MonkeyPatch,
    *,
    early_return: bool,
) -> None:
    confirmation = _synthetic_template_screenshot(
        template_path=LIUJU_CONFIRM_TEMPLATE_PATH,
        settings_path=LIUJU_CONFIRM_SETTINGS_PATH,
    )
    fetch_room = _request_response(
        ".lq.Lobby.fetchRoom",
        response={"room": {}},
    )
    game_end = _notice(".lq.NotifyGameEndResult")
    exit_messages = (
        (fetch_room, game_end) if early_return else (game_end, fetch_room)
    )
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0, ju=0),
        _live_liuju_action(step=1, type_=1, seat=0),
        *exit_messages,
    )
    browser = BrowserControllerSpy(
        confirmation,
        _round_result_confirmation(),
        _synthetic_blank_screenshot(),
        _match_result_confirmation(),
    )
    screen = _screen(browser, messages)
    sleeps: list[float] = []

    async def record_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(asyncio, "sleep", record_sleep)
    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())
    state = asyncio.run(
        asyncio.wait_for(
            screen.wait_for_state_change(terminal),
            timeout=1.0,
        )
    )

    assert state is None
    assert screen._stale
    assert len(browser.clicked_points) == 3
    assert sleeps == [0.5]
    assert messages.get_nowait() is fetch_room


@pytest.mark.parametrize(
    "message_name",
    [
        ".lq.Lobby.enterCustomizedContest",
        ".lq.Lobby.joinCustomizedContestChatRoom",
        ".lq.Lobby.fetchCustomizedContestOnlineInfo",
    ],
)
def test_match_result_wait_puts_back_tournament_return_message(
    monkeypatch: pytest.MonkeyPatch,
    message_name: str,
) -> None:
    tournament_return = _request_response(message_name, response={})
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0, ju=0),
        _live_liuju_action(step=1, type_=1, seat=0),
        ".lq.NotifyGameEndResult",
        tournament_return,
    )
    browser = BrowserControllerSpy(
        _synthetic_template_screenshot(
            template_path=LIUJU_CONFIRM_TEMPLATE_PATH,
            settings_path=LIUJU_CONFIRM_SETTINGS_PATH,
        ),
        _round_result_confirmation(),
        _synthetic_blank_screenshot(),
        _match_result_confirmation(),
    )
    screen = _screen(browser, messages)
    sleeps: list[float] = []

    async def record_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(asyncio, "sleep", record_sleep)
    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())

    state = asyncio.run(
        asyncio.wait_for(
            screen.wait_for_state_change(terminal),
            timeout=1.0,
        )
    )

    assert state is None
    assert screen._stale
    assert len(browser.clicked_points) == 3
    assert sleeps == [0.5]
    assert messages.get_nowait() is tournament_return


@pytest.mark.parametrize(
    ("notification_name", "expected_level"),
    [
        (".lq.NotifyAccountUpdate", logging.INFO),
        (".lq.NotifyGameFinishReward", logging.INFO),
        (".lq.NotifyActivityReward", logging.INFO),
        (".lq.NotifyActivityPoint", logging.INFO),
        (".lq.NotifyLeaderboardPoint", logging.INFO),
        (".lq.NotifySyntheticMatchResult", logging.INFO),
        (".lq.Lobby.heatbeat", logging.DEBUG),
        (".lq.Lobby.loginBeat", logging.WARNING),
    ],
)
def test_match_result_ignores_state_unrelated_notification(
    caplog: pytest.LogCaptureFixture,
    notification_name: str,
    expected_level: int,
) -> None:
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0, ju=0),
        _live_liuju_action(step=1, type_=1, seat=0),
        ".lq.NotifyGameEndResult",
        notification_name,
    )
    browser = BrowserControllerSpy(
        _synthetic_template_screenshot(
            template_path=LIUJU_CONFIRM_TEMPLATE_PATH,
            settings_path=LIUJU_CONFIRM_SETTINGS_PATH,
        ),
        _round_result_confirmation(),
        _synthetic_blank_screenshot(),
        _match_result_confirmation(),
    )
    screen = _screen(browser, messages)
    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())
    caplog.clear()

    with caplog.at_level(
        logging.DEBUG,
        logger="majsoulrpa.screens.match.screen",
    ):
        state = asyncio.run(screen.wait_for_state_change(terminal))

    assert state is None
    assert screen._stale
    assert len(browser.clicked_points) == 3
    records = [
        record
        for record in caplog.records
        if f'"name":"{notification_name}"' in record.getMessage()
    ]
    assert len(records) == 1
    assert records[0].levelno == expected_level


@pytest.mark.parametrize("confirmation_count", [1, 2])
def test_match_result_advances_activity_reward_presentation(
    monkeypatch: pytest.MonkeyPatch,
    confirmation_count: int,
) -> None:
    assert (
        Region(
            left=0,
            top=0,
            width=1600,
            height=950,
        )
        == MatchScreen.EVENT_REWARD_ADVANCE_REGION
    )
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0, ju=0),
        _live_liuju_action(step=1, type_=1, seat=0),
        ".lq.NotifyGameEndResult",
        ".lq.NotifyActivityRewardV2",
    )
    match_result_confirmation = _match_result_confirmation()
    browser = BrowserControllerSpy(
        _synthetic_template_screenshot(
            template_path=LIUJU_CONFIRM_TEMPLATE_PATH,
            settings_path=LIUJU_CONFIRM_SETTINGS_PATH,
        ),
        _round_result_confirmation(),
        match_result_confirmation,
        _synthetic_blank_screenshot(),
        match_result_confirmation,
        *([match_result_confirmation] * confirmation_count),
        _synthetic_blank_screenshot(),
    )
    screen = _screen(browser, messages)
    sleeps: list[float] = []

    async def skip_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(asyncio, "sleep", skip_sleep)
    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())

    state = asyncio.run(screen.wait_for_state_change(terminal))

    assert state is None
    assert screen._stale
    assert len(browser.clicked_points) == 4 + confirmation_count
    reward_click_x, reward_click_y = browser.clicked_points[3]
    reward_region = MatchScreen.EVENT_REWARD_ADVANCE_REGION
    assert reward_region.left <= reward_click_x < reward_region.right
    assert reward_region.top <= reward_click_y < reward_region.bottom
    assert sleeps == [0.5] * (1 + confirmation_count)


@pytest.mark.parametrize(
    "return_message_name",
    [
        ".lq.Lobby.fetchRoom",
        ".lq.Lobby.enterCustomizedContest",
    ],
)
def test_activity_reward_puts_back_early_return_message(
    monkeypatch: pytest.MonkeyPatch,
    return_message_name: str,
) -> None:
    return_message = _request_response(return_message_name, response={})
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0, ju=0),
        _live_liuju_action(step=1, type_=1, seat=0),
        ".lq.NotifyGameEndResult",
        return_message,
        ".lq.NotifyActivityRewardV2",
    )
    match_result_confirmation = _match_result_confirmation()
    browser = BrowserControllerSpy(
        _synthetic_template_screenshot(
            template_path=LIUJU_CONFIRM_TEMPLATE_PATH,
            settings_path=LIUJU_CONFIRM_SETTINGS_PATH,
        ),
        _round_result_confirmation(),
        match_result_confirmation,
        _synthetic_blank_screenshot(),
        match_result_confirmation,
        match_result_confirmation,
        _synthetic_blank_screenshot(),
    )
    screen = _screen(browser, messages)

    async def skip_sleep(delay: float) -> None:
        _ = delay

    monkeypatch.setattr(asyncio, "sleep", skip_sleep)
    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())

    state = asyncio.run(screen.wait_for_state_change(terminal))

    assert state is None
    assert screen._stale
    assert len(browser.clicked_points) == 5
    assert messages.get_nowait() is return_message


def test_wait_for_state_change_clicks_each_hule_confirmation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    confirmation = _synthetic_template_screenshot(
        template_path=HULE_CONFIRM_TEMPLATE_PATH,
        settings_path=HULE_CONFIRM_SETTINGS_PATH,
    )
    round_result_confirmation = _round_result_confirmation()
    match_result_confirmation = _match_result_confirmation()
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(
            step=0,
            ju=0,
            tiles=["1m"] * 13 + ["9s"],
        ),
        _live_discard_action(
            step=1,
            seat=0,
            tile="9s",
            moqie=False,
        ),
        _live_hule_action(
            step=2,
            hules=[
                _rong_hule(seat=1),
                _rong_hule(seat=2),
            ],
            old_scores=[25000] * 4,
            delta_scores=[-8000, 4000, 4000, 0],
            scores=[17000, 29000, 29000, 25000],
            doras=[],
        ),
        ".lq.NotifyGameEndResult",
    )
    browser = BrowserControllerSpy(
        confirmation,
        confirmation,
        round_result_confirmation,
        match_result_confirmation,
    )
    screen = _screen(browser, messages)

    async def skip_sleep(delay: float) -> None:
        _ = delay

    monkeypatch.setattr(asyncio, "sleep", skip_sleep)
    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())

    state = asyncio.run(screen.wait_for_state_change(terminal))

    assert state is None
    assert len(browser.clicked_points) == 4


def test_hule_confirmation_puts_back_early_game_end_notification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    game_end_notification = ".lq.NotifyGameEndResult"
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(
            step=0,
            ju=0,
            tiles=["1m"] * 13 + ["9s"],
        ),
        _live_discard_action(
            step=1,
            seat=0,
            tile="9s",
            moqie=False,
        ),
        _live_hule_action(
            step=2,
            hules=[_rong_hule(seat=1)],
            old_scores=[25000] * 4,
            delta_scores=[-8000, 8000, 0, 0],
            scores=[17000, 33000, 25000, 25000],
            doras=[],
        ),
        game_end_notification,
    )
    browser = BrowserControllerSpy(
        _synthetic_blank_screenshot(),
        _synthetic_template_screenshot(
            template_path=HULE_CONFIRM_TEMPLATE_PATH,
            settings_path=HULE_CONFIRM_SETTINGS_PATH,
        ),
        _round_result_confirmation(),
        _match_result_confirmation(),
    )
    screen = _screen(browser, messages)
    prepend_names: list[str] = []
    original_prepend = screen._prepend_sniffer_messages

    def record_prepend(messages: Sequence[DecodedSnifferMessage]) -> None:
        prepend_names.extend(message.raw.name for message in messages)
        original_prepend(messages)

    async def skip_sleep(delay: float) -> None:
        _ = delay

    monkeypatch.setattr(
        screen,
        "_prepend_sniffer_messages",
        record_prepend,
    )
    monkeypatch.setattr(asyncio, "sleep", skip_sleep)
    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())

    state = asyncio.run(screen.wait_for_state_change(terminal))

    assert state is None
    assert prepend_names == [game_end_notification]
    assert len(browser.clicked_points) == 3


def test_hule_confirmation_rejects_early_confirm_new_round(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(
            step=0,
            ju=0,
            tiles=["1m"] * 13 + ["9s"],
        ),
        _live_discard_action(
            step=1,
            seat=0,
            tile="9s",
            moqie=False,
        ),
        _live_hule_action(
            step=2,
            hules=[_rong_hule(seat=1)],
            old_scores=[25000] * 4,
            delta_scores=[-8000, 8000, 0, 0],
            scores=[17000, 33000, 25000, 25000],
            doras=[],
        ),
        _request_response(
            ".lq.FastTest.confirmNewRound",
            response={},
        ),
    )
    screen = _screen(
        BrowserControllerSpy(
            _synthetic_blank_screenshot(),
            b"inconsistent-screen",
        ),
        messages,
    )

    async def reject_sleep(delay: float) -> None:
        _ = delay
        raise AssertionError

    monkeypatch.setattr(asyncio, "sleep", reject_sleep)
    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())

    with pytest.raises(ScreenInconsistentMessageError) as exc_info:
        asyncio.run(screen.wait_for_state_change(terminal))

    assert exc_info.value.screenshot == b"inconsistent-screen"


def test_wait_for_state_change_accepts_confirmation_auto_transition(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    blank = _synthetic_blank_screenshot()
    next_round_screen = _next_round_screen()
    next_round = _live_new_round_action(step=0, ju=1)
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0, ju=0),
        _live_liuju_action(step=1, type_=1, seat=0),
        next_round,
    )
    browser = BrowserControllerSpy(blank, next_round_screen)
    screen = _screen(browser, messages)
    sleeps: list[float] = []

    async def skip_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(asyncio, "sleep", skip_sleep)
    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())

    state = asyncio.run(screen.wait_for_state_change(terminal))

    assert state is not None
    assert state.version == terminal.version + 1
    assert state.match_id == terminal.match_id
    assert state.origin == terminal.origin
    assert state.origin_id == terminal.origin_id
    assert state.self_seat == terminal.self_seat
    assert state.players == terminal.players
    assert state.round.generation == terminal.round.generation + 1
    assert state.round.ju == 1
    assert len(state.round.events) == 1
    assert isinstance(state.round.events[0], NewRoundEvent)
    assert state.round.he == ((), (), (), ())
    assert state.round.fulu == ((), (), (), ())
    assert state.round.babei == ((), (), (), ())
    assert state.round.liqi == (False,) * 4
    assert state.round.first_draw == (True,) * 4
    assert state.round.pending_action_target is None
    assert state.round.operation_candidates is None
    assert browser.clicked_points == []
    assert sleeps == []
    assert messages.get_nowait() is None


@pytest.mark.parametrize(
    "input_name",
    [".lq.FastTest.inputOperation", ".lq.FastTest.inputChiPengGang"],
)
@pytest.mark.parametrize("terminal_kind", ["hule", "no_tile", "liuju"])
def test_delayed_input_response_is_logged_without_state_change(
    caplog: pytest.LogCaptureFixture,
    terminal_kind: str,
    input_name: str,
) -> None:
    terminal_messages, confirmation, scores = _terminal_case(terminal_kind)
    delayed_response = _request_response(input_name, response={})
    messages = _message_queue(
        _auth_game(),
        *terminal_messages,
        delayed_response,
        _live_new_round_action(step=0, ju=1, scores=scores),
    )
    browser = BrowserControllerSpy(
        confirmation,
        _round_result_confirmation(),
        _next_round_screen(),
    )
    screen = _screen(browser, messages)

    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())
    caplog.clear()

    with caplog.at_level(
        logging.INFO,
        logger="majsoulrpa.screens.match.screen",
    ):
        state = asyncio.run(screen.wait_for_state_change(terminal))

    assert state is not None
    assert state.version == terminal.version + 1
    assert (
        sum(
            f'"name":"{input_name}"' in record.getMessage()
            for record in caplog.records
        )
        == 1
    )


@pytest.mark.parametrize("confirm_first", [True, False])
def test_confirm_new_round_and_action_new_round_may_be_reordered(
    caplog: pytest.LogCaptureFixture,
    confirm_first: bool,  # noqa: FBT001
) -> None:
    confirm = _request_response(
        ".lq.FastTest.confirmNewRound",
        response={},
    )
    new_round = _live_new_round_action(step=0, ju=1)
    transition_messages = (
        (confirm, new_round) if confirm_first else (new_round, confirm)
    )
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0, ju=0),
        _live_liuju_action(step=1, type_=1, seat=0),
        *transition_messages,
    )
    browser = BrowserControllerSpy(
        _synthetic_template_screenshot(
            template_path=LIUJU_CONFIRM_TEMPLATE_PATH,
            settings_path=LIUJU_CONFIRM_SETTINGS_PATH,
        ),
        _round_result_confirmation(),
        _next_round_screen(),
    )
    screen = _screen(browser, messages)

    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())
    caplog.clear()

    with caplog.at_level(
        logging.INFO,
        logger="majsoulrpa.screens.match.screen",
    ):
        state = asyncio.run(screen.wait_for_state_change(terminal))
        current = asyncio.run(screen.get_state())

    assert state is not None
    assert isinstance(state.round.events[0], NewRoundEvent)
    assert state.round.ju == 1
    assert state.version == terminal.version + 1
    assert current == state
    assert (
        sum(
            '"name":".lq.FastTest.confirmNewRound"' in record.getMessage()
            for record in caplog.records
        )
        == 1
    )
    assert messages.get_nowait() is None


def test_next_round_actions_are_reordered_from_step_one() -> None:
    step_one = _live_discard_action(
        step=1,
        seat=1,
        tile="9s",
        moqie=False,
    )
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0, ju=0),
        _live_liuju_action(step=1, type_=1, seat=0),
        step_one,
        _live_new_round_action(step=0, ju=1),
    )
    browser = BrowserControllerSpy(
        _synthetic_template_screenshot(
            template_path=LIUJU_CONFIRM_TEMPLATE_PATH,
            settings_path=LIUJU_CONFIRM_SETTINGS_PATH,
        ),
        _round_result_confirmation(),
        _next_round_screen(),
    )
    screen = _screen(browser, messages)

    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())

    state = asyncio.run(screen.wait_for_state_change(terminal))

    assert state is not None
    assert state.version == terminal.version + 1
    assert state.round.step == 0
    assert state.round.ju == 1
    assert len(state.round.events) == 1
    assert isinstance(state.round.events[0], NewRoundEvent)
    assert messages.get_nowait() is step_one


def test_next_round_reordering_rejects_non_new_round_at_step_zero() -> None:
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0, ju=0),
        _live_liuju_action(step=1, type_=1, seat=0),
        _live_discard_action(
            step=1,
            seat=1,
            tile="9s",
            moqie=False,
        ),
        _live_discard_action(
            step=0,
            seat=1,
            tile="8s",
            moqie=False,
        ),
    )
    browser = BrowserControllerSpy(
        _synthetic_template_screenshot(
            template_path=LIUJU_CONFIRM_TEMPLATE_PATH,
            settings_path=LIUJU_CONFIRM_SETTINGS_PATH,
        ),
        _round_result_confirmation(),
        b"inconsistent-screenshot",
    )
    screen = _screen(browser, messages)

    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())

    with pytest.raises(
        ScreenInconsistentMessageError,
        match="Live actions could not be reordered",
    ) as exc_info:
        asyncio.run(screen.wait_for_state_change(terminal))
    assert exc_info.value.screenshot == b"inconsistent-screenshot"


def test_wait_for_state_change_rejects_next_round_score_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    blank = _synthetic_blank_screenshot()
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0, ju=0),
        _live_liuju_action(step=1, type_=1, seat=0),
        _live_new_round_action(
            step=0,
            ju=1,
            scores=[26000, 25000, 25000, 24000],
        ),
    )
    screen = _screen(
        BrowserControllerSpy(blank, b"inconsistent-screen"),
        messages,
    )

    async def skip_sleep(delay: float) -> None:
        _ = delay

    monkeypatch.setattr(asyncio, "sleep", skip_sleep)
    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())

    with pytest.raises(ScreenInconsistentMessageError):
        asyncio.run(screen.wait_for_state_change(terminal))


def test_wait_for_state_change_waits_for_delayed_confirmation_button(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    blank = _synthetic_blank_screenshot()
    confirmation = _synthetic_template_screenshot(
        template_path=LIUJU_CONFIRM_TEMPLATE_PATH,
        settings_path=LIUJU_CONFIRM_SETTINGS_PATH,
    )
    round_result_confirmation = _round_result_confirmation()
    match_result_confirmation = _match_result_confirmation()
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0, ju=0),
        _live_liuju_action(step=1, type_=1, seat=0),
        ".lq.NotifyGameEndResult",
    )
    browser = BrowserControllerSpy(
        blank,
        confirmation,
        round_result_confirmation,
        match_result_confirmation,
    )
    screen = _screen(browser, messages)
    sleeps: list[float] = []

    async def skip_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(asyncio, "sleep", skip_sleep)
    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())

    state = asyncio.run(screen.wait_for_state_change(terminal))

    assert state is None
    assert len(browser.clicked_points) == 3
    assert sleeps == [0.5]


def test_wait_for_state_change_advances_liujumanguan_presentations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    liuju_confirmation = _synthetic_template_screenshot(
        template_path=LIUJU_CONFIRM_TEMPLATE_PATH,
        settings_path=LIUJU_CONFIRM_SETTINGS_PATH,
    )
    hule_confirmation = _synthetic_template_screenshot(
        template_path=HULE_CONFIRM_TEMPLATE_PATH,
        settings_path=HULE_CONFIRM_SETTINGS_PATH,
    )
    round_result_confirmation = _round_result_confirmation()
    match_result_confirmation = _match_result_confirmation()
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0),
        _live_discard_action(
            step=1,
            seat=3,
            tile="9s",
            moqie=False,
        ),
        _live_deal_action(
            step=2,
            seat=1,
            tile="",
            left_tile_count=0,
        ),
        _live_discard_action(
            step=3,
            seat=1,
            tile="8s",
            moqie=True,
        ),
        _live_no_tile_action(
            step=4,
            players=[
                liqi_pb2.NoTilePlayerInfo(
                    tingpai=seat in (0, 2),
                    hand=["1m"] * 13 if seat in (0, 2) else [],
                )
                for seat in range(4)
            ],
            scores=[
                liqi_pb2.NoTileScoreInfo(
                    seat=0,
                    old_scores=[25000] * 4,
                    delta_scores=[8000, -4000, -2000, -2000],
                    score=8000,
                ),
                liqi_pb2.NoTileScoreInfo(
                    seat=1,
                    old_scores=[25000] * 4,
                    delta_scores=[-4000, 8000, -2000, -2000],
                    score=8000,
                ),
            ],
            liujumanguan=True,
        ),
        ".lq.NotifyGameEndResult",
    )
    browser = BrowserControllerSpy(
        liuju_confirmation,
        hule_confirmation,
        hule_confirmation,
        round_result_confirmation,
        match_result_confirmation,
    )
    screen = _screen(browser, messages)

    async def skip_sleep(delay: float) -> None:
        _ = delay

    monkeypatch.setattr(asyncio, "sleep", skip_sleep)
    asyncio.run(screen.before_callback())
    terminal = asyncio.run(screen.get_state())

    state = asyncio.run(screen.wait_for_state_change(terminal))

    assert state is None
    assert len(browser.clicked_points) == 5


def test_get_state_stops_consuming_messages_at_terminal_state() -> None:
    next_round = _live_new_round_action(step=2, ju=1)
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0, ju=0),
        _live_liuju_action(step=1, type_=1, seat=0),
        next_round,
    )
    screen = _screen(BrowserControllerSpy(b"result-screen"), messages)
    asyncio.run(screen.before_callback())

    terminal = asyncio.run(screen.get_state())
    same_terminal = asyncio.run(screen.get_state())

    assert isinstance(terminal.round.events[-1], LiujuEvent)
    assert same_terminal == terminal
    assert messages.get_nowait() is next_round


def test_reorder_timeout_restores_buffered_actions_in_arrival_order() -> None:
    later = _live_deal_action(step=3, seat=1, tile="", left_tile_count=67)
    earlier = _live_discard_action(step=2, seat=0, tile="1m", moqie=False)
    queue = _message_queue(_auth_game(), _live_new_round_action(step=0))
    screen = _screen(BrowserControllerSpy(b"synthetic"), queue)

    async def run() -> None:
        await screen.before_callback()
        initial = await screen.get_state()
        queue.enqueue(later)
        queue.enqueue(earlier)

        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0):
                await screen.wait_for_state_change(initial)

        assert queue.get_nowait() is later
        assert queue.get_nowait() is earlier
        assert queue.get_nowait() is None
        assert await screen.get_state() is initial

    asyncio.run(run())


def test_round_transition_timeout_restores_exit_messages_in_order() -> None:
    room = _request_response(".lq.Lobby.fetchRoom", {})
    contest = _request_response(".lq.Lobby.enterCustomizedContest", {})
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0),
        _live_liuju_action(step=1, type_=1, seat=0),
        room,
        contest,
    )
    screen = _screen(BrowserControllerSpy(b"synthetic"), messages)

    async def run() -> None:
        await screen.before_callback()
        terminal = await screen.get_state()
        assert isinstance(terminal.round.events[-1], LiujuEvent)

        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0):
                await screen._wait_for_round_transition()

        assert messages.get_nowait() is room
        assert messages.get_nowait() is contest
        assert messages.get_nowait() is None
        assert await screen.get_state() is terminal

    asyncio.run(run())


def test_next_round_screen_wait_resumes_after_timeout() -> None:
    next_round = _live_new_round_action(step=0, ju=1)
    messages = _message_queue(
        _auth_game(),
        _live_new_round_action(step=0),
        _live_liuju_action(step=1, type_=1, seat=0),
        next_round,
    )
    browser = BrowserControllerSpy(
        _synthetic_blank_screenshot(), _next_round_screen()
    )
    screen = _screen(browser, messages)

    async def run() -> None:
        await screen.before_callback()
        terminal = await screen.get_state()

        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0):
                await screen._wait_for_round_transition()

        assert browser.events.count("screenshot") == 1
        updated = await screen.wait_for_state_change(terminal)
        assert updated is not None
        assert updated.version == terminal.version + 1
        assert updated.round.generation == terminal.round.generation + 1
        assert browser.events.count("screenshot") == 2

    asyncio.run(run())


@pytest.mark.parametrize(
    "updates",
    [{"match_id": "another-match"}, {"origin_id": 54321}],
    ids=["foreign-match", "different-snapshot-at-same-version"],
)
def test_state_wait_rejects_invalid_snapshot_before_draining(
    updates: dict[str, str | int],
) -> None:
    messages = _message_queue(_auth_game(), _live_new_round_action(step=0))
    screen = _screen(BrowserControllerSpy(b"synthetic"), messages)

    async def run() -> None:
        await screen.before_callback()
        initial = await screen.get_state()
        invalid = replace(initial, **updates)
        pending = _live_liuju_action(step=1, type_=1, seat=0)
        messages.enqueue(pending)

        with pytest.raises(ScreenInvalidArgumentError, match="history"):
            await screen.wait_for_state_change(invalid)

        assert messages.get_nowait() is pending
        assert await screen.get_state() is initial

    asyncio.run(run())


def _screen(
    browser: BrowserControllerSpy,
    messages: SnifferMessageQueue,
) -> MatchScreen:
    return MatchScreen(
        context=ScreenContext(
            browser=browser,
            rng=Random(0),
            account_state=SimpleNamespace(account_id=SELF_ACCOUNT_ID),
            sniffer_messages=messages,
        ),
    )


def _rong_hule(*, seat: int) -> liqi_pb2.HuleInfo:
    return liqi_pb2.HuleInfo(
        hand=["1m"] * 13,
        hu_tile="9s",
        seat=seat,
        fu=30,
    )


def _terminal_case(
    terminal_kind: str,
) -> tuple[tuple[DecodedSnifferMessage, ...], bytes, list[int]]:
    match terminal_kind:
        case "hule":
            scores = [17000, 33000, 25000, 25000]
            return (
                (
                    _live_new_round_action(
                        step=0,
                        ju=0,
                        tiles=["1m"] * 13 + ["9s"],
                    ),
                    _live_discard_action(
                        step=1,
                        seat=0,
                        tile="9s",
                        moqie=False,
                    ),
                    _live_hule_action(
                        step=2,
                        hules=[_rong_hule(seat=1)],
                        old_scores=[25000] * 4,
                        delta_scores=[-8000, 8000, 0, 0],
                        scores=scores,
                        doras=[],
                    ),
                ),
                _synthetic_template_screenshot(
                    template_path=HULE_CONFIRM_TEMPLATE_PATH,
                    settings_path=HULE_CONFIRM_SETTINGS_PATH,
                ),
                scores,
            )
        case "no_tile":
            scores = [25000] * 4
            return (
                (
                    _live_new_round_action(step=0),
                    _live_discard_action(
                        step=1,
                        seat=3,
                        tile="9s",
                        moqie=False,
                    ),
                    _live_deal_action(
                        step=2,
                        seat=1,
                        tile="",
                        left_tile_count=0,
                    ),
                    _live_discard_action(
                        step=3,
                        seat=1,
                        tile="8s",
                        moqie=True,
                    ),
                    _live_no_tile_action(
                        step=4,
                        players=[
                            liqi_pb2.NoTilePlayerInfo() for _ in range(4)
                        ],
                        scores=[
                            liqi_pb2.NoTileScoreInfo(
                                old_scores=scores,
                                delta_scores=[],
                            )
                        ],
                    ),
                ),
                _synthetic_template_screenshot(
                    template_path=LIUJU_CONFIRM_TEMPLATE_PATH,
                    settings_path=LIUJU_CONFIRM_SETTINGS_PATH,
                ),
                scores,
            )
        case "liuju":
            return (
                (
                    _live_new_round_action(step=0),
                    _live_liuju_action(step=1, type_=1, seat=0),
                ),
                _synthetic_template_screenshot(
                    template_path=LIUJU_CONFIRM_TEMPLATE_PATH,
                    settings_path=LIUJU_CONFIRM_SETTINGS_PATH,
                ),
                [25000] * 4,
            )
        case _:
            raise AssertionError(terminal_kind)


def _round_result_confirmation() -> bytes:
    return _synthetic_template_screenshot(
        template_path=ROUND_RESULT_CONFIRM_TEMPLATE_PATH,
        settings_path=ROUND_RESULT_CONFIRM_SETTINGS_PATH,
    )


def _match_result_confirmation() -> bytes:
    return _synthetic_template_screenshot(
        template_path=MATCH_RESULT_CONFIRM_TEMPLATE_PATH,
        settings_path=MATCH_RESULT_CONFIRM_SETTINGS_PATH,
    )


def _next_round_screen() -> bytes:
    return _synthetic_template_screenshot(
        template_path=SEAT_INDICATOR_TEMPLATE_PATHS[0],
        settings_path=SEAT_INDICATOR_SETTINGS_PATH,
    )
