import asyncio
from logging import getLogger
from typing import TYPE_CHECKING, NoReturn, assert_never, override

from majsoulrpa._clock import utc_now
from majsoulrpa.assets.templates.match import (
    BABEI_TEMPLATE_PATH,
    BUTTON_AREA_SETTINGS_PATH,
    CHI_TEMPLATE_PATH,
    GANG_TEMPLATE_PATH,
    HULE_CONFIRM_SETTINGS_PATH,
    HULE_CONFIRM_TEMPLATE_PATH,
    LIQI_TEMPLATE_PATH,
    LIUJU_CONFIRM_SETTINGS_PATH,
    LIUJU_CONFIRM_TEMPLATE_PATH,
    LIUJU_TEMPLATE_PATH,
    MATCH_RESULT_CONFIRM_SETTINGS_PATH,
    MATCH_RESULT_CONFIRM_TEMPLATE_PATH,
    PENG_TEMPLATE_PATH,
    ROUND_RESULT_CONFIRM_SETTINGS_PATH,
    ROUND_RESULT_CONFIRM_TEMPLATE_PATH,
    SEAT_INDICATOR_SETTINGS_PATH,
    SEAT_INDICATOR_TEMPLATE_PATHS,
    SKIP_SETTINGS_PATH,
    SKIP_TEMPLATE_PATH,
)
from majsoulrpa.presentation import Region
from majsoulrpa.presentation.template import load_png_template_matcher
from majsoulrpa.screens.base import (
    Screen,
    ScreenContext,
    ScreenDetectionSpec,
    TemplateMatcher,
    _format_sniffer_message_for_log,
    _requires_active,
    _screen_api,
)
from majsoulrpa.screens.errors import (
    MessageDecodeError,
    ScreenInconsistentMessageError,
    ScreenInvalidArgumentError,
    ScreenInvalidOperationError,
    ScreenNotImplementedOperationError,
    ScreenUnexpectedStateError,
)
from majsoulrpa.screens.match._action import (
    ACTION_PROTOTYPE_NAME,
    decode_live_action,
)
from majsoulrpa.screens.match._common import normalize_tile_kind
from majsoulrpa.screens.match._metadata import (
    AUTH_GAME_NAME,
    MatchMetadata,
    MatchMetadataUnsupportedError,
    decode_match_metadata,
)
from majsoulrpa.screens.match.event import (
    AngangEvent,
    BabeiEvent,
    ChiEvent,
    DaminggangEvent,
    DapaiEvent,
    HuleEvent,
    JiagangEvent,
    LiujuEvent,
    LiujuType,
    MatchEvent,
    NewRoundEvent,
    NoTileEvent,
    PengEvent,
    StartMatchEvent,
    ZimoEvent,
)
from majsoulrpa.screens.match.operation import (
    AngangOperation,
    BabeiOperation,
    ChiOperation,
    DaminggangOperation,
    DapaiOperation,
    JiagangOperation,
    LiqiOperation,
    LiujuOperation,
    MatchOperation,
    PengOperation,
    RongOperation,
    SkipOperation,
    ZimohuOperation,
)
from majsoulrpa.screens.match.operation._specification import (
    _OperationCandidatesSpecification,
)
from majsoulrpa.screens.match.state import MatchState, RoundState
from majsoulrpa.screens.match.store import MatchStateStore
from majsoulrpa.screens.match.types import Seat
from majsoulrpa.sniffer.events import (
    DecodedNotice,
    DecodedRequestResponse,
    DecodedSnifferMessage,
    Direction,
)

if TYPE_CHECKING:
    import datetime as dt

MATCH_INITIALIZATION_TIMEOUT_SECONDS = 5.0
DEALER_FIRST_DISCARD_DELAY_SECONDS = 2.0
DAPAI_UI_READY_DELAY_SECONDS = 0.4
DAPAI_CLICK_RETRY_INTERVAL_SECONDS = 0.5
OPERATION_BUTTON_DETECTION_RETRY_INTERVAL_SECONDS = 0.2
OPERATION_OPTION_DISPLAY_DELAY_SECONDS = 0.4
HAND_SLIDE_DELAY_SECONDS = 1.5
CONFIRMATION_BUTTON_DETECTION_RETRY_INTERVAL_SECONDS = 0.5

_SINGLE_FULU_CANDIDATE_COUNT = 1
_MIN_MULTIPLE_FULU_CANDIDATE_COUNT = 2
_MAX_CHI_CANDIDATE_COUNT = 5
_MAX_PENG_CANDIDATE_COUNT = 2
_MAX_ANGANG_JIAGANG_CANDIDATE_COUNT = 3
_LIVE_ACTION_REORDER_BUFFER_CAPACITY = 8

_INPUT_OPERATION_NAME = ".lq.FastTest.inputOperation"
_INPUT_CHI_PENG_GANG_NAME = ".lq.FastTest.inputChiPengGang"
_OPERATION_INPUT_RESPONSE_NAMES = frozenset(
    {_INPUT_OPERATION_NAME, _INPUT_CHI_PENG_GANG_NAME}
)
_DAPAI_CLICK_PROGRESS_MESSAGE_NAMES = frozenset(
    {
        *_OPERATION_INPUT_RESPONSE_NAMES,
        ACTION_PROTOTYPE_NAME,
    }
)
_NO_CALL_SKIP_COMPLETION_MESSAGE_NAMES = frozenset(
    {
        _INPUT_CHI_PENG_GANG_NAME,
        ACTION_PROTOTYPE_NAME,
    }
)

_DEBUG_MESSAGE_NAMES = frozenset(
    {".lq.Lobby.heatbeat", ".lq.FastTest.checkNetworkDelay"}
)
_WARNING_MESSAGE_NAMES = frozenset(
    {".lq.Lobby.loginBeat", ".lq.Lobby.oauth2Login"}
)
_CONFIRM_NEW_ROUND_NAME = ".lq.FastTest.confirmNewRound"
_GAME_END_NOTIFICATION_NAME = ".lq.NotifyGameEndResult"
_ACTIVITY_REWARD_NOTIFICATION_NAME = ".lq.NotifyActivityRewardV2"
_MATCH_EXIT_MESSAGE_NAMES = frozenset(
    {
        ".lq.Lobby.enterCustomizedContest",
        ".lq.Lobby.joinCustomizedContestChatRoom",
        ".lq.Lobby.fetchCustomizedContestOnlineInfo",
        ".lq.Lobby.fetchRoom",
    }
)

_logger = getLogger(__name__)


class MatchScreen(Screen):
    MOUSE_SAFE_REGION = Region(left=585, top=790, width=1000, height=70)
    HAND_TILE_REGION = Region(left=232, top=936, width=71, height=104)
    HAND_TILE_HORIZONTAL_INTERVAL = 94.91
    ZIMOPAI_REGIONS = (
        Region(left=356, top=936, width=71, height=104),
        Region(left=641, top=936, width=71, height=104),
        Region(left=926, top=936, width=71, height=104),
        Region(left=1211, top=936, width=71, height=104),
        Region(left=1495, top=936, width=71, height=104),
    )
    CHI_PENG_COMBINATION_REGION = Region(
        left=961,
        top=692,
        width=157,
        height=117,
    )
    CHI_PENG_COMBINATION_HORIZONTAL_INTERVAL = 200
    CHI_PENG_COMBINATION_CENTERING_INTERVAL = 100
    ANGANG_JIAGANG_TWO_CANDIDATE_REGIONS = (
        Region(left=601, top=692, width=317, height=117),
        Region(left=961, top=692, width=317, height=117),
    )
    AUTO_HULE_TOGGLE_YONMA_REGION = Region(
        left=18,
        top=590,
        width=42,
        height=42,
    )
    AUTO_HULE_TOGGLE_SANMA_REGION = Region(
        left=18,
        top=558,
        width=42,
        height=42,
    )
    NO_CALL_TOGGLE_YONMA_REGION = Region(
        left=18,
        top=655,
        width=42,
        height=42,
    )
    NO_CALL_TOGGLE_SANMA_REGION = Region(
        left=18,
        top=623,
        width=42,
        height=42,
    )
    EVENT_REWARD_ADVANCE_REGION = Region(
        left=0,
        top=0,
        width=1600,
        height=950,
    )

    SEAT_INDICATOR_TEMPLATES = tuple(
        load_png_template_matcher(
            template_path=template_path,
            settings_path=SEAT_INDICATOR_SETTINGS_PATH,
        )
        for template_path in SEAT_INDICATOR_TEMPLATE_PATHS
    )
    CHI_BUTTON_TEMPLATE = load_png_template_matcher(
        template_path=CHI_TEMPLATE_PATH,
        settings_path=BUTTON_AREA_SETTINGS_PATH,
    )
    PENG_BUTTON_TEMPLATE = load_png_template_matcher(
        template_path=PENG_TEMPLATE_PATH,
        settings_path=BUTTON_AREA_SETTINGS_PATH,
    )
    GANG_BUTTON_TEMPLATE = load_png_template_matcher(
        template_path=GANG_TEMPLATE_PATH,
        settings_path=BUTTON_AREA_SETTINGS_PATH,
    )
    LIQI_BUTTON_TEMPLATE = load_png_template_matcher(
        template_path=LIQI_TEMPLATE_PATH,
        settings_path=BUTTON_AREA_SETTINGS_PATH,
    )
    LIUJU_BUTTON_TEMPLATE = load_png_template_matcher(
        template_path=LIUJU_TEMPLATE_PATH,
        settings_path=BUTTON_AREA_SETTINGS_PATH,
    )
    BABEI_BUTTON_TEMPLATE = load_png_template_matcher(
        template_path=BABEI_TEMPLATE_PATH,
        settings_path=BUTTON_AREA_SETTINGS_PATH,
    )
    SKIP_BUTTON_TEMPLATE = load_png_template_matcher(
        template_path=SKIP_TEMPLATE_PATH,
        settings_path=SKIP_SETTINGS_PATH,
    )
    HULE_CONFIRM_TEMPLATE = load_png_template_matcher(
        template_path=HULE_CONFIRM_TEMPLATE_PATH,
        settings_path=HULE_CONFIRM_SETTINGS_PATH,
    )
    LIUJU_CONFIRM_TEMPLATE = load_png_template_matcher(
        template_path=LIUJU_CONFIRM_TEMPLATE_PATH,
        settings_path=LIUJU_CONFIRM_SETTINGS_PATH,
    )
    ROUND_RESULT_CONFIRM_TEMPLATE = load_png_template_matcher(
        template_path=ROUND_RESULT_CONFIRM_TEMPLATE_PATH,
        settings_path=ROUND_RESULT_CONFIRM_SETTINGS_PATH,
    )
    MATCH_RESULT_CONFIRM_TEMPLATE = load_png_template_matcher(
        template_path=MATCH_RESULT_CONFIRM_TEMPLATE_PATH,
        settings_path=MATCH_RESULT_CONFIRM_SETTINGS_PATH,
    )

    def __init__(self, context: ScreenContext) -> None:
        super().__init__(context=context)
        self._metadata: MatchMetadata | None = None
        self._start_match_event: StartMatchEvent | None = None
        self._new_round_event: NewRoundEvent | None = None
        self._new_round_operation_specification: (
            _OperationCandidatesSpecification | None
        ) = None
        self._operation_candidates_observed_at: dt.datetime | None = None
        self._state_store = MatchStateStore()
        self._game_end_notified = False

    @classmethod
    @override
    def detection_spec(cls) -> ScreenDetectionSpec:
        return ScreenDetectionSpec(predicate=cls._matches_seat_indicator)

    @override
    async def before_callback(self) -> None:
        await self._move_mouse_away_from_hand()
        timeout = asyncio.timeout(MATCH_INITIALIZATION_TIMEOUT_SECONDS)
        try:
            async with timeout:
                await self._initialize()
        except MatchMetadataUnsupportedError as error:
            await self._raise_unsupported_match(cause=error)
        except MessageDecodeError as error:
            await self._raise_inconsistent_message(
                "Match state initialization failed.",
                cause=error,
            )
        except TimeoutError as error:
            if not timeout.expired():
                raise
            await self._raise_inconsistent_message(
                "An initial match snapshot did not arrive.",
                cause=error,
            )

    @_screen_api
    @_requires_active
    async def get_state(self) -> MatchState:
        state = self._get_match_state()
        if self._is_round_terminal_state(state):
            return state
        while (message := self._get_sniffer_message_nowait()) is not None:
            await self._apply_match_message_with_screen_errors(
                message,
                inconsistent_message="Match state update failed.",
            )
            state = self._get_match_state()
            if self._is_round_terminal_state(state):
                break
        return state

    @_screen_api
    @_requires_active
    async def wait_for_state_change(
        self,
        state: MatchState,
    ) -> MatchState | None:
        current = await self.get_state()
        if (
            state.match_id != current.match_id
            or state.self_seat != current.self_seat
            or state.version > current.version
            or (state.version == current.version and state != current)
        ):
            screenshot = await self.context.browser.screenshot()
            msg = (
                "state does not belong to the current match snapshot history."
            )
            raise ScreenInvalidArgumentError(msg, screenshot)

        if current.version > state.version:
            return current
        if self._is_round_terminal_state(current):
            event = current.round.events[-1]
            if not isinstance(event, HuleEvent | NoTileEvent | LiujuEvent):
                msg = "A terminal match state must end with a terminal event."
                raise RuntimeError(msg)
            deferred_game_end_notifications: list[DecodedSnifferMessage] = []
            try:
                if await self._advance_terminal_event_screen(
                    event,
                    deferred_game_end_notifications=(
                        deferred_game_end_notifications
                    ),
                ):
                    await self._click_result_confirmation_or_wait(
                        self.ROUND_RESULT_CONFIRM_TEMPLATE,
                        deferred_game_end_notifications=(
                            deferred_game_end_notifications
                        ),
                    )
            finally:
                if deferred_game_end_notifications:
                    self._prepend_sniffer_messages(
                        deferred_game_end_notifications
                    )
            return await self._wait_for_round_transition()

        while True:
            message = await self._get_sniffer_message()
            await self._apply_match_message_with_screen_errors(
                message,
                inconsistent_message=(
                    "Match state update failed while waiting."
                ),
            )
            current = self._get_match_state()
            if current.version > state.version:
                return current

    @_screen_api
    @_requires_active
    async def operate(self, operation: MatchOperation) -> MatchState:
        state = await self.get_state()
        candidates = state.round.operation_candidates
        if candidates is None:
            screenshot = await self.context.browser.screenshot()
            msg = "No operation is currently available."
            raise ScreenInvalidOperationError(msg, screenshot)
        if operation not in candidates.operations:
            screenshot = await self.context.browser.screenshot()
            msg = "operation is not one of the current candidates."
            raise ScreenInvalidArgumentError(msg, screenshot)

        operations = candidates.operations
        round_state = state.round
        self_seat = state.self_seat
        player_count = len(state.players)
        match operation:
            case DapaiOperation():
                await self._operate_dapai(operation, round_state, self_seat)
            case ChiOperation():
                await self._operate_chi(operation, operations)
            case PengOperation():
                await self._operate_peng(operation, operations)
            case AngangOperation():
                await self._operate_angang(operation, operations)
            case DaminggangOperation():
                await self._operate_daminggang(operation, operations)
            case JiagangOperation():
                await self._operate_jiagang(operation, operations)
            case LiqiOperation():
                await self._operate_liqi(operation, round_state, self_seat)
            case ZimohuOperation():
                await self._operate_zimohu(operation, operations, player_count)
            case RongOperation():
                await self._operate_rong(operation, operations, player_count)
            case LiujuOperation():
                await self._operate_liuju(operation, operations)
            case BabeiOperation():
                await self._operate_babei(operation, operations)
            case SkipOperation():
                await self._operate_skip(operation, operations, player_count)
            case _ as unreachable:
                assert_never(unreachable)

        previous_version = state.version
        while True:
            message = await self._get_sniffer_message()
            await self._apply_match_message_with_screen_errors(
                message,
                inconsistent_message=(
                    "Match state update failed while operating."
                ),
            )

            current = self._state_store.state
            if current is None:
                msg = "MatchScreen has not been initialized."
                raise RuntimeError(msg)
            if current.version == previous_version:
                continue

            event = current.round.events[-1]
            if self._event_completes_operation(
                current, event, operation
            ) or self._event_preempts_operation(current, event, operation):
                return current
            screenshot = await self.context.browser.screenshot()
            msg = (
                "Match state changed before the requested operation completed."
            )
            raise ScreenInconsistentMessageError(msg, screenshot)

    @classmethod
    def _matches_seat_indicator(cls, screenshot: object) -> bool:
        return any(
            template.matches(screenshot)
            for template in cls.SEAT_INDICATOR_TEMPLATES
        )

    async def _initialize(self) -> None:
        while self._state_store.state is None:
            message = await self._get_sniffer_message()
            self._apply_match_message(message)

    async def _apply_match_message_with_screen_errors(
        self,
        message: DecodedSnifferMessage,
        *,
        inconsistent_message: str,
    ) -> None:
        try:
            if await self._prepend_reordered_live_actions(message):
                return
            self._apply_match_message(message)
        except MatchMetadataUnsupportedError as error:
            await self._raise_unsupported_match(cause=error)
        except MessageDecodeError as error:
            await self._raise_inconsistent_message(
                inconsistent_message,
                cause=error,
            )

    def _apply_match_message(
        self,
        message: DecodedSnifferMessage,
    ) -> None:
        name = message.raw.name
        if name in {
            _GAME_END_NOTIFICATION_NAME,
            _ACTIVITY_REWARD_NOTIFICATION_NAME,
        } and not self._is_inbound_notice(message):
            msg = f"{name.removeprefix('.lq.')} must be an inbound Notice."
            raise MessageDecodeError(msg)
        if name == _GAME_END_NOTIFICATION_NAME:
            self._log_sniffer_message(message)
            self._game_end_notified = True
            return
        if name == AUTH_GAME_NAME:
            self._log_sniffer_message(message)
            self._apply_auth_game(message)
            self._try_initialize_state()
            return
        if name != ACTION_PROTOTYPE_NAME:
            self._log_sniffer_message(message)
            return

        if not isinstance(message, DecodedNotice):
            msg = "ActionPrototype must be a Notice."
            raise MessageDecodeError(msg)
        event, operation, decoded_message = decode_live_action(message)
        _logger.info(_format_sniffer_message_for_log(decoded_message))
        if self._state_store.state is None:
            self._apply_initialization_event(event, operation)
            self._try_initialize_state()
        else:
            self._apply_active_event(event, operation)
        self._operation_candidates_observed_at = (
            message.raw.observed_at if operation is not None else None
        )

    @staticmethod
    def _log_sniffer_message(
        message: DecodedSnifferMessage,
    ) -> None:
        name = message.raw.name
        formatted_message = _format_sniffer_message_for_log(message)
        if name in _DEBUG_MESSAGE_NAMES:
            # Heartbeats and network probes are frequent and carry no
            # match state, so keep them out of the information log.
            _logger.debug(formatted_message)
            return
        if name in _WARNING_MESSAGE_NAMES:
            # Login traffic can indicate a reconnect. Make it visible
            # without treating that as a failure.
            _logger.warning(formatted_message)
            return
        _logger.info(formatted_message)

    def _apply_auth_game(self, message: DecodedSnifferMessage) -> None:
        if not isinstance(message, DecodedRequestResponse):
            msg = "authGame must be a request/response."
            raise MessageDecodeError(msg)
        self_account_id = self.context.account_id
        if self_account_id is None:
            msg = "Match metadata requires a self account ID."
            raise MessageDecodeError(msg)
        metadata = decode_match_metadata(message, self_account_id)
        if self._metadata is not None and self._metadata != metadata:
            msg = "authGame metadata must not change during initialization."
            raise MessageDecodeError(msg)
        self._metadata = metadata

    def _apply_initialization_event(
        self,
        event: MatchEvent,
        operation: _OperationCandidatesSpecification | None,
    ) -> None:
        match event:
            case StartMatchEvent():
                if operation is not None:
                    msg = "ActionMJStart must not contain operations."
                    raise MessageDecodeError(msg)
                if self._start_match_event is not None:
                    msg = "ActionMJStart must not be repeated."
                    raise MessageDecodeError(msg)
                if self._new_round_event is not None:
                    msg = "ActionMJStart must precede ActionNewRound."
                    raise MessageDecodeError(msg)
                self._start_match_event = event
            case NewRoundEvent():
                if self._new_round_event is not None:
                    msg = "ActionNewRound must not be repeated."
                    raise MessageDecodeError(msg)
                expected_step = 1 if self._start_match_event is not None else 0
                if event.action_step != expected_step:
                    msg = (
                        "ActionNewRound must be step "
                        f"{expected_step} during match initialization."
                    )
                    raise MessageDecodeError(msg)
                self._new_round_event = event
                self._new_round_operation_specification = operation
            case (
                ZimoEvent()
                | DapaiEvent()
                | ChiEvent()
                | PengEvent()
                | DaminggangEvent()
                | AngangEvent()
                | JiagangEvent()
                | BabeiEvent()
                | LiujuEvent()
                | NoTileEvent()
                | HuleEvent()
            ):
                msg = f"{type(event).__name__} must follow ActionNewRound."
                raise MessageDecodeError(msg)
            case _ as unreachable:
                assert_never(unreachable)

    def _try_initialize_state(self) -> None:
        if self._state_store.state is not None:
            return
        if self._metadata is None or self._new_round_event is None:
            return
        try:
            self._state_store.initialize(
                self._metadata,
                self._start_match_event,
                self._new_round_event,
                self._new_round_operation_specification,
            )
        except ValueError as error:
            msg = "Initial match state is inconsistent."
            raise MessageDecodeError(msg) from error

    def _apply_active_event(
        self,
        event: MatchEvent,
        operation: _OperationCandidatesSpecification | None,
    ) -> None:
        if isinstance(event, StartMatchEvent):
            msg = "A match initialization action must not be repeated."
            raise MessageDecodeError(msg)

        try:
            self._state_store.apply_event(event, operation)
        except ValueError as error:
            msg = f"{type(event).__name__} is inconsistent with match state."
            raise MessageDecodeError(msg) from error

    async def _operate_dapai(
        self,
        operation: DapaiOperation,
        round_state: RoundState,
        self_seat: Seat,
    ) -> None:
        is_dealer_first_discard = (
            round_state.ju == self_seat and round_state.first_draw[self_seat]
        )
        if is_dealer_first_discard:
            # Wait for the dealing animation. Moving tiles could turn
            # the intended first discard into a different one.
            await asyncio.sleep(DEALER_FIRST_DISCARD_DELAY_SECONDS)
        else:
            await self._wait_until_dapai_ui_is_ready()

        try:
            region = self._get_dapai_region(
                round_state,
                operation,
                is_dealer_first_discard=is_dealer_first_discard,
            )
        except ValueError as error:
            await self._raise_inconsistent_message(
                "A discard candidate does not match the hand layout.",
                cause=error,
            )
        await self._click_dapai_until_progress(region)
        await self._move_mouse_away_from_hand()

    async def _wait_until_dapai_ui_is_ready(self) -> None:
        observed_at = self._operation_candidates_observed_at
        if observed_at is None:
            return
        elapsed_seconds = max(0.0, (utc_now() - observed_at).total_seconds())
        remaining_seconds = max(
            0.0,
            DAPAI_UI_READY_DELAY_SECONDS - elapsed_seconds,
        )
        if remaining_seconds > 0.0:
            await asyncio.sleep(remaining_seconds)

    @classmethod
    def _get_dapai_region(
        cls,
        round_state: RoundState,
        operation: DapaiOperation | LiqiOperation,
        *,
        is_dealer_first_discard: bool,
    ) -> Region:
        use_zimopai_region = operation.moqie or (
            is_dealer_first_discard and round_state.zimopai == operation.tile
        )
        if use_zimopai_region:
            if round_state.zimopai != operation.tile:
                msg = "The discard tile does not match zimopai."
                raise ValueError(msg)
            shoupai_count = len(round_state.shoupai)
            if shoupai_count not in {1, 4, 7, 10, 13}:
                msg = "The hand size has no zimopai display position."
                raise ValueError(msg)
            return cls.ZIMOPAI_REGIONS[(shoupai_count - 1) // 3]

        try:
            index = round_state.shoupai.index(operation.tile)
        except ValueError:
            msg = "The discard tile is not in shoupai."
            raise ValueError(msg) from None
        return Region(
            left=(
                cls.HAND_TILE_REGION.left
                + int(index * cls.HAND_TILE_HORIZONTAL_INTERVAL)
            ),
            top=cls.HAND_TILE_REGION.top,
            width=cls.HAND_TILE_REGION.width,
            height=cls.HAND_TILE_REGION.height,
        )

    async def _click_dapai_until_progress(self, region: Region) -> None:
        # An input message can arrive while the preceding hand animation
        # still blocks the UI. Retry clicks that may have been ignored,
        # stopping only when an authoritative progress message arrives.
        loop = asyncio.get_running_loop()
        while True:
            await self.click_region(region)
            retry_at = loop.time() + DAPAI_CLICK_RETRY_INTERVAL_SECONDS
            while True:
                timeout = asyncio.timeout_at(retry_at)
                try:
                    async with timeout:
                        message = await self._get_sniffer_message()
                except TimeoutError:
                    if not timeout.expired():
                        raise
                    break

                if message.raw.name in _DAPAI_CLICK_PROGRESS_MESSAGE_NAMES:
                    self._prepend_sniffer_message(message)
                    return

                await self._apply_match_message_with_screen_errors(
                    message,
                    inconsistent_message=(
                        "Match state update failed while retrying a discard."
                    ),
                )

    async def _operate_chi(
        self,
        operation: ChiOperation,
        operations: tuple[MatchOperation, ...],
    ) -> None:
        chi_operations = tuple(
            candidate
            for candidate in operations
            if isinstance(candidate, ChiOperation)
        )
        if not (
            _SINGLE_FULU_CANDIDATE_COUNT
            <= len(chi_operations)
            <= _MAX_CHI_CANDIDATE_COUNT
        ):
            error = ValueError("The number of chi candidates must be 1 to 5.")
            await self._raise_inconsistent_message(
                "Chi candidates do not match the supported UI layout.",
                cause=error,
            )
        await self._operate_chi_peng(
            operation,
            chi_operations,
            self.CHI_BUTTON_TEMPLATE,
        )

    async def _operate_peng(
        self,
        operation: PengOperation,
        operations: tuple[MatchOperation, ...],
    ) -> None:
        peng_operations = tuple(
            candidate
            for candidate in operations
            if isinstance(candidate, PengOperation)
        )
        if not (
            _SINGLE_FULU_CANDIDATE_COUNT
            <= len(peng_operations)
            <= _MAX_PENG_CANDIDATE_COUNT
        ):
            error = ValueError("The number of peng candidates must be 1 or 2.")
            await self._raise_inconsistent_message(
                "Peng candidates do not match the supported UI layout.",
                cause=error,
            )
        await self._operate_chi_peng(
            operation,
            peng_operations,
            self.PENG_BUTTON_TEMPLATE,
        )

    async def _operate_chi_peng[T: ChiOperation | PengOperation](
        self,
        operation: T,
        operations: tuple[T, ...],
        button_template: TemplateMatcher,
    ) -> None:
        if not await self._click_operation_button_or_detect_progress(
            button_template
        ):
            return

        if len(operations) >= _MIN_MULTIPLE_FULU_CANDIDATE_COUNT:
            index = operations.index(operation)
            selection_region = self._get_chi_peng_combination_region(
                len(operations),
                index,
            )
            await asyncio.sleep(OPERATION_OPTION_DISPLAY_DELAY_SECONDS)
            # A higher-priority action can remove the candidate UI
            # while it is opening. Recheck the queue before clicking a
            # position that may already belong to a different screen.
            if await self._prepend_pending_action_while_waiting_for_ui():
                return
            await self.click_region(selection_region)
        await asyncio.sleep(HAND_SLIDE_DELAY_SECONDS)

    @classmethod
    def _get_chi_peng_combination_region(
        cls,
        candidate_count: int,
        index: int,
    ) -> Region:
        if not (
            _MIN_MULTIPLE_FULU_CANDIDATE_COUNT
            <= candidate_count
            <= _MAX_CHI_CANDIDATE_COUNT
        ):
            msg = "Chi/peng combination count must be between 2 and 5."
            raise ValueError(msg)
        if not 0 <= index < candidate_count:
            msg = "Chi/peng combination index is out of range."
            raise ValueError(msg)

        return Region(
            left=(
                cls.CHI_PENG_COMBINATION_REGION.left
                - candidate_count * cls.CHI_PENG_COMBINATION_CENTERING_INTERVAL
                + index * cls.CHI_PENG_COMBINATION_HORIZONTAL_INTERVAL
            ),
            top=cls.CHI_PENG_COMBINATION_REGION.top,
            width=cls.CHI_PENG_COMBINATION_REGION.width,
            height=cls.CHI_PENG_COMBINATION_REGION.height,
        )

    async def _operate_angang(
        self,
        operation: AngangOperation,
        operations: tuple[MatchOperation, ...],
    ) -> None:
        angang_operations = tuple(
            candidate
            for candidate in operations
            if isinstance(candidate, AngangOperation)
        )
        if not (
            _SINGLE_FULU_CANDIDATE_COUNT
            <= len(angang_operations)
            <= _MAX_ANGANG_JIAGANG_CANDIDATE_COUNT
        ):
            error = ValueError(
                "The number of angang candidates must be 1 to 3."
            )
            await self._raise_inconsistent_message(
                "Angang candidates do not match the supported UI layout.",
                cause=error,
            )

        await self._operate_angang_jiagang(
            operation,
            angang_operations,
            operation_name="angang",
        )

    async def _operate_daminggang(
        self,
        operation: DaminggangOperation,
        operations: tuple[MatchOperation, ...],
    ) -> None:
        daminggang_operations = tuple(
            candidate
            for candidate in operations
            if isinstance(candidate, DaminggangOperation)
        )
        if daminggang_operations != (operation,):
            error = ValueError(
                "The number of daminggang candidates must be one."
            )
            await self._raise_inconsistent_message(
                "Daminggang candidates do not match the supported UI layout.",
                cause=error,
            )
        if not await self._click_operation_button_or_detect_progress(
            self.GANG_BUTTON_TEMPLATE
        ):
            return
        await asyncio.sleep(HAND_SLIDE_DELAY_SECONDS)

    async def _operate_jiagang(
        self,
        operation: JiagangOperation,
        operations: tuple[MatchOperation, ...],
    ) -> None:
        jiagang_operations = tuple(
            candidate
            for candidate in operations
            if isinstance(candidate, JiagangOperation)
        )
        if not (
            _SINGLE_FULU_CANDIDATE_COUNT
            <= len(jiagang_operations)
            <= _MAX_ANGANG_JIAGANG_CANDIDATE_COUNT
        ):
            error = ValueError(
                "The number of jiagang candidates must be 1 to 3."
            )
            await self._raise_inconsistent_message(
                "Jiagang candidates do not match the supported UI layout.",
                cause=error,
            )

        await self._operate_angang_jiagang(
            operation,
            jiagang_operations,
            operation_name="jiagang",
        )

    async def _operate_angang_jiagang[T: AngangOperation | JiagangOperation](
        self,
        operation: T,
        operations: tuple[T, ...],
        *,
        operation_name: str,
    ) -> None:
        if not await self._click_operation_button_or_detect_progress(
            self.GANG_BUTTON_TEMPLATE
        ):
            return

        if len(operations) == _SINGLE_FULU_CANDIDATE_COUNT:
            await asyncio.sleep(HAND_SLIDE_DELAY_SECONDS)
            return

        await asyncio.sleep(OPERATION_OPTION_DISPLAY_DELAY_SECONDS)
        # Another player's winning action can remove the candidate UI
        # during its opening animation, so do not click a stale
        # position.
        if await self._prepend_pending_action_while_waiting_for_ui():
            return

        if len(operations) == _MAX_ANGANG_JIAGANG_CANDIDATE_COUNT:
            # The three-candidate layout has not been observed, so its
            # coordinates cannot be selected safely.
            screenshot = await self.context.browser.screenshot()
            msg = (
                f"Selecting from three {operation_name} candidates is not "
                "implemented. Please provide the information requested in "
                "the project README."
            )
            raise ScreenNotImplementedOperationError(msg, screenshot)

        index = operations.index(operation)
        await self.click_region(
            self.ANGANG_JIAGANG_TWO_CANDIDATE_REGIONS[index]
        )
        await asyncio.sleep(HAND_SLIDE_DELAY_SECONDS)

    async def _operate_liqi(
        self,
        operation: LiqiOperation,
        round_state: RoundState,
        self_seat: Seat,
    ) -> None:
        # The button may not be drawn when its operation message
        # arrives.
        # Wait until it can be clicked or the opportunity disappears.
        while True:
            if await self._prepend_pending_action_while_waiting_for_ui():
                return
            if await self.click_template_if_present(self.LIQI_BUTTON_TEMPLATE):
                break
            await asyncio.sleep(
                OPERATION_BUTTON_DETECTION_RETRY_INTERVAL_SECONDS
            )

        await asyncio.sleep(OPERATION_OPTION_DISPLAY_DELAY_SECONDS)
        # The opportunity can disappear while discard candidates are
        # opening. Check authoritative messages before clicking a tile.
        if await self._prepend_pending_action_while_waiting_for_ui():
            return

        is_dealer_first_discard = (
            round_state.ju == self_seat and round_state.first_draw[self_seat]
        )
        try:
            region = self._get_dapai_region(
                round_state,
                operation,
                is_dealer_first_discard=is_dealer_first_discard,
            )
        except ValueError as error:
            await self._raise_inconsistent_message(
                "A liqi candidate does not match the hand layout.",
                cause=error,
            )
        await self._click_dapai_until_progress(region)
        await self._move_mouse_away_from_hand()

    async def _operate_zimohu(
        self,
        operation: ZimohuOperation,
        operations: tuple[MatchOperation, ...],
        player_count: int,
    ) -> None:
        zimohu_operations = tuple(
            candidate
            for candidate in operations
            if isinstance(candidate, ZimohuOperation)
        )
        if zimohu_operations != (operation,):
            error = ValueError("The number of zimohu candidates must be one.")
            await self._raise_inconsistent_message(
                "Zimohu candidates do not match the supported UI layout.",
                cause=error,
            )

        await self._enable_auto_hule(player_count)

    async def _operate_rong(
        self,
        operation: RongOperation,
        operations: tuple[MatchOperation, ...],
        player_count: int,
    ) -> None:
        rong_operations = tuple(
            candidate
            for candidate in operations
            if isinstance(candidate, RongOperation)
        )
        if rong_operations != (operation,):
            error = ValueError("The number of rong candidates must be one.")
            await self._raise_inconsistent_message(
                "Rong candidates do not match the supported UI layout.",
                cause=error,
            )

        await self._enable_auto_hule(player_count)

    async def _enable_auto_hule(self, player_count: int) -> None:
        region = (
            self.AUTO_HULE_TOGGLE_SANMA_REGION
            if player_count == 3  # noqa: PLR2004
            else self.AUTO_HULE_TOGGLE_YONMA_REGION
        )
        await self.click_region(region, warp=True)

    async def _operate_liuju(
        self,
        operation: LiujuOperation,
        operations: tuple[MatchOperation, ...],
    ) -> None:
        liuju_operations = tuple(
            candidate
            for candidate in operations
            if isinstance(candidate, LiujuOperation)
        )
        if liuju_operations != (operation,):
            error = ValueError("The number of liuju candidates must be one.")
            await self._raise_inconsistent_message(
                "Liuju candidates do not match the supported UI layout.",
                cause=error,
            )
        if not await self._click_operation_button_or_detect_progress(
            self.LIUJU_BUTTON_TEMPLATE
        ):
            return

    async def _operate_babei(
        self,
        operation: BabeiOperation,
        operations: tuple[MatchOperation, ...],
    ) -> None:
        babei_operations = tuple(
            candidate
            for candidate in operations
            if isinstance(candidate, BabeiOperation)
        )
        if babei_operations != (operation,):
            error = ValueError("The number of babei candidates must be one.")
            await self._raise_inconsistent_message(
                "Babei candidates do not match the supported UI layout.",
                cause=error,
            )
        if not await self._click_operation_button_or_detect_progress(
            self.BABEI_BUTTON_TEMPLATE
        ):
            return
        await asyncio.sleep(HAND_SLIDE_DELAY_SECONDS)

    async def _operate_skip(
        self,
        operation: SkipOperation,
        operations: tuple[MatchOperation, ...],
        player_count: int,
    ) -> None:
        skip_operations = tuple(
            candidate
            for candidate in operations
            if isinstance(candidate, SkipOperation)
        )
        if skip_operations != (operation,):
            error = ValueError("The number of skip candidates must be one.")
            await self._raise_inconsistent_message(
                "Skip candidates do not match the supported UI layout.",
                cause=error,
            )

        uses_no_call_toggle = False
        for candidate in operations:
            if isinstance(candidate, RongOperation):
                uses_no_call_toggle = False
                break
            if isinstance(
                candidate,
                ChiOperation | PengOperation | DaminggangOperation,
            ):
                uses_no_call_toggle = True

        if uses_no_call_toggle:
            await self._skip_call_with_no_call_toggle(player_count)
            return
        await self._click_skip_button_or_detect_progress()

    async def _skip_call_with_no_call_toggle(
        self,
        player_count: int,
    ) -> None:
        region = (
            self.NO_CALL_TOGGLE_SANMA_REGION
            if player_count == 3  # noqa: PLR2004
            else self.NO_CALL_TOGGLE_YONMA_REGION
        )
        await self.click_region(region, warp=True)
        try:
            while True:
                message = await self._get_sniffer_message()
                if message.raw.name in _NO_CALL_SKIP_COMPLETION_MESSAGE_NAMES:
                    self._prepend_sniffer_message(message)
                    return
                await self._apply_match_message_with_screen_errors(
                    message,
                    inconsistent_message=(
                        "Match state update failed while skipping a call."
                    ),
                )
        finally:
            # Preemption can finish the skip before this cleanup runs,
            # but leaving the toggle enabled would affect later turns.
            await self.click_region(region, warp=True)

    async def _click_skip_button_or_detect_progress(self) -> None:
        while True:
            observed_message_names: set[str] = set()
            if await self._prepend_pending_action_while_waiting_for_ui(
                observed_message_names=observed_message_names
            ):
                return
            if await self.click_template_if_present(
                self.SKIP_BUTTON_TEMPLATE,
                warp=True,
            ):
                return
            await self._raise_if_input_response_without_button(
                observed_message_names
            )
            await asyncio.sleep(
                OPERATION_BUTTON_DETECTION_RETRY_INTERVAL_SECONDS
            )

    async def _click_operation_button_or_detect_progress(
        self,
        button_template: TemplateMatcher,
    ) -> bool:
        # Determine whether the operation button can be clicked or the
        # opportunity disappears before the click. The authoritative
        # event is verified later by the normal operation pipeline.
        while True:
            observed_message_names: set[str] = set()
            if await self._prepend_pending_action_while_waiting_for_ui(
                observed_message_names=observed_message_names
            ):
                return False
            if await self.click_template_if_present(button_template):
                return True
            await self._raise_if_input_response_without_button(
                observed_message_names
            )
            await asyncio.sleep(
                OPERATION_BUTTON_DETECTION_RETRY_INTERVAL_SECONDS
            )

    async def _prepend_pending_action_while_waiting_for_ui(
        self,
        *,
        additional_progress_message_names: frozenset[str] = frozenset(),
        deferred_game_end_notifications: (
            list[DecodedSnifferMessage] | None
        ) = None,
        reject_confirm_new_round: bool = False,
        observed_message_names: set[str] | None = None,
    ) -> bool:
        while (message := self._get_sniffer_message_nowait()) is not None:
            if observed_message_names is not None:
                observed_message_names.add(message.raw.name)
            if (
                reject_confirm_new_round
                and message.raw.name == _CONFIRM_NEW_ROUND_NAME
            ):
                self._log_sniffer_message(message)
                error = ValueError(
                    "confirmNewRound arrived before the winning "
                    "confirmation UI was handled."
                )
                await self._raise_inconsistent_message(
                    "The winning confirmation screen did not advance.",
                    cause=error,
                )
            if (
                deferred_game_end_notifications is not None
                and message.raw.name == _GAME_END_NOTIFICATION_NAME
                and self._is_inbound_notice(message)
            ):
                # The game-end notification can precede the result
                # confirmation UI. Defer state handling until the
                # required confirmation interaction has finished.
                deferred_game_end_notifications.append(message)
                continue
            if (
                message.raw.name == ACTION_PROTOTYPE_NAME
                or message.raw.name in additional_progress_message_names
            ):
                if deferred_game_end_notifications is not None:
                    self._prepend_sniffer_messages(
                        [*deferred_game_end_notifications, message],
                    )
                    deferred_game_end_notifications.clear()
                else:
                    self._prepend_sniffer_message(message)
                return True
            await self._apply_match_message_with_screen_errors(
                message,
                inconsistent_message=(
                    "Match state update failed while waiting for UI."
                ),
            )
        return False

    @staticmethod
    def _is_inbound_notice(message: DecodedSnifferMessage) -> bool:
        return (
            isinstance(message, DecodedNotice)
            and message.raw.direction is Direction.INBOUND
        )

    async def _raise_if_input_response_without_button(
        self,
        observed_message_names: set[str],
    ) -> None:
        if observed_message_names.isdisjoint(_OPERATION_INPUT_RESPONSE_NAMES):
            return
        # An input response alone does not prove that the UI accepted
        # the operation. Without a visible button or a subsequent
        # action, treating it as success would hide a stalled
        # presentation.
        error = ValueError(
            "An operation input response arrived without a progress "
            "action or a visible operation button."
        )
        await self._raise_inconsistent_message(
            "The operation selection screen did not advance.",
            cause=error,
        )

    async def _move_mouse_away_from_hand(self) -> None:
        # Hovering over a tile in the hand can display winning-tile
        # candidates. They may interfere with template matching, so keep
        # the cursor in the empty area immediately above the hand.
        await self.move_region(self.MOUSE_SAFE_REGION)

    def _get_match_state(self) -> MatchState:
        state = self._state_store.state
        if state is None:
            msg = "MatchScreen has not been initialized."
            raise RuntimeError(msg)
        return state

    async def _advance_terminal_event_screen(
        self,
        event: HuleEvent | NoTileEvent | LiujuEvent,
        *,
        deferred_game_end_notifications: list[DecodedSnifferMessage],
    ) -> bool:
        match event:
            case HuleEvent():
                confirmations = ((self.HULE_CONFIRM_TEMPLATE, True),) * len(
                    event.hules
                )
            case NoTileEvent():
                hule_confirmation_count = sum(
                    score.seat is not None for score in event.scores
                )
                confirmations = (
                    (self.LIUJU_CONFIRM_TEMPLATE, False),
                    *(
                        ((self.HULE_CONFIRM_TEMPLATE, True),)
                        * hule_confirmation_count
                    ),
                )
            case LiujuEvent():
                confirmations = ((self.LIUJU_CONFIRM_TEMPLATE, False),)

        for template, reject_confirm_new_round in confirmations:
            if not await self._click_result_confirmation_or_wait(
                template,
                deferred_game_end_notifications=(
                    deferred_game_end_notifications
                ),
                reject_confirm_new_round=reject_confirm_new_round,
            ):
                return False
        return True

    async def _click_result_confirmation_or_wait(
        self,
        template: TemplateMatcher,
        *,
        deferred_game_end_notifications: list[DecodedSnifferMessage],
        reject_confirm_new_round: bool = False,
    ) -> bool:
        while True:
            if await self.click_template_if_present(template):
                return True
            if await self._prepend_pending_action_while_waiting_for_ui(
                deferred_game_end_notifications=(
                    deferred_game_end_notifications
                ),
                reject_confirm_new_round=reject_confirm_new_round,
            ):
                # The confirmation screen can advance automatically
                # after its on-screen countdown. A subsequent action or
                # Screen transition proves that the button no longer
                # needs to be clicked.
                return False
            # These confirmation screens advance when their on-screen
            # three-count finishes, even if the button cannot be used.
            await asyncio.sleep(
                CONFIRMATION_BUTTON_DETECTION_RETRY_INTERVAL_SECONDS
            )

    async def _click_match_result_confirmation(self) -> None:
        message_drain_stopped = False
        observed_message_names: set[str] = set()
        while True:
            if await self.click_template_if_present(
                self.MATCH_RESULT_CONFIRM_TEMPLATE
            ):
                if not await self._consume_pending_activity_reward():
                    return
                await self._advance_event_reward_presentation()
                await self._click_additional_match_result_confirmations()
                return
            if not message_drain_stopped:
                message_drain_stopped = (
                    await self._drain_pending_match_result_messages(
                        observed_message_names
                    )
                )
                await self._advance_event_reward_if_observed(
                    observed_message_names
                )
            # Unlike the other result confirmations, the match result
            # screen does not advance automatically. A transition
            # message stops MatchScreen from draining the next Screen's
            # messages, but the confirmation button must still be
            # clicked.
            await asyncio.sleep(
                CONFIRMATION_BUTTON_DETECTION_RETRY_INTERVAL_SECONDS
            )

    async def _drain_pending_match_result_messages(
        self,
        observed_message_names: set[str],
    ) -> bool:
        return await self._prepend_pending_action_while_waiting_for_ui(
            additional_progress_message_names=_MATCH_EXIT_MESSAGE_NAMES,
            observed_message_names=observed_message_names,
        )

    async def _advance_event_reward_if_observed(
        self,
        observed_message_names: set[str],
    ) -> bool:
        if _ACTIVITY_REWARD_NOTIFICATION_NAME not in observed_message_names:
            return False
        observed_message_names.discard(_ACTIVITY_REWARD_NOTIFICATION_NAME)
        await self._advance_event_reward_presentation()
        return True

    async def _consume_pending_activity_reward(self) -> bool:
        messages_to_prepend: list[DecodedSnifferMessage] = []
        activity_reward_observed = False
        try:
            while (message := self._get_sniffer_message_nowait()) is not None:
                if message.raw.name != _ACTIVITY_REWARD_NOTIFICATION_NAME:
                    messages_to_prepend.append(message)
                    continue
                await self._apply_match_message_with_screen_errors(
                    message,
                    inconsistent_message=(
                        "Match state update failed after the match result."
                    ),
                )
                activity_reward_observed = True
        finally:
            # Only the reward notification requires Match-owned UI work.
            # Preserve every other message for the next Screen in its
            # original order.
            if messages_to_prepend:
                self._prepend_sniffer_messages(messages_to_prepend)
        return activity_reward_observed

    async def _advance_event_reward_presentation(self) -> None:
        while (
            await self.find_template(self.MATCH_RESULT_CONFIRM_TEMPLATE)
            is None
        ):
            # Event rewards can leave an input-blocking presentation
            # after the match result. Advance it outside the area where
            # the following confirmation button appears.
            await self.click_region(self.EVENT_REWARD_ADVANCE_REGION)
            await asyncio.sleep(
                CONFIRMATION_BUTTON_DETECTION_RETRY_INTERVAL_SECONDS
            )

    async def _click_additional_match_result_confirmations(self) -> None:
        while True:
            if not await self.click_template_if_present(
                self.MATCH_RESULT_CONFIRM_TEMPLATE
            ):
                return
            await asyncio.sleep(
                CONFIRMATION_BUTTON_DETECTION_RETRY_INTERVAL_SECONDS
            )

    async def _wait_for_round_transition(self) -> MatchState | None:
        exit_messages: list[DecodedSnifferMessage] = []
        try:
            while not self._game_end_notified:
                message = await self._get_sniffer_message()
                if message.raw.name in _MATCH_EXIT_MESSAGE_NAMES:
                    exit_messages.append(message)
                    continue
                await self._apply_match_message_with_screen_errors(
                    message,
                    inconsistent_message=(
                        "Match state update failed while changing rounds."
                    ),
                )
                state = self._get_match_state()
                if not self._is_round_terminal_state(state):
                    await self._wait_for_next_round_screen()
                    return state
        finally:
            if exit_messages:
                self._prepend_sniffer_messages(exit_messages)

        await self._click_match_result_confirmation()
        self._mark_stale()
        return None

    async def _prepend_reordered_live_actions(
        self,
        message: DecodedSnifferMessage,
    ) -> bool:
        state = self._state_store.state
        if state is None:
            # Match initialization keeps its strict arrival-order
            # checks.
            return False

        expected_step = (
            0 if self._is_round_terminal_state(state) else state.round.step + 1
        )
        identity = self._get_live_action_identity(message)
        if identity is None or identity[0] <= expected_step:
            return False

        # Live actions can arrive before an earlier step. Buffer the
        # missing contiguous range and return it to the normal pipeline.
        buffered_messages = {identity[0]: message}
        while True:
            if len(buffered_messages) > _LIVE_ACTION_REORDER_BUFFER_CAPACITY:
                error = ValueError(
                    "Too many live actions arrived out of order."
                )
                await self._raise_inconsistent_message(
                    "Live actions could not be reordered.",
                    cause=error,
                )

            expected_message = buffered_messages.get(expected_step)
            if expected_message is not None:
                expected_identity = self._get_live_action_identity(
                    expected_message
                )
                if expected_step == 0 and (
                    expected_identity is None
                    or expected_identity[1] != "ActionNewRound"
                ):
                    error = ValueError(
                        "A terminal round must be followed by "
                        "ActionNewRound at step zero."
                    )
                    await self._raise_inconsistent_message(
                        "Live actions could not be reordered.",
                        cause=error,
                    )
                max_step = max(buffered_messages)
                if len(buffered_messages) == max_step - expected_step + 1:
                    self._prepend_sniffer_messages(
                        [
                            buffered_messages[step]
                            for step in range(expected_step, max_step + 1)
                        ]
                    )
                    return True

            try:
                next_message = await self._get_sniffer_message()
            except asyncio.CancelledError:
                self._prepend_sniffer_messages(
                    tuple(buffered_messages.values())
                )
                raise
            next_identity = self._get_live_action_identity(next_message)
            if next_identity is None:
                await self._apply_match_message_with_screen_errors(
                    next_message,
                    inconsistent_message=(
                        "Match state update failed while reordering "
                        "live actions."
                    ),
                )
                continue
            if next_identity[0] < expected_step:
                error = ValueError(
                    "A stale live action arrived while reordering."
                )
                await self._raise_inconsistent_message(
                    "Live actions could not be reordered.",
                    cause=error,
                )
            if next_identity[0] in buffered_messages:
                error = ValueError("Live actions contain a duplicate step.")
                await self._raise_inconsistent_message(
                    "Live actions could not be reordered.",
                    cause=error,
                )
            buffered_messages[next_identity[0]] = next_message

    @staticmethod
    def _get_live_action_identity(
        message: DecodedSnifferMessage,
    ) -> tuple[int, str] | None:
        if message.raw.name != ACTION_PROTOTYPE_NAME or not isinstance(
            message, DecodedNotice
        ):
            return None
        step = message.message.get("step")
        name = message.message.get("name")
        if (
            isinstance(step, bool)
            or not isinstance(step, int)
            or step < 0
            or not isinstance(name, str)
        ):
            return None
        return step, name

    async def _wait_for_next_round_screen(self) -> None:
        while True:
            screenshot = await self.context.browser.screenshot()
            if self._matches_seat_indicator(screenshot):
                return
            await asyncio.sleep(
                OPERATION_BUTTON_DETECTION_RETRY_INTERVAL_SECONDS
            )

    @staticmethod
    def _is_round_terminal_state(state: MatchState) -> bool:
        return isinstance(
            state.round.events[-1],
            HuleEvent | NoTileEvent | LiujuEvent,
        )

    @staticmethod
    def _event_completes_operation(
        state: MatchState,
        event: MatchEvent,
        operation: MatchOperation,
    ) -> bool:
        match operation:
            case DapaiOperation():
                return (
                    isinstance(event, DapaiEvent)
                    and event.seat == state.self_seat
                    and event.tile == operation.tile
                    and event.moqie is operation.moqie
                )
            case ChiOperation():
                return (
                    isinstance(event, ChiEvent)
                    and event.seat == state.self_seat
                    and event.from_seat == operation.from_seat
                    and event.tile == operation.tile
                    and event.consumed == operation.consumed
                )
            case PengOperation():
                return (
                    isinstance(event, PengEvent)
                    and event.seat == state.self_seat
                    and event.from_seat == operation.from_seat
                    and event.tile == operation.tile
                    and event.consumed == operation.consumed
                )
            case AngangOperation():
                return (
                    isinstance(event, AngangEvent)
                    and event.seat == state.self_seat
                    and normalize_tile_kind(event.consumed[0])
                    == normalize_tile_kind(operation.consumed[0])
                )
            case DaminggangOperation():
                return (
                    isinstance(event, DaminggangEvent)
                    and event.seat == state.self_seat
                    and event.from_seat == operation.from_seat
                    and event.tile == operation.tile
                    and event.consumed == operation.consumed
                )
            case JiagangOperation():
                return (
                    isinstance(event, JiagangEvent)
                    and event.seat == state.self_seat
                    and event.added == operation.added
                )
            case LiqiOperation():
                return (
                    isinstance(event, DapaiEvent)
                    and event.seat == state.self_seat
                    and event.tile == operation.tile
                    and event.moqie is operation.moqie
                    and (event.liqi or event.wliqi)
                )
            case ZimohuOperation():
                return (
                    isinstance(event, HuleEvent)
                    and len(event.hules) == 1
                    and event.hules[0].seat == state.self_seat
                    and event.hules[0].zimo
                    and event.hules[0].hu_tile == operation.tile
                )
            case RongOperation():
                return isinstance(event, HuleEvent) and any(
                    hule.seat == state.self_seat
                    and not hule.zimo
                    and hule.hu_tile == operation.tile
                    for hule in event.hules
                )
            case LiujuOperation():
                return (
                    isinstance(event, LiujuEvent)
                    and event.type is LiujuType.JIUZHONGJIUPAI
                    and event.seat == state.self_seat
                )
            case BabeiOperation():
                return (
                    isinstance(event, BabeiEvent)
                    and event.seat == state.self_seat
                )
            case SkipOperation():
                return True
        assert_never(operation)

    @staticmethod
    def _event_preempts_operation(
        state: MatchState,
        event: MatchEvent,
        operation: MatchOperation,
    ) -> bool:
        # Mahjong action priority can resolve another player's call or
        # win before the requested call reaches the server. That
        # outcome is an expected preemption rather than a failed UI
        # operation.
        is_opponents_hule = isinstance(event, HuleEvent) and all(
            hule.seat != state.self_seat for hule in event.hules
        )
        match operation:
            case ChiOperation():
                return (
                    isinstance(event, PengEvent | DaminggangEvent)
                    and event.seat != state.self_seat
                ) or is_opponents_hule
            case PengOperation() | DaminggangOperation():
                return is_opponents_hule
            case (
                DapaiOperation()
                | AngangOperation()
                | JiagangOperation()
                | LiqiOperation()
                | ZimohuOperation()
                | RongOperation()
                | LiujuOperation()
                | BabeiOperation()
                | SkipOperation()
            ):
                return False
        assert_never(operation)

    async def _raise_inconsistent_message(
        self,
        message: str,
        *,
        cause: BaseException,
    ) -> NoReturn:
        screenshot = await self.context.browser.screenshot()
        raise ScreenInconsistentMessageError(message, screenshot) from cause

    async def _raise_unsupported_match(
        self,
        *,
        cause: BaseException,
    ) -> NoReturn:
        screenshot = await self.context.browser.screenshot()
        msg = "The detected match type is not supported."
        raise ScreenUnexpectedStateError(msg, screenshot) from cause
