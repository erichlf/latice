from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from enum import Enum, auto
from typing import TYPE_CHECKING, Protocol

import pygame

from latice.assets import AssetLoader
from latice.ui import ocean
from latice.ui.layout import BOARD_DIMENSION, GAP, Layout, compute_layout
from latice.ui.manager import ScreenId
from latice.ui.theme import Theme

if TYPE_CHECKING:
    from latice.game import Payment
    from latice.tiles import Tile

COUNT_BUTTON_WIDTH = 64
COUNT_BUTTON_HEIGHT = 28
COUNT_BUTTON_GAP = 8
COUNT_BUTTON_STRIDE = COUNT_BUTTON_WIDTH + COUNT_BUTTON_GAP
NAME_FIELD_WIDTH = 400
NAME_FIELD_HEIGHT = 22
MAX_NAME_LENGTH = 40
NAME_FIELD_TOP = 36
NAME_FIELD_GAP = 2
NAME_FIELD_STRIDE = NAME_FIELD_HEIGHT + NAME_FIELD_GAP
KIND_TOGGLE_WIDTH = 88
KIND_TOGGLE_GAP = 2
KIND_TOGGLE_OFFSET = 8
DIFFICULTY_BUTTON_WIDTH = 84
DIFFICULTY_BUTTON_GAP = 4
DIFFICULTY_OFFSET = 8
RADIO_WIDTH = 400
RADIO_HEIGHT = 20
RADIO_TOP_GAP = 6
RADIO_GAP = 1
RADIO_STRIDE = RADIO_HEIGHT + RADIO_GAP
RADIO_MARKER_INSET = 3
RADIO_MARKER_SIZE = 14
RADIO_TEXT_OFFSET = 24
MODE_HEADING_HEIGHT = 14
MODE_HEADING_GAP = 2
MODE_OPTION_WIDTH = 236
MODE_OPTION_HEIGHT = 20
MODE_COLUMN_GAP = 8
MODE_ROW_GAP = 2
MODE_COLUMNS = 3
MODE_TOP_GAP = 6
MODE_GROUP_GAP = 3
START_BUTTON_WIDTH = 160
START_BUTTON_HEIGHT = 34
ERROR_HEIGHT = 20
ERROR_GAP = 26
HINT_HEIGHT = 16
HINT_GAP = 3
HINT_FONT_SIZE = 14
PANEL_FONT_SIZES = (24, 22, 20, 18, 16, 14, 12, 10)
OVERLAY_CARD_WIDTH = 480
OVERLAY_CARD_HEIGHT = 260
OVERLAY_PADDING = 24
OVERLAY_BUTTON_GAP = 12
OVERLAY_BUTTON_HEIGHT = 40
OVERLAY_BUTTON_WIDTH = (
    OVERLAY_CARD_WIDTH - 2 * OVERLAY_PADDING - OVERLAY_BUTTON_GAP
) // 2
OVERLAY_HEADING_FONT_SIZE = 32
OVERLAY_TEXT_FONT_SIZE = 22
OVERLAY_LINE_GAP = 4
OVERLAY_HEADING_TOP = OVERLAY_PADDING
OVERLAY_HEADING_HEIGHT = 32
OVERLAY_REASON_TOP = OVERLAY_HEADING_TOP + OVERLAY_HEADING_HEIGHT + OVERLAY_LINE_GAP
OVERLAY_REASON_HEIGHT = 24
OVERLAY_COUNT_TOP = OVERLAY_REASON_TOP + OVERLAY_REASON_HEIGHT + OVERLAY_LINE_GAP
OVERLAY_COUNT_HEIGHT = 18
OVERLAY_SCRIM_RGBA = (0, 0, 0, 128)
COMPUTER_ACTION_DELAY = 0.6
# Copies EndReason values from latice.game. Keep in sync: UI modules
# intentionally do not import the engine at runtime.
REASON_IMMEDIATE_WIN = "IMMEDIATE_WIN"
REASON_FORCED_PASS = "FORCED_PASS"
REASON_TIMEOUT = "TIMEOUT"
REASON_RESIGN = "RESIGN"
# Copies PlayerKind.COMPUTER from latice.ai. Keep in sync: UI modules
# intentionally do not import the engine at runtime.
COMPUTER_KIND_NAME = "COMPUTER"
BUTTON_HEIGHT = 40
BUTTON_ROWS = 3
BUTTON_STACK_HEIGHT = BUTTON_ROWS * BUTTON_HEIGHT + (BUTTON_ROWS - 1) * GAP
STATUS_LINE_COUNT = 2
SERIES_STATUS_LINE_COUNT = STATUS_LINE_COUNT + 1
RACK_SLOT_COUNT = 5
PLAYER_BLOCK_GAP = 8
PLAYER_BLOCK_LINES = 4
STONE_LINE_INDEX = PLAYER_BLOCK_LINES - 1
TIMED_PLAYER_BLOCK_LINES = PLAYER_BLOCK_LINES + 1
CLOCK_LINE_INDEX = PLAYER_BLOCK_LINES
SERIES_PLAYER_BLOCK_LINES = PLAYER_BLOCK_LINES + 1
SERIES_TIMED_PLAYER_BLOCK_LINES = TIMED_PLAYER_BLOCK_LINES + 1
SERIES_WINS_LINE_INDEX = PLAYER_BLOCK_LINES
SERIES_TIMED_WINS_LINE_INDEX = TIMED_PLAYER_BLOCK_LINES
# Copies SUN_SQUARES and MOON_SQUARE from latice.board. Keep in sync:
# UI modules intentionally do not import rules modules.
LOCAL_MOON_SQUARE = (4, 4)
LOCAL_SUN_SQUARES = frozenset(
    {
        (0, 0),
        (1, 1),
        (2, 2),
        (0, 4),
        (4, 0),
        (0, 8),
        (1, 7),
        (2, 6),
        (4, 8),
        (8, 8),
        (7, 7),
        (6, 6),
        (8, 0),
        (8, 4),
        (7, 1),
        (6, 2),
    }
)


class SwitchTo(Protocol):
    def __call__(
        self, screen_id: ScreenId, payload: object | None = None
    ) -> None: ...


class BoardProtocol(Protocol):
    def tile_at(self, pos: tuple[int, int]) -> Tile | None: ...

    def is_sun_square(self, pos: tuple[int, int]) -> bool: ...

    def is_moon_square(self, pos: tuple[int, int]) -> bool: ...

    def can_place(self, tile: Tile, pos: tuple[int, int]) -> bool: ...

    def can_shift(
        self, source: tuple[int, int], dest: tuple[int, int]
    ) -> bool: ...


class PlayerProtocol(Protocol):
    name: str
    pool: Sequence[Tile]
    rack: Sequence[Tile]
    sunstones: int
    halfstones: int
    resigned: bool


class OutcomeReasonProtocol(Protocol):
    name: str


class OutcomeProtocol(Protocol):
    winner: PlayerProtocol | None
    reason: OutcomeReasonProtocol


class ClockProtocol(Protocol):
    remaining_seconds: float | Sequence[float]
    active_player_index: int | None
    active_player: PlayerProtocol | None
    is_running: bool
    expired_player: PlayerProtocol | None
    increment_seconds: int | None


class GameProtocol(Protocol):
    board: BoardProtocol
    players: Sequence[PlayerProtocol]
    current_player: PlayerProtocol
    game_over: bool
    outcome: OutcomeProtocol | None
    is_next_move_free: bool
    free_moves_remaining: int
    wind_buyback_cost: int
    # Payloads may omit clock/update_clock at runtime (untimed games).
    clock: ClockProtocol | None

    def place_tile(
        self,
        index: int,
        pos: tuple[int, int],
        payment: Payment | None = None,
    ) -> object: ...

    def end_turn(self) -> None: ...

    def exchange_tiles(
        self,
        indices: Sequence[int],
        payment: Payment | None = None,
    ) -> None: ...

    def available_payments(self) -> tuple[Payment, ...]: ...

    def play_wind_tile(
        self,
        index: int,
        source: tuple[int, int],
        dest: tuple[int, int],
        payment: Payment | None = None,
    ) -> None: ...

    def buy_back_wind(self) -> None: ...

    def can_buy_back_wind(self) -> bool: ...

    can_undo: bool

    def undo(self) -> bool: ...

    def resign(self) -> None: ...

    # Optional at runtime: payloads may omit update_clock when untimed.
    def update_clock(self) -> bool: ...


class PanelAction(Enum):
    END_TURN = auto()
    UNDO = auto()
    EXCHANGE = auto()
    BUY_WIND = auto()
    RESIGN = auto()
    CONFIRM = auto()
    CANCEL = auto()
    PAY_SUNSTONE = auto()
    PAY_HALFSTONES = auto()


@dataclass(frozen=True)
class PanelControl:
    rect: pygame.Rect
    label: str
    enabled: bool
    action: PanelAction


class OverlayAction(Enum):
    NEW_GAME = auto()
    NEXT_GAME = auto()
    RETURN_TO_SETUP = auto()


@dataclass(frozen=True)
class OverlayButton:
    rect: pygame.Rect
    label: str
    enabled: bool
    action: OverlayAction


@dataclass(frozen=True)
class ResignDialogButton:
    rect: pygame.Rect
    label: str
    confirm: bool


class SetupBoard(Enum):
    STANDARD = auto()
    TOURNAMENT = auto()
    KIDDIE = auto()
    FAST_START = auto()
    SPIKE = auto()
    ENDGAME = auto()


class SetupTimer(Enum):
    NONE = auto()
    TURN_TIMER = auto()
    REGULATION = auto()
    BLITZ = auto()
    BULLET = auto()


class SetupMatch(Enum):
    SINGLE = auto()
    NORMAL = auto()
    CHAMPIONSHIP = auto()


class SetupPlayerKind(Enum):
    HUMAN = auto()
    COMPUTER = auto()


class SetupDifficulty(Enum):
    EASY = auto()
    NORMAL = auto()
    HARD = auto()


BOARD_OPTIONS = tuple(SetupBoard)
TIMER_OPTIONS = tuple(SetupTimer)
MATCH_OPTIONS = tuple(SetupMatch)
PLAYER_KIND_OPTIONS = tuple(SetupPlayerKind)
DIFFICULTY_OPTIONS = tuple(SetupDifficulty)
PLAYER_KIND_LABELS = {
    SetupPlayerKind.HUMAN: "Human",
    SetupPlayerKind.COMPUTER: "Computer",
}
DIFFICULTY_LABELS = {
    SetupDifficulty.EASY: "Easy",
    SetupDifficulty.NORMAL: "Normal",
    SetupDifficulty.HARD: "Hard",
}

BOARD_LABELS = {
    SetupBoard.STANDARD: "Standard",
    SetupBoard.TOURNAMENT: "Tournament-style",
    SetupBoard.KIDDIE: "Kiddie",
    SetupBoard.FAST_START: "Fast Start",
    SetupBoard.SPIKE: "Spike",
    SetupBoard.ENDGAME: "Endgame",
}
TIMER_LABELS = {
    SetupTimer.NONE: "No timer",
    SetupTimer.TURN_TIMER: "1-minute turn timer",
    SetupTimer.REGULATION: "Regulation chess clock",
    SetupTimer.BLITZ: "Blitz chess clock",
    SetupTimer.BULLET: "Bullet chess clock",
}
MATCH_LABELS = {
    SetupMatch.SINGLE: "Single game",
    SetupMatch.NORMAL: "Normal match",
    SetupMatch.CHAMPIONSHIP: "Championship match",
}

# Copies preset tile/stone counts, timer values, and match win targets from
# the engine. Keep in sync: UI modules intentionally do not import rules
# modules.
BOARD_HINTS = {
    SetupBoard.STANDARD: "Standard board: empty, standard scoring.",
    SetupBoard.TOURNAMENT: "Tournament-style: color/wind dealt evenly.",
    SetupBoard.KIDDIE: "Kiddie: one-move turns, no wind tiles.",
    SetupBoard.FAST_START: "Fast Start: 9 pre-placed tiles, 1 sunstone each.",
    SetupBoard.SPIKE: (
        "Spike: 21 pre-placed tiles, 1 sunstone + 1 halfstone each."
    ),
    SetupBoard.ENDGAME: "Endgame: 33 pre-placed tiles, 2 sunstones each.",
}
TIMER_HINTS = {
    SetupTimer.NONE: "No timer.",
    SetupTimer.TURN_TIMER: "Turn timer: 60 seconds per turn.",
    SetupTimer.REGULATION: (
        "Regulation chess clock: 300 seconds + 6-second increment."
    ),
    SetupTimer.BLITZ: "Blitz chess clock: 180 seconds + 5-second increment.",
    SetupTimer.BULLET: "Bullet chess clock: 90 seconds + 4-second increment.",
}
MATCH_HINTS = {
    SetupMatch.SINGLE: "Single game: 1 win.",
    SetupMatch.NORMAL: "Normal match: 2 wins.",
    SetupMatch.CHAMPIONSHIP: "Championship match: 3 wins.",
}


@dataclass(frozen=True)
class _ModeGroup:
    control: str
    attribute: str
    heading: str
    options: tuple[Enum, ...]
    labels: dict[Enum, str]
    hints: dict[Enum, str]


_MODE_GROUPS = (
    _ModeGroup(
        "board", "board", "Board setup", BOARD_OPTIONS, BOARD_LABELS, BOARD_HINTS
    ),
    _ModeGroup(
        "timed", "timed", "Timed mode", TIMER_OPTIONS, TIMER_LABELS, TIMER_HINTS
    ),
    _ModeGroup(
        "match", "match", "Match type", MATCH_OPTIONS, MATCH_LABELS, MATCH_HINTS
    ),
)
_MODE_GROUPS_BY_CONTROL = {group.control: group for group in _MODE_GROUPS}


@dataclass(frozen=True)
class SetupConfig:
    names: tuple[str, ...]
    starting_player_index: int
    seed: int | None
    board: SetupBoard
    timed: SetupTimer
    match: SetupMatch
    kinds: tuple[SetupPlayerKind, ...] | None = None
    difficulty: SetupDifficulty = SetupDifficulty.NORMAL

    def __post_init__(self) -> None:
        if self.kinds is None:
            kinds = tuple(SetupPlayerKind.HUMAN for _ in self.names)
        else:
            if isinstance(self.kinds, (str, bytes)):
                raise TypeError("kinds must be a sequence of SetupPlayerKind")
            kinds = tuple(self.kinds)
            if len(kinds) != len(self.names):
                raise ValueError("kinds must match player count")
            if not all(
                isinstance(kind, SetupPlayerKind) for kind in kinds
            ):
                raise TypeError(
                    "kinds must contain only SetupPlayerKind values"
                )
        object.__setattr__(self, "kinds", kinds)
        if not isinstance(self.difficulty, SetupDifficulty):
            raise TypeError("difficulty must be a SetupDifficulty")


Starter = Callable[[SetupConfig], object]


@dataclass(frozen=True)
class SetupSnapshot:
    names: tuple[str, ...]
    starting_player_index: int
    config: SetupConfig


@dataclass(frozen=True)
class GameStartPayload:
    game: object
    starter: Starter
    snapshot: SetupSnapshot
    series: object | None = None


def _arrow_delta(event: pygame.event.Event) -> int | None:
    if event.key in (pygame.K_LEFT, pygame.K_UP):
        return -1
    if event.key in (pygame.K_RIGHT, pygame.K_DOWN):
        return 1
    return None


def _cycle_option[T](options: Sequence[T], current: T, delta: int) -> T:
    return options[(options.index(current) + delta) % len(options)]


def _unpack_starter_result(
    config: SetupConfig, result: object
) -> tuple[object, object | None]:
    """Return the playable game and optional series from a starter result.

    Contract violations raise TypeError; callers that must preserve existing
    state (the Game screen New Game action) catch failures around it.
    """
    if config.match is SetupMatch.SINGLE:
        if result is None:
            raise TypeError("starter result must be a game")
        return result, None
    series = result
    game = getattr(series, "current_game", None)
    if game is None:
        raise TypeError("starter result must be a series with a current game")
    return game, series


@dataclass(frozen=True)
class PendingPlacement:
    index: int
    cell: tuple[int, int]


@dataclass(frozen=True)
class PendingExchange:
    indices: tuple[int, ...]


@dataclass(frozen=True)
class PendingWindAction:
    index: int
    source: tuple[int, int]
    dest: tuple[int, int]


class Screen:
    def __init__(
        self,
        theme: Theme,
        assets: AssetLoader,
        switch_to: SwitchTo,
    ) -> None:
        self.theme = theme
        self.assets = assets
        self.switch_to = switch_to

    def handle_event(self, event: pygame.event.Event) -> None:
        return None

    def update(self, dt: float) -> None:
        return None

    def enter(self, payload: object | None = None) -> None:
        return None

    def layout_changed(self, layout: Layout) -> None:
        return None

    def draw(self, surface: pygame.Surface, layout: Layout) -> None:
        return None

    @staticmethod
    def _fit_text(
        font: pygame.font.Font, text: str, max_width: int
    ) -> str:
        if not text or max_width <= 0:
            return ""
        if font.size(text)[0] <= max_width:
            return text
        low, high = 0, len(text)
        while low < high:
            mid = (low + high + 1) // 2
            if font.size(text[:mid])[0] <= max_width:
                low = mid
            else:
                high = mid - 1
        return text[:low]

    @staticmethod
    def _blit_text(
        surface: pygame.Surface,
        font: pygame.font.Font,
        text: str,
        color: tuple[int, int, int],
        rect: pygame.Rect,
    ) -> None:
        fitted = Screen._fit_text(font, text, rect.width - 4)
        if not fitted:
            return
        previous = surface.get_clip()
        surface.set_clip(rect)
        rendered = font.render(fitted, True, color)
        surface.blit(
            rendered,
            (rect.x + 4, rect.centery - rendered.get_height() // 2),
        )
        surface.set_clip(previous)

    def _draw_theme_header(
        self,
        surface: pygame.Surface,
        layout: Layout,
        context: str,
        detail: str,
        pill_text: str,
    ) -> None:
        theme = self.theme
        title_rect = layout.title_rect
        logo = pygame.Rect(title_rect.x, title_rect.centery - 20, 40, 40)
        ocean.draw_wave_logo(
            surface,
            logo,
            fill=theme.logo_fill,  # type: ignore[attr-defined]
            border=theme.logo_border,  # type: ignore[attr-defined]
            icon_color=theme.accent,
        )
        title_font = theme.black_font(38)  # type: ignore[attr-defined]
        title = title_font.render("Latice", True, theme.text)
        title_x = logo.right + 12
        surface.blit(
            title,
            (title_x, title_rect.centery - title.get_height() // 2),
        )

        pill_font = theme.bold_font(14)  # type: ignore[attr-defined]
        pill_label = self._fit_text(
            pill_font, pill_text, max(40, title_rect.width // 2 - 48)
        )
        pill_width = min(
            title_rect.width // 2,
            max(96, pill_font.size(pill_label)[0] + 48),
        )
        pill = pygame.Rect(
            title_rect.right - pill_width,
            title_rect.centery - 18,
            pill_width,
            36,
        )
        ocean.draw_round_rect(
            surface,
            pill,
            radius=10,
            fill=theme.pill_fill,  # type: ignore[attr-defined]
            border=theme.pill_border,  # type: ignore[attr-defined]
            border_width=1,
        )
        dot = (pill.x + 17, pill.centery)
        pygame.draw.circle(surface, theme.accent, dot, 4)
        ring = pygame.Surface((18, 18), pygame.SRCALPHA)
        pygame.draw.circle(ring, (*theme.accent, 42), (9, 9), 8)
        surface.blit(ring, (dot[0] - 9, dot[1] - 9))
        rendered_pill = pill_font.render(pill_label, True, theme.text)
        surface.blit(
            rendered_pill,
            (
                pill.x + 28,
                pill.centery - rendered_pill.get_height() // 2,
            ),
        )

        cursor = title_x + title.get_width() + 14
        limit = pill.x - 16
        if cursor + 1 >= limit:
            return
        pygame.draw.line(
            surface,
            (34, 78, 91),
            (cursor, title_rect.centery - 12),
            (cursor, title_rect.centery + 12),
            1,
        )
        cursor += 14
        context_font = theme.bold_font(17)  # type: ignore[attr-defined]
        context_text = self._fit_text(
            context_font, context, max(0, limit - cursor)
        )
        if not context_text:
            return
        rendered_context = context_font.render(
            context_text, True, theme.text
        )
        surface.blit(
            rendered_context,
            (
                cursor,
                title_rect.centery - rendered_context.get_height() // 2,
            ),
        )
        cursor += rendered_context.get_width() + 12
        if not detail or cursor + 40 >= limit:
            return
        detail_font = theme.get_font(14)
        detail_text = self._fit_text(
            detail_font, f"·  {detail}", max(0, limit - cursor)
        )
        if detail_text:
            rendered_detail = detail_font.render(
                detail_text, True, theme.muted  # type: ignore[attr-defined]
            )
            surface.blit(
                rendered_detail,
                (
                    cursor,
                    title_rect.centery
                    - rendered_detail.get_height() // 2,
                ),
            )


class SetupScreen(Screen):
    _title = "Setup"

    def __init__(
        self,
        theme: Theme,
        assets: AssetLoader,
        switch_to: SwitchTo,
        starter: Starter | None = None,
        seed: int | None = None,
    ) -> None:
        super().__init__(theme, assets, switch_to)
        self.starter = starter
        self.seed = seed
        self._layout = compute_layout((1200, 800))
        self._text_input_active = False
        self._reset_form()

    def _get_name(self, slot: int) -> str:
        return getattr(self, f"name_{slot}")

    def _set_name(self, slot: int, value: str) -> None:
        setattr(self, f"name_{slot}", value)

    def _get_kind(self, slot: int) -> SetupPlayerKind:
        return getattr(self, f"kind_{slot}")

    def _is_computer(self, slot: int) -> bool:
        return self._get_kind(slot) is SetupPlayerKind.COMPUTER

    def _append_name_text(self, slot: int, text: str) -> None:
        printable = "".join(char for char in text if char.isprintable())
        remaining = MAX_NAME_LENGTH - len(self._get_name(slot))
        if not printable or remaining <= 0:
            return
        self._set_name(
            slot, self._get_name(slot) + printable[:remaining]
        )

    def _sync_text_input(self) -> None:
        should_be_active = self.focused_control.startswith("name_")
        if should_be_active:
            slot = int(self.focused_control.removeprefix("name_"))
            should_be_active = not self._is_computer(slot)
        if should_be_active == self._text_input_active:
            return
        self._text_input_active = should_be_active
        if should_be_active:
            pygame.key.start_text_input()
        else:
            pygame.key.stop_text_input()

    def _stop_text_input(self) -> None:
        if self._text_input_active:
            self._text_input_active = False
            pygame.key.stop_text_input()

    def _build_hint(self) -> str:
        return " ".join(
            group.hints[getattr(self, group.attribute)]
            for group in _MODE_GROUPS
        )

    def _reset_form(self) -> None:
        self.player_count = 2
        self._saved_names = {
            slot: f"Player {slot}" for slot in range(1, 5)
        }
        for slot in range(1, 5):
            self._set_name(slot, f"Player {slot}")
            setattr(self, f"kind_{slot}", SetupPlayerKind.HUMAN)
        self.difficulty = SetupDifficulty.NORMAL
        self.starting_player_index = 0
        for group in _MODE_GROUPS:
            setattr(self, group.attribute, group.options[0])
        self.error_message = None
        self.hint_message = self._build_hint()
        self.focused_control = "name_1"
        self._sync_text_input()
        self._set_rects(self._layout)

    def _set_rects(self, layout: Layout) -> None:
        if self.theme.decorated:
            self._set_rects_themed(layout)
            return
        self._layout = layout
        content = layout.content_rect
        title = layout.title_rect
        form = pygame.Rect(
            content.x,
            title.bottom + self.theme.gap,
            content.width,
            content.bottom - title.bottom - self.theme.gap,
        )
        self._count_button_rects = [
            pygame.Rect(
                form.left + index * COUNT_BUTTON_STRIDE,
                form.top,
                COUNT_BUTTON_WIDTH,
                COUNT_BUTTON_HEIGHT,
            )
            for index in range(3)
        ]
        self._count_rect = self._count_button_rects[0].union(
            self._count_button_rects[-1]
        )
        self._name_rects = [
            pygame.Rect(
                form.left,
                form.top + NAME_FIELD_TOP + index * NAME_FIELD_STRIDE,
                NAME_FIELD_WIDTH,
                NAME_FIELD_HEIGHT,
            )
            for index in range(self.player_count)
        ]
        self._kind_rects = []
        for name_rect in self._name_rects:
            human_rect = pygame.Rect(
                name_rect.right + KIND_TOGGLE_OFFSET,
                name_rect.y,
                KIND_TOGGLE_WIDTH,
                name_rect.height,
            )
            computer_rect = pygame.Rect(
                human_rect.right + KIND_TOGGLE_GAP,
                name_rect.y,
                KIND_TOGGLE_WIDTH,
                name_rect.height,
            )
            self._kind_rects.append((human_rect, computer_rect))
        if self._name_rects:
            radio_top = self._name_rects[-1].bottom + RADIO_TOP_GAP
        else:
            radio_top = form.top + NAME_FIELD_TOP + RADIO_TOP_GAP
        self._radio_rects = [
            pygame.Rect(
                form.left,
                radio_top + index * RADIO_STRIDE,
                RADIO_WIDTH,
                RADIO_HEIGHT,
            )
            for index in range(self.player_count)
        ]
        difficulty_x = form.left + RADIO_WIDTH + DIFFICULTY_OFFSET
        difficulty_width = (
            3 * DIFFICULTY_BUTTON_WIDTH + 2 * DIFFICULTY_BUTTON_GAP
        )
        self._difficulty_heading_rect = pygame.Rect(
            difficulty_x,
            radio_top,
            difficulty_width,
            MODE_HEADING_HEIGHT,
        )
        difficulty_buttons_top = (
            self._difficulty_heading_rect.bottom + MODE_HEADING_GAP
        )
        self._difficulty_rects = [
            pygame.Rect(
                difficulty_x
                + index * (DIFFICULTY_BUTTON_WIDTH + DIFFICULTY_BUTTON_GAP),
                difficulty_buttons_top,
                DIFFICULTY_BUTTON_WIDTH,
                RADIO_HEIGHT,
            )
            for index in range(3)
        ]
        self._difficulty_group_rect = self._difficulty_heading_rect.unionall(
            self._difficulty_rects
        )
        if self._radio_rects:
            self._starting_rect = self._radio_rects[0].union(
                self._radio_rects[-1]
            )
            mode_top = self._radio_rects[-1].bottom + MODE_TOP_GAP
        else:
            self._starting_rect = pygame.Rect(form.left, radio_top, RADIO_WIDTH, 0)
            mode_top = radio_top + MODE_TOP_GAP
        for group in _MODE_GROUPS:
            heading_rect, rects, group_rect, mode_top = self._mode_group_rects(
                form.left, mode_top, len(group.options)
            )
            setattr(self, f"_{group.control}_heading_rect", heading_rect)
            setattr(self, f"_{group.control}_rects", rects)
            setattr(self, f"_{group.control}_group_rect", group_rect)
            mode_top += MODE_GROUP_GAP
        self._start_rect = pygame.Rect(
            form.left,
            form.bottom - START_BUTTON_HEIGHT,
            START_BUTTON_WIDTH,
            START_BUTTON_HEIGHT,
        )
        self._error_rect = pygame.Rect(
            form.left, self._start_rect.top - ERROR_GAP, form.width, ERROR_HEIGHT
        )
        self._hint_rect = pygame.Rect(
            form.left,
            self._error_rect.top - HINT_GAP - HINT_HEIGHT,
            form.width,
            HINT_HEIGHT,
        )

    def _set_rects_themed(self, layout: Layout) -> None:
        self._layout = layout
        content = layout.content_rect
        card_top = layout.title_rect.bottom + 18
        card_bottom = content.bottom - 16
        side = max(24, min(84, content.width // 14))
        card = pygame.Rect(
            content.x + side,
            card_top,
            content.width - 2 * side,
            card_bottom - card_top,
        )
        compact = card.height < 560 or card.width < 760
        metrics: dict[str, object] = {"card": card, "compact": compact}
        if compact:
            pad_x, pad_top, pad_bottom = 18, 14, 12
            col_gap, footer_h = 18, 38
            count_top_offset, count_h, count_gap = 34, 30, 6
            name_label_gap, input_h, input_gap = 12, 30, 7
            start_label_gap, start_card_h, start_gap = 10, 30, 6
            head_h, heading_gap, row_h, row_gap = 17, 4, 27, 5
            group_gap, option_gap_x = 9, 7
            error_h, hint_h, tip_h = 16, 28, 38
            start_w, start_h = 150, 34
        else:
            pad_x, pad_top, pad_bottom = 28, 22, 18
            col_gap, footer_h = 28, 44
            count_top_offset, count_h, count_gap = 38, 40, 8
            name_label_gap, input_h, input_gap = 16, 38, 10
            start_label_gap, start_card_h, start_gap = 14, 36, 8
            head_h, heading_gap, row_h, row_gap = 20, 6, 33, 7
            group_gap, option_gap_x = 12, 9
            error_h, hint_h, tip_h = 18, 34, 50
            start_w, start_h = 184, 42

        metrics.update(
            pad_x=pad_x,
            pad_top=pad_top,
            pad_bottom=pad_bottom,
            footer_h=footer_h,
            hint_h=hint_h,
            tip_h=tip_h,
            head_h=head_h,
            heading_gap=heading_gap,
            row_h=row_h,
            row_gap=row_gap,
            count_h=count_h,
            count_gap=count_gap,
            input_h=input_h,
            start_card_h=start_card_h,
        )

        footer_top = card.bottom - pad_bottom - footer_h
        self._footer_line_y = footer_top
        error_rect = pygame.Rect(
            card.x + pad_x,
            footer_top - 6 - error_h,
            card.width - 2 * pad_x,
            error_h,
        )
        content_bottom = error_rect.top - 6
        hint_rect = pygame.Rect(
            card.right - pad_x,
            content_bottom - hint_h,
            0,
            hint_h,
        )

        lx = card.x + pad_x
        inner_width = card.width - 2 * pad_x
        left_width = int((inner_width - col_gap) * 0.33)
        rx = lx + left_width + col_gap
        right_width = card.right - pad_x - rx
        hint_rect.x = rx
        hint_rect.width = right_width
        body_top = card.y + pad_top
        body_bottom = content_bottom

        left_compact = compact or self.player_count >= 4
        if left_compact:
            l_count_top_offset, l_count_h, l_count_gap = 34, 30, 6
            l_name_gap, l_input_h, l_input_gap = 6, 30, 8
            l_start_gap, l_start_card_h, l_start_gap_y = 4, 30, 6
        else:
            l_count_top_offset, l_count_h, l_count_gap = (
                count_top_offset,
                count_h,
                count_gap,
            )
            l_name_gap, l_input_h, l_input_gap = (
                name_label_gap,
                input_h,
                input_gap,
            )
            l_start_gap, l_start_card_h, l_start_gap_y = (
                start_label_gap,
                start_card_h,
                start_gap,
            )
        label_height = 16
        label_field_gap = 4
        count_width = (left_width - 2 * l_count_gap) // 3
        count_top = body_top + l_count_top_offset
        self._count_button_rects = [
            pygame.Rect(
                lx + index * (count_width + l_count_gap),
                count_top,
                count_width,
                l_count_h,
            )
            for index in range(3)
        ]
        self._count_rect = self._count_button_rects[0].union(
            self._count_button_rects[-1]
        )
        metrics.update(count_h=l_count_h)

        name_y = count_top + l_count_h + l_name_gap
        name_layout: list[dict[str, object]] = []
        self._name_rects = []
        self._kind_rects = []
        kind_pair_width = 112 if compact else 140
        kind_row_gap = 6 if compact else 8
        kind_segment_gap = 2
        kind_segment_width = (
            kind_pair_width - kind_segment_gap
        ) // 2
        name_input_width = max(
            24, left_width - kind_pair_width - kind_row_gap
        )
        kind_x = lx + left_width - kind_pair_width
        for _ in range(self.player_count):
            label_y = name_y
            input_y = label_y + label_height + label_field_gap
            rect = pygame.Rect(lx, input_y, name_input_width, l_input_h)
            human_rect = pygame.Rect(
                kind_x, input_y, kind_segment_width, l_input_h
            )
            computer_rect = pygame.Rect(
                human_rect.right + kind_segment_gap,
                input_y,
                kind_pair_width - kind_segment_width - kind_segment_gap,
                l_input_h,
            )
            name_layout.append({"label_y": label_y, "rect": rect})
            self._name_rects.append(rect)
            self._kind_rects.append((human_rect, computer_rect))
            name_y = rect.bottom + l_input_gap

        start_label_y = name_y + l_start_gap
        start_y = start_label_y + label_height + label_field_gap
        self._radio_rects = [
            pygame.Rect(
                lx,
                start_y + index * (l_start_card_h + l_start_gap_y),
                left_width,
                l_start_card_h,
            )
            for index in range(self.player_count)
        ]
        self._starting_rect = (
            self._radio_rects[0].union(self._radio_rects[-1])
            if self._radio_rects
            else pygame.Rect(lx, start_y, left_width, 0)
        )
        tip_rect = pygame.Rect(
            lx, body_bottom - tip_h, left_width, tip_h
        )
        difficulty_pad = 4 if compact else 5
        difficulty_label_h = 14 if compact else 16
        difficulty_label_gap = 2 if compact else 4
        difficulty_button_gap = 3 if compact else 4
        self._difficulty_heading_rect = pygame.Rect(
            tip_rect.x + difficulty_pad,
            tip_rect.y + difficulty_pad,
            tip_rect.width - 2 * difficulty_pad,
            difficulty_label_h,
        )
        difficulty_buttons_top = (
            self._difficulty_heading_rect.bottom + difficulty_label_gap
        )
        difficulty_buttons_width = tip_rect.width - 2 * difficulty_pad
        difficulty_button_width = (
            difficulty_buttons_width - 2 * difficulty_button_gap
        ) // 3
        difficulty_button_height = max(
            12,
            tip_rect.bottom
            - difficulty_pad
            - difficulty_buttons_top,
        )
        self._difficulty_rects = [
            pygame.Rect(
                tip_rect.x
                + difficulty_pad
                + index * (difficulty_button_width + difficulty_button_gap),
                difficulty_buttons_top,
                difficulty_button_width
                if index < 2
                else difficulty_buttons_width
                - 2 * (difficulty_button_width + difficulty_button_gap),
                difficulty_button_height,
            )
            for index in range(3)
        ]
        self._difficulty_group_rect = self._difficulty_heading_rect.unionall(
            self._difficulty_rects
        )
        metrics.update(
            lx=lx,
            rx=rx,
            left_width=left_width,
            right_width=right_width,
            body_top=body_top,
            count_top=count_top,
            name_layout=name_layout,
            start_label_y=start_label_y,
            tip_rect=tip_rect,
            hint_rect=hint_rect,
        )

        mode_y = body_top
        for group in _MODE_GROUPS:
            heading_rect = pygame.Rect(rx, mode_y, right_width, head_h)
            options_top = heading_rect.bottom + heading_gap
            option_width = (right_width - option_gap_x) // 2
            rects = []
            for index in range(len(group.options)):
                row, column = divmod(index, 2)
                rects.append(
                    pygame.Rect(
                        rx + column * (option_width + option_gap_x),
                        options_top + row * (row_h + row_gap),
                        option_width,
                        row_h,
                    )
                )
            group_rect = heading_rect.copy()
            for rect in rects:
                group_rect.union_ip(rect)
            setattr(self, f"_{group.control}_heading_rect", heading_rect)
            setattr(self, f"_{group.control}_rects", rects)
            setattr(self, f"_{group.control}_group_rect", group_rect)
            mode_y = rects[-1].bottom + group_gap

        start_rect = pygame.Rect(
            card.right - pad_x - start_w,
            footer_top + (footer_h - start_h) // 2,
            start_w,
            start_h,
        )
        self._start_rect = start_rect
        self._error_rect = error_rect
        self._hint_rect = hint_rect
        metrics.update(
            footer_top=footer_top,
            option_gap_x=option_gap_x,
            start_rect=start_rect,
        )
        self._themed_metrics = metrics

    @staticmethod
    def _mode_group_rects(
        left: int, top: int, count: int
    ) -> tuple[pygame.Rect, list[pygame.Rect], pygame.Rect, int]:
        heading_rect = pygame.Rect(
            left, top, RADIO_WIDTH, MODE_HEADING_HEIGHT
        )
        options_top = heading_rect.bottom + MODE_HEADING_GAP
        rows = (count + MODE_COLUMNS - 1) // MODE_COLUMNS
        rects = []
        for index in range(count):
            row, column = divmod(index, MODE_COLUMNS)
            rects.append(
                pygame.Rect(
                    left
                    + column * (MODE_OPTION_WIDTH + MODE_COLUMN_GAP),
                    options_top
                    + row * (MODE_OPTION_HEIGHT + MODE_ROW_GAP),
                    MODE_OPTION_WIDTH,
                    MODE_OPTION_HEIGHT,
                )
            )
        group_rect = heading_rect.copy()
        for rect in rects:
            group_rect.union_ip(rect)
        bottom = (
            options_top
            + rows * MODE_OPTION_HEIGHT
            + (rows - 1) * MODE_ROW_GAP
        )
        return heading_rect, rects, group_rect, bottom

    def _set_mode(self, group: _ModeGroup, value: Enum) -> None:
        if value is getattr(self, group.attribute):
            return
        setattr(self, group.attribute, value)
        self.error_message = None
        self.hint_message = self._build_hint()

    def _set_difficulty(self, value: SetupDifficulty) -> None:
        if not isinstance(value, SetupDifficulty):
            raise TypeError("difficulty must be a SetupDifficulty")
        if value is self.difficulty:
            return
        self.difficulty = value
        self.error_message = None

    def _renumber_computers(self) -> None:
        number = 0
        for slot in range(1, self.player_count + 1):
            if self._get_kind(slot) is SetupPlayerKind.COMPUTER:
                number += 1
                self._set_name(slot, f"Computer {number}")

    def _set_kind(self, slot: int, kind: SetupPlayerKind) -> None:
        if not isinstance(kind, SetupPlayerKind):
            raise TypeError("kind must be a SetupPlayerKind")
        if self._get_kind(slot) is kind:
            return
        if kind is SetupPlayerKind.COMPUTER:
            self._saved_names[slot] = self._get_name(slot)
        setattr(self, f"kind_{slot}", kind)
        if kind is SetupPlayerKind.HUMAN:
            self._set_name(slot, self._saved_names[slot])
        self._renumber_computers()
        self.error_message = None
        self._sync_text_input()

    def _set_starting_index(self, new_index: int) -> None:
        if new_index == self.starting_player_index:
            return
        self.starting_player_index = new_index
        self.error_message = None

    def _set_player_count(self, new_count: int) -> None:
        old_count = self.player_count
        if new_count == old_count:
            return
        if new_count > old_count:
            for slot in range(old_count + 1, new_count + 1):
                if 1 <= slot <= 4:
                    self._set_name(slot, f"Player {slot}")
                    self._saved_names[slot] = f"Player {slot}"
                    setattr(self, f"kind_{slot}", SetupPlayerKind.HUMAN)
        self.player_count = new_count
        if not 0 <= self.starting_player_index < new_count:
            self.starting_player_index = 0
        self._renumber_computers()
        if self.focused_control not in self._focus_controls():
            self._set_focus("count")
        self.error_message = None
        self._set_rects(self._layout)

    def enter(self, payload: object | None = None) -> None:
        self._reset_form()

    def layout_changed(self, layout: Layout) -> None:
        self._set_rects(layout)

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._handle_click(event.pos)
        elif event.type == pygame.KEYDOWN:
            self._handle_key_down(event)
        elif event.type == pygame.TEXTINPUT:
            self._handle_text_input(event)

    def _handle_text_input(self, event: pygame.event.Event) -> None:
        if not self.focused_control.startswith("name_"):
            return
        slot = int(self.focused_control.removeprefix("name_"))
        if self._is_computer(slot):
            return
        self._append_name_text(slot, getattr(event, "text", ""))
        self.error_message = None

    def _focus_controls(self) -> list[str]:
        controls = ["count"]
        for slot in range(1, self.player_count + 1):
            controls.extend((f"name_{slot}", f"kind_{slot}"))
        controls.extend(
            ["starting", "difficulty", "board", "timed", "match", "start"]
        )
        return controls

    def _set_focus(self, control: str) -> None:
        self.focused_control = control
        self._sync_text_input()

    def _move_focus_tab(self, step: int) -> None:
        controls = self._focus_controls()
        index = controls.index(self.focused_control)
        self._set_focus(controls[(index + step) % len(controls)])

    def _advance_focus(self) -> None:
        controls = self._focus_controls()
        index = controls.index(self.focused_control)
        self._set_focus(controls[min(index + 1, len(controls) - 1)])

    @staticmethod
    def _is_plain_int(value: object) -> bool:
        return isinstance(value, int) and not isinstance(value, bool)

    def _validate_form(self) -> str | None:
        if not self._is_plain_int(self.player_count) or self.player_count not in (2, 3, 4):
            return "Player count must be 2, 3, or 4."
        stripped_names: list[str] = []
        for slot in range(1, self.player_count + 1):
            name = self._get_name(slot).strip()
            if not name:
                return f"Player {slot} name must not be empty."
            if len(name) > MAX_NAME_LENGTH:
                return (
                    f"Player {slot} name must be at most "
                    f"{MAX_NAME_LENGTH} characters."
                )
            for earlier_slot, earlier_name in enumerate(stripped_names, start=1):
                if name == earlier_name:
                    return f"Player {slot} name duplicates Player {earlier_slot}."
            stripped_names.append(name)
        index = self.starting_player_index
        if not self._is_plain_int(index) or not 0 <= index < self.player_count:
            return "Select a starting player."
        if (
            self.timed
            in (SetupTimer.REGULATION, SetupTimer.BLITZ, SetupTimer.BULLET)
            and self.player_count != 2
        ):
            return "Chess clocks require exactly two players."
        return None

    def _attempt_start(self) -> None:
        error = self._validate_form()
        if error is not None:
            self.error_message = error
            return
        self.error_message = None
        if self.starter is None:
            raise RuntimeError("no starter is configured")
        names = tuple(
            self._get_name(slot).strip()
            for slot in range(1, self.player_count + 1)
        )
        config = SetupConfig(
            names,
            self.starting_player_index,
            self.seed,
            self.board,
            self.timed,
            self.match,
            kinds=tuple(
                self._get_kind(slot)
                for slot in range(1, self.player_count + 1)
            ),
            difficulty=self.difficulty,
        )
        result = self.starter(config)
        game, series = _unpack_starter_result(config, result)
        snapshot = SetupSnapshot(names, self.starting_player_index, config)
        self.switch_to(
            ScreenId.GAME,
            GameStartPayload(game, self.starter, snapshot, series),
        )
        self._stop_text_input()

    def _handle_key_down(self, event: pygame.event.Event) -> None:
        if event.key == pygame.K_TAB:
            shift = getattr(event, "mod", 0) & pygame.KMOD_SHIFT
            self._move_focus_tab(-1 if shift else 1)
            return
        if self.focused_control == "count":
            if event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                counts = (2, 3, 4)
                index = counts.index(self.player_count)
                delta = -1 if event.key == pygame.K_LEFT else 1
                self._set_player_count(counts[(index + delta) % 3])
            elif event.key in (pygame.K_2, pygame.K_3, pygame.K_4):
                counts_by_key = {
                    pygame.K_2: 2,
                    pygame.K_3: 3,
                    pygame.K_4: 4,
                }
                self._set_player_count(counts_by_key[event.key])
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self._advance_focus()
        elif self.focused_control == "starting":
            if event.key in (pygame.K_LEFT, pygame.K_UP):
                self._set_starting_index(
                    (self.starting_player_index - 1) % self.player_count
                )
            elif event.key in (pygame.K_RIGHT, pygame.K_DOWN):
                self._set_starting_index(
                    (self.starting_player_index + 1) % self.player_count
                )
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self._advance_focus()
        elif self.focused_control.startswith("kind_"):
            if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self._advance_focus()
                return
            delta = _arrow_delta(event)
            if delta is None:
                return
            slot = int(self.focused_control.removeprefix("kind_"))
            self._set_kind(
                slot,
                _cycle_option(PLAYER_KIND_OPTIONS, self._get_kind(slot), delta),
            )
        elif self.focused_control == "difficulty":
            if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self._advance_focus()
                return
            delta = _arrow_delta(event)
            if delta is None:
                return
            self._set_difficulty(
                _cycle_option(DIFFICULTY_OPTIONS, self.difficulty, delta)
            )
        elif self.focused_control in _MODE_GROUPS_BY_CONTROL:
            if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self._advance_focus()
                return
            delta = _arrow_delta(event)
            if delta is None:
                return
            group = _MODE_GROUPS_BY_CONTROL[self.focused_control]
            self._set_mode(
                group,
                _cycle_option(
                    group.options, getattr(self, group.attribute), delta
                ),
            )
        elif self.focused_control == "start":
            if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self._attempt_start()
        elif self.focused_control.startswith("name_"):
            slot = int(self.focused_control.removeprefix("name_"))
            if event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                controls = self._focus_controls()
                index = controls.index(self.focused_control)
                if event.key == pygame.K_LEFT:
                    index = max(0, index - 1)
                else:
                    index = min(len(controls) - 1, index + 1)
                self._set_focus(controls[index])
            elif event.key == pygame.K_RETURN:
                self._advance_focus()
            elif event.key == pygame.K_BACKSPACE:
                if self._is_computer(slot):
                    return
                self._set_name(slot, self._get_name(slot)[:-1])
                self.error_message = None

    def _handle_click(self, pos: tuple[int, int]) -> None:
        for index, rect in enumerate(self._count_button_rects):
            if rect.collidepoint(pos):
                self._set_player_count(2 + index)
                self._set_focus("count")
                return
        for index, rect in enumerate(self._name_rects):
            if rect.collidepoint(pos):
                if not self._is_computer(index + 1):
                    self._set_focus(f"name_{index + 1}")
                return
        for index, pair in enumerate(self._kind_rects):
            slot = index + 1
            for kind, rect in zip(PLAYER_KIND_OPTIONS, pair):
                if rect.collidepoint(pos):
                    self._set_kind(slot, kind)
                    self._set_focus(f"kind_{slot}")
                    return
        for index, rect in enumerate(self._radio_rects):
            if rect.collidepoint(pos):
                self._set_starting_index(index)
                self._set_focus("starting")
                return
        for index, rect in enumerate(self._difficulty_rects):
            if rect.collidepoint(pos):
                self._set_difficulty(DIFFICULTY_OPTIONS[index])
                self._set_focus("difficulty")
                return
        for group in _MODE_GROUPS:
            rects = getattr(self, f"_{group.control}_rects")
            for index, rect in enumerate(rects):
                if rect.collidepoint(pos):
                    self._set_mode(group, group.options[index])
                    self._set_focus(group.control)
                    return
        if self._start_rect.collidepoint(pos):
            self._attempt_start()

    def _draw_mode_group(
        self,
        surface: pygame.Surface,
        font: pygame.font.Font,
        group: _ModeGroup,
        heading_rect: pygame.Rect,
        rects: list[pygame.Rect],
        group_rect: pygame.Rect,
    ) -> None:
        accent = self.theme.accent
        text_color = self.theme.text
        heading_font = self.theme.get_font(20)
        self._blit_text(
            surface, heading_font, group.heading, text_color, heading_rect
        )
        selected = getattr(self, group.attribute)
        for option, rect in zip(group.options, rects):
            is_selected = option is selected
            color = accent if is_selected else text_color
            marker = pygame.Rect(
                rect.x + RADIO_MARKER_INSET,
                rect.y + RADIO_MARKER_INSET,
                RADIO_MARKER_SIZE,
                RADIO_MARKER_SIZE,
            )
            pygame.draw.rect(
                surface, color, marker, width=0 if is_selected else 2
            )
            self._blit_text(
                surface,
                font,
                group.labels[option],
                color,
                pygame.Rect(
                    rect.x + RADIO_TEXT_OFFSET,
                    rect.y,
                    rect.width - RADIO_TEXT_OFFSET,
                    rect.height,
                ),
            )
        if self.focused_control == group.control:
            pygame.draw.rect(surface, accent, group_rect, width=2)

    def _draw_kind_toggles_plain(self, surface: pygame.Surface) -> None:
        theme = self.theme
        font = theme.get_font(16)
        for index, pair in enumerate(self._kind_rects):
            slot = index + 1
            selected = self._get_kind(slot)
            for option, rect in zip(PLAYER_KIND_OPTIONS, pair):
                is_selected = option is selected
                color = theme.accent if is_selected else theme.text
                pygame.draw.rect(surface, color, rect, width=2)
                self._blit_text(
                    surface, font, PLAYER_KIND_LABELS[option], color, rect
                )
            if self.focused_control == f"kind_{slot}":
                group_rect = pair[0].union(pair[1])
                pygame.draw.rect(
                    surface, theme.accent, group_rect.inflate(4, 4), width=2
                )

    def _draw_difficulty_plain(self, surface: pygame.Surface) -> None:
        theme = self.theme
        heading_font = theme.get_font(20)
        button_font = theme.get_font(16)
        self._blit_text(
            surface,
            heading_font,
            "Difficulty",
            theme.text,
            self._difficulty_heading_rect,
        )
        for option, rect in zip(
            DIFFICULTY_OPTIONS, self._difficulty_rects
        ):
            is_selected = option is self.difficulty
            color = theme.accent if is_selected else theme.text
            pygame.draw.rect(surface, color, rect, width=2)
            self._blit_text(
                surface, button_font, DIFFICULTY_LABELS[option], color, rect
            )
        if self.focused_control == "difficulty":
            pygame.draw.rect(
                surface,
                theme.accent,
                self._difficulty_group_rect.inflate(4, 4),
                width=2,
            )

    def draw(self, surface: pygame.Surface, layout: Layout) -> None:
        if self.theme.decorated:
            self._draw_themed(surface, layout)
            return
        self._set_rects(layout)
        surface.fill(self.theme.background)
        title = self.theme.get_font(48).render(self._title, True, self.theme.text)
        surface.blit(title, title.get_rect(center=layout.title_rect.center))

        font = self.theme.get_font(24)
        accent = self.theme.accent
        text_color = self.theme.text

        for index, rect in enumerate(self._count_button_rects):
            count = 2 + index
            active = count == self.player_count
            color = accent if active else text_color
            pygame.draw.rect(surface, color, rect, width=2)
            label = font.render(str(count), True, color)
            surface.blit(label, label.get_rect(center=rect.center))
        if self.focused_control == "count":
            pygame.draw.rect(surface, accent, self._count_rect, width=2)

        for index, rect in enumerate(self._name_rects):
            slot = index + 1
            name = self._get_name(slot)
            color = self.theme.disabled if self._is_computer(slot) else text_color
            pygame.draw.rect(surface, color, rect, width=2)
            self._blit_text(surface, font, name, color, rect)
            if self.focused_control == f"name_{slot}":
                pygame.draw.rect(surface, accent, rect, width=2)
        self._draw_kind_toggles_plain(surface)

        for index, rect in enumerate(self._radio_rects):
            slot = index + 1
            name = self._get_name(slot).strip() or f"Player {slot}"
            selected = index == self.starting_player_index
            marker = pygame.Rect(
                rect.x + RADIO_MARKER_INSET,
                rect.y + RADIO_MARKER_INSET,
                RADIO_MARKER_SIZE,
                RADIO_MARKER_SIZE,
            )
            pygame.draw.rect(
                surface,
                accent if selected else text_color,
                marker,
                width=2 if not selected else 0,
            )
            self._blit_text(
                surface,
                font,
                name,
                accent if selected else text_color,
                pygame.Rect(
                    rect.x + RADIO_TEXT_OFFSET,
                    rect.y,
                    rect.width - RADIO_TEXT_OFFSET,
                    rect.height,
                ),
            )
        if self.focused_control == "starting":
            pygame.draw.rect(surface, accent, self._starting_rect, width=2)
        self._draw_difficulty_plain(surface)

        for group in _MODE_GROUPS:
            self._draw_mode_group(
                surface,
                font,
                group,
                getattr(self, f"_{group.control}_heading_rect"),
                getattr(self, f"_{group.control}_rects"),
                getattr(self, f"_{group.control}_group_rect"),
            )

        if self.hint_message:
            self._blit_text(
                surface,
                self.theme.get_font(HINT_FONT_SIZE),
                self.hint_message,
                text_color,
                self._hint_rect,
            )

        if self.error_message:
            self._blit_text(
                surface, font, self.error_message, text_color, self._error_rect
            )

        pygame.draw.rect(surface, text_color, self._start_rect, width=2)
        start_label = font.render("Start", True, text_color)
        surface.blit(
            start_label, start_label.get_rect(center=self._start_rect.center)
        )
        if self.focused_control == "start":
            pygame.draw.rect(surface, accent, self._start_rect, width=2)

    def _draw_themed_kind_toggles(
        self,
        surface: pygame.Surface,
        slot: int,
        pair: tuple[pygame.Rect, pygame.Rect],
        compact: bool,
    ) -> None:
        theme = self.theme
        accent = theme.accent
        muted = theme.muted  # type: ignore[attr-defined]
        font = theme.bold_font(12 if compact else 13)  # type: ignore[attr-defined]
        selected = self._get_kind(slot)
        for option, rect in zip(PLAYER_KIND_OPTIONS, pair):
            is_selected = option is selected
            ocean.draw_round_rect(
                surface,
                rect,
                radius=8,
                fill=theme.option_selected_fill  # type: ignore[attr-defined]
                if is_selected
                else theme.segment_fill,  # type: ignore[attr-defined]
                border=accent
                if is_selected
                else theme.segment_border,  # type: ignore[attr-defined]
                border_width=2 if is_selected else 1,
            )
            label = self._fit_text(
                font, PLAYER_KIND_LABELS[option], rect.width - 8
            )
            if label:
                rendered = font.render(
                    label, True, accent if is_selected else muted
                )
                surface.blit(
                    rendered, rendered.get_rect(center=rect.center)
                )
        if self.focused_control == f"kind_{slot}":
            group_rect = pair[0].union(pair[1])
            ocean.draw_round_rect(
                surface,
                group_rect.inflate(6, 6),
                radius=12,
                fill=(0, 0, 0, 0),
                border=accent,
                border_width=2,
            )

    def _draw_themed_difficulty(
        self, surface: pygame.Surface, compact: bool
    ) -> None:
        theme = self.theme
        accent = theme.accent
        muted = theme.muted  # type: ignore[attr-defined]
        text = theme.text
        tip: pygame.Rect = self._themed_metrics["tip_rect"]  # type: ignore[assignment]
        ocean.draw_round_rect(
            surface,
            tip,
            radius=10,
            fill=theme.hint_fill,  # type: ignore[attr-defined]
            border=theme.hint_border,  # type: ignore[attr-defined]
            border_width=1,
        )
        heading_font = theme.bold_font(12 if compact else 13)  # type: ignore[attr-defined]
        self._blit_text(
            surface,
            heading_font,
            "Difficulty",
            text,
            self._difficulty_heading_rect,
        )
        button_font = theme.bold_font(11 if compact else 12)  # type: ignore[attr-defined]
        for option, rect in zip(
            DIFFICULTY_OPTIONS, self._difficulty_rects
        ):
            is_selected = option is self.difficulty
            ocean.draw_round_rect(
                surface,
                rect,
                radius=8,
                fill=theme.option_selected_fill  # type: ignore[attr-defined]
                if is_selected
                else theme.option_fill,  # type: ignore[attr-defined]
                border=accent
                if is_selected
                else theme.option_border,  # type: ignore[attr-defined]
                border_width=2 if is_selected else 1,
            )
            label = self._fit_text(
                button_font, DIFFICULTY_LABELS[option], rect.width - 6
            )
            if label:
                rendered = button_font.render(
                    label, True, accent if is_selected else muted
                )
                surface.blit(
                    rendered, rendered.get_rect(center=rect.center)
                )
        if self.focused_control == "difficulty":
            ocean.draw_round_rect(
                surface,
                tip.inflate(4, 4),
                radius=12,
                fill=(0, 0, 0, 0),
                border=accent,
                border_width=2,
            )

    def _draw_themed(self, surface: pygame.Surface, layout: Layout) -> None:
        theme = self.theme
        self._set_rects_themed(layout)
        m = self._themed_metrics
        compact = bool(m["compact"])
        theme.paint_background(surface, layout.window_size)
        self._draw_theme_header(
            surface, layout, "Setup", "", "Local play  ·  2–4 players"
        )
        card: pygame.Rect = m["card"]  # type: ignore[assignment]
        ocean.draw_panel(
            surface,
            card,
            radius=theme.panel_radius,  # type: ignore[attr-defined]
            fill=theme.panel_fill,  # type: ignore[attr-defined]
            border=theme.panel_border,  # type: ignore[attr-defined]
            accent_top=theme.panel_accent,  # type: ignore[attr-defined]
            accent_margin=30,
            shadow_alpha=125,
            shadow_grow=10,
            shadow_offset=14,
        )
        accent = theme.accent
        muted = theme.muted  # type: ignore[attr-defined]
        text = theme.text
        lx = int(m["lx"])  # type: ignore[arg-type]
        left_width = int(m["left_width"])  # type: ignore[arg-type]
        body_top = int(m["body_top"])  # type: ignore[arg-type]

        kicker_font = theme.black_font(11)  # type: ignore[attr-defined]
        self._blit_text(
            surface,
            kicker_font,
            "PLAYERS",
            accent,
            pygame.Rect(lx, body_top, left_width, 14),
        )
        count_top = int(m["count_top"])  # type: ignore[arg-type]
        small_font = theme.bold_font(13)  # type: ignore[attr-defined]
        self._blit_text(
            surface,
            small_font,
            "How many players?",
            muted,
            pygame.Rect(lx, count_top - 18, left_width, 16),
        )
        count_font = theme.bold_font(17 if not compact else 15)  # type: ignore[attr-defined]
        for index, rect in enumerate(self._count_button_rects):
            count = 2 + index
            active = count == self.player_count
            ocean.draw_round_rect(
                surface,
                rect,
                radius=10,
                fill=theme.option_selected_fill  # type: ignore[attr-defined]
                if active
                else theme.segment_fill,  # type: ignore[attr-defined]
                border=accent
                if active
                else theme.segment_border,  # type: ignore[attr-defined]
                border_width=2 if active else 1,
            )
            label = count_font.render(
                str(count), True, accent if active else muted
            )
            surface.blit(label, label.get_rect(center=rect.center))
        if self.focused_control == "count":
            ocean.draw_round_rect(
                surface,
                self._count_rect.inflate(6, 6),
                radius=12,
                fill=(0, 0, 0, 0),
                border=accent,
                border_width=2,
            )

        name_font = theme.bold_font(15 if not compact else 14)  # type: ignore[attr-defined]
        name_label_font = theme.bold_font(12)  # type: ignore[attr-defined]
        for index, item in enumerate(m["name_layout"]):  # type: ignore[union-attr]
            slot = index + 1
            rect = item["rect"]
            self._blit_text(
                surface,
                name_label_font,
                f"Player {slot}",
                muted,
                pygame.Rect(rect.x, int(item["label_y"]), rect.width, 16),
            )
            focused = self.focused_control == f"name_{slot}"
            computer = self._is_computer(slot)
            ocean.draw_round_rect(
                surface,
                rect,
                radius=10,
                fill=theme.input_fill,  # type: ignore[attr-defined]
                border=accent
                if focused
                else (
                    theme.segment_border  # type: ignore[attr-defined]
                    if computer
                    else theme.input_border  # type: ignore[attr-defined]
                ),
                border_width=2 if focused else 1,
            )
            radius = 11 if compact or self.player_count >= 4 else 12
            ocean.draw_avatar(
                surface,
                (rect.x + radius + 8, rect.centery),
                radius,
                slot,
                theme.bold_font(11),  # type: ignore[attr-defined]
                fill=accent if index == 0 else theme.soft_fill,  # type: ignore[attr-defined]
                border=None if index == 0 else theme.soft_border,  # type: ignore[attr-defined]
                text_color=theme.accent_text  # type: ignore[attr-defined]
                if index == 0
                else muted,
            )
            name = self._get_name(slot)
            self._blit_text(
                surface,
                name_font,
                name,
                muted if computer else text,
                pygame.Rect(
                    rect.x + radius * 2 + 16,
                    rect.y,
                    max(0, rect.width - radius * 2 - 22),
                    rect.height,
                ),
            )
            self._draw_themed_kind_toggles(
                surface, slot, self._kind_rects[index], compact
            )

        self._blit_text(
            surface,
            small_font,
            "Who starts?",
            muted,
            pygame.Rect(
                lx, int(m["start_label_y"]), left_width, 16  # type: ignore[arg-type]
            ),
        )
        start_font = theme.bold_font(14 if not compact else 13)  # type: ignore[attr-defined]
        for index, rect in enumerate(self._radio_rects):
            selected = index == self.starting_player_index
            ocean.draw_round_rect(
                surface,
                rect,
                radius=10,
                fill=theme.option_selected_fill  # type: ignore[attr-defined]
                if selected
                else theme.option_fill,  # type: ignore[attr-defined]
                border=accent if selected else theme.option_border,  # type: ignore[attr-defined]
                border_width=2 if selected else 1,
            )
            center = (rect.x + 18, rect.centery)
            pygame.draw.circle(surface, accent if selected else muted, center, 6, width=0 if selected else 2)
            if selected:
                pygame.draw.circle(surface, theme.background, center, 2)
            radius = 10 if compact or self.player_count >= 4 else 11
            ocean.draw_avatar(
                surface,
                (rect.x + 42, rect.centery),
                radius,
                index + 1,
                theme.bold_font(10),  # type: ignore[attr-defined]
                fill=accent if index == 0 else theme.soft_fill,  # type: ignore[attr-defined]
                border=None if index == 0 else theme.soft_border,  # type: ignore[attr-defined]
                text_color=theme.accent_text  # type: ignore[attr-defined]
                if index == 0
                else muted,
            )
            name = self._get_name(index + 1).strip() or f"Player {index + 1}"
            self._blit_text(
                surface,
                start_font,
                name,
                text if selected else muted,
                pygame.Rect(
                    rect.x + 58,
                    rect.y,
                    rect.width - 64,
                    rect.height,
                ),
            )
        if self.focused_control == "starting":
            ocean.draw_round_rect(
                surface,
                self._starting_rect.inflate(6, 6),
                radius=12,
                fill=(0, 0, 0, 0),
                border=accent,
                border_width=2,
            )

        self._draw_themed_difficulty(surface, compact)

        group_titles = {
            "board": ("Board setup", "STARTING LAYOUT"),
            "timed": ("Timed mode", "CLOCK"),
            "match": ("Match type", "SERIES LENGTH"),
        }
        group_font = theme.bold_font(18 if not compact else 16)  # type: ignore[attr-defined]
        sub_font = theme.black_font(10)  # type: ignore[attr-defined]
        option_font = theme.bold_font(14 if not compact else 13)  # type: ignore[attr-defined]
        radio_font_height = option_font.get_height()
        for group in _MODE_GROUPS:
            heading_rect: pygame.Rect = getattr(
                self, f"_{group.control}_heading_rect"
            )
            title, subtitle = group_titles[group.control]
            self._blit_text(surface, group_font, title, text, heading_rect)
            sub_width = sub_font.size(subtitle)[0]
            if heading_rect.width - sub_width - 16 > 120:
                rendered_sub = sub_font.render(subtitle, True, muted)
                surface.blit(
                    rendered_sub,
                    (
                        heading_rect.right - sub_width,
                        heading_rect.centery
                        - rendered_sub.get_height() // 2,
                    ),
                )
            selected = getattr(self, group.attribute)
            rects: list[pygame.Rect] = getattr(
                self, f"_{group.control}_rects"
            )
            for option, rect in zip(group.options, rects):
                is_selected = option is selected
                ocean.draw_round_rect(
                    surface,
                    rect,
                    radius=8,
                    fill=theme.option_selected_fill  # type: ignore[attr-defined]
                    if is_selected
                    else theme.option_fill,  # type: ignore[attr-defined]
                    border=accent
                    if is_selected
                    else theme.option_border,  # type: ignore[attr-defined]
                    border_width=2 if is_selected else 1,
                )
                marker = (rect.x + 14, rect.centery)
                if is_selected:
                    pygame.draw.circle(surface, accent, marker, 6)
                    pygame.draw.circle(
                        surface, theme.accent_text, marker, 2  # type: ignore[attr-defined]
                    )
                else:
                    pygame.draw.circle(surface, muted, marker, 6, width=1)
                self._blit_text(
                    surface,
                    option_font,
                    group.labels[option],
                    accent if is_selected else theme.option_text,  # type: ignore[attr-defined]
                    pygame.Rect(
                        rect.x + 25,
                        rect.y + (rect.height - radio_font_height) // 2 - 1,
                        rect.width - 30,
                        radio_font_height + 2,
                    ),
                )
            if self.focused_control == group.control:
                group_rect: pygame.Rect = getattr(
                    self, f"_{group.control}_group_rect"
                )
                ocean.draw_round_rect(
                    surface,
                    group_rect.inflate(6, 6),
                    radius=12,
                    fill=(0, 0, 0, 0),
                    border=accent,
                    border_width=2,
                )

        hint_rect: pygame.Rect = m["hint_rect"]  # type: ignore[assignment]
        ocean.draw_round_rect(
            surface,
            hint_rect,
            radius=10,
            fill=theme.hint_fill,  # type: ignore[attr-defined]
            border=theme.hint_border,  # type: ignore[attr-defined]
            border_width=1,
        )
        mark = pygame.Rect(0, 0, 19, 19)
        mark.center = (hint_rect.x + 20, hint_rect.centery)
        ocean.draw_round_rect(
            surface,
            mark,
            radius=9,
            fill=theme.active_fill,  # type: ignore[attr-defined]
            border=theme.hint_border,  # type: ignore[attr-defined]
            border_width=1,
        )
        hint_mark_font = theme.bold_font(12)  # type: ignore[attr-defined]
        rendered_mark = hint_mark_font.render("i", True, accent)
        surface.blit(rendered_mark, rendered_mark.get_rect(center=mark.center))
        hint_font = theme.get_font(12 if not compact else 11)
        self._blit_text(
            surface,
            hint_font,
            self.hint_message,
            muted,
            pygame.Rect(
                mark.right + 10,
                hint_rect.y,
                hint_rect.right - mark.right - 20,
                hint_rect.height,
            ),
        )

        if self.error_message:
            ocean.draw_round_rect(
                surface,
                self._error_rect,
                radius=8,
                fill=(72, 24, 28, 180),
                border=(255, 143, 130, 80),
                border_width=1,
            )
            self._blit_text(
                surface,
                theme.bold_font(13),  # type: ignore[attr-defined]
                self.error_message,
                theme.error,  # type: ignore[attr-defined]
                self._error_rect,
            )

        pad_x = int(m["pad_x"])  # type: ignore[arg-type]
        footer_top = int(m["footer_top"])  # type: ignore[arg-type]
        pygame.draw.line(
            surface,
            (18, 54, 70),
            (card.x + pad_x, footer_top),
            (card.right - pad_x, footer_top),
            1,
        )
        self._draw_setup_keyboard_hint(
            surface,
            pygame.Rect(
                lx,
                footer_top,
                max(0, self._start_rect.x - lx - 16),
                int(m["footer_h"]),  # type: ignore[arg-type]
            ),
            compact,
        )
        ocean.draw_button(
            surface,
            self._start_rect,
            "Start Game",
            theme.bold_font(16 if not compact else 14),  # type: ignore[attr-defined]
            primary=True,
            enabled=True,
            radius=theme.button_radius,  # type: ignore[attr-defined]
            arrow=True,
        )
        if self.focused_control == "start":
            ocean.draw_round_rect(
                surface,
                self._start_rect.inflate(8, 8),
                radius=theme.button_radius + 3,  # type: ignore[attr-defined]
                fill=(0, 0, 0, 0),
                border=accent,
                border_width=2,
            )

    def _draw_setup_keyboard_hint(
        self,
        surface: pygame.Surface,
        area: pygame.Rect,
        compact: bool,
    ) -> None:
        theme = self.theme
        font = theme.bold_font(11)  # type: ignore[attr-defined]
        word_font = theme.get_font(12)
        x = area.x
        y = area.centery
        items = (
            ("Tab", "move"),
            ("Enter", "select"),
            ("Esc", "cancel"),
        )
        for key, action in items:
            key_width = font.size(key)[0] + 16
            if x + key_width + 6 + word_font.size(action)[0] > area.right:
                break
            key_rect = pygame.Rect(x, y - 11, key_width, 22)
            ocean.draw_round_rect(
                surface,
                key_rect,
                radius=6,
                fill=theme.soft_fill,  # type: ignore[attr-defined]
                border=theme.soft_border,  # type: ignore[attr-defined]
                border_width=1,
            )
            rendered = font.render(key, True, theme.text)
            surface.blit(rendered, rendered.get_rect(center=key_rect.center))
            x = key_rect.right + 6
            rendered_action = word_font.render(
                action, True, theme.muted  # type: ignore[attr-defined]
            )
            surface.blit(
                rendered_action,
                (
                    x,
                    y - rendered_action.get_height() // 2,
                ),
            )
            x += rendered_action.get_width() + 14


class GameScreen(Screen):
    _title = "Game"

    def __init__(
        self,
        theme: Theme,
        assets: AssetLoader,
        switch_to: SwitchTo,
    ) -> None:
        super().__init__(theme, assets, switch_to)
        self.game: GameProtocol | None = None
        self._starter: Starter | None = None
        self._setup_snapshot: SetupSnapshot | None = None
        self._series: object | None = None
        self._layout = compute_layout((1200, 800))
        self._scaled_cache: dict[
            tuple[pygame.Surface, tuple[int, int]], pygame.Surface
        ] = {}
        self._reset_input_state()

    @staticmethod
    def _validate_player(player: object, label: str) -> None:
        if player is None:
            raise TypeError(f"game payload {label} must not be None")
        for attr in ("name", "pool", "rack", "sunstones", "halfstones"):
            if not hasattr(player, attr):
                raise TypeError(f"game payload {label} must provide {attr}")
        if not isinstance(player.name, str):
            raise TypeError(f"game payload {label} name must be a str")
        for attr in ("pool", "rack"):
            try:
                len(getattr(player, attr))
            except TypeError as error:
                raise TypeError(
                    f"game payload {label} {attr} must be sized"
                ) from error
        for attr in ("sunstones", "halfstones"):
            value = getattr(player, attr)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"game payload {label} {attr} must be an int")

    @staticmethod
    def _validate_clock(clock: object, player_count: int) -> None:
        for attr in (
            "remaining_seconds",
            "active_player_index",
            "active_player",
            "is_running",
            "expired_player",
            "increment_seconds",
        ):
            if not hasattr(clock, attr):
                raise TypeError(f"game payload clock must provide {attr}")
        remaining = clock.remaining_seconds
        if isinstance(remaining, (tuple, list)):
            if len(remaining) != 2:
                raise TypeError(
                    "game payload clock remaining_seconds must have "
                    "two banks"
                )
            for bank in remaining:
                if isinstance(bank, bool) or not isinstance(
                    bank, (int, float)
                ):
                    raise TypeError(
                        "game payload clock remaining_seconds must be "
                        "numbers"
                    )
        elif isinstance(remaining, bool) or not isinstance(
            remaining, (int, float)
        ):
            raise TypeError(
                "game payload clock remaining_seconds must be a number "
                "or two numbers"
            )
        active_index = clock.active_player_index
        if active_index is not None and (
            isinstance(active_index, bool)
            or not isinstance(active_index, int)
            or not 0 <= active_index < player_count
        ):
            raise TypeError(
                "game payload clock active_player_index must be an int "
                "in range or None"
            )
        for attr in ("active_player", "expired_player"):
            value = getattr(clock, attr)
            if value is not None:
                GameScreen._validate_player(value, f"clock {attr}")
        if not isinstance(clock.is_running, bool):
            raise TypeError("game payload clock is_running must be a bool")
        increment = clock.increment_seconds
        if increment is not None and (
            isinstance(increment, bool) or not isinstance(increment, int)
        ):
            raise TypeError(
                "game payload clock increment_seconds must be an int or None"
            )

    @staticmethod
    def _validate_game_payload(payload: object | None) -> None:
        if payload is None:
            return
        for method in (
            "place_tile",
            "end_turn",
            "exchange_tiles",
            "available_payments",
            "play_wind_tile",
            "buy_back_wind",
            "can_buy_back_wind",
            "undo",
            "resign",
        ):
            if not callable(getattr(payload, method, None)):
                raise TypeError(f"game payload must provide a callable {method}")
        board = getattr(payload, "board", None)
        if board is None:
            raise TypeError("game payload must provide a board")
        for method in (
            "tile_at",
            "is_sun_square",
            "is_moon_square",
            "can_place",
            "can_shift",
        ):
            if not callable(getattr(board, method, None)):
                raise TypeError(f"game payload board must provide {method}()")
        for attr in ("game_over", "is_next_move_free", "can_undo"):
            if not isinstance(getattr(payload, attr, None), bool):
                raise TypeError(f"game payload {attr} must be a bool")
        free_moves = getattr(payload, "free_moves_remaining", None)
        if isinstance(free_moves, bool) or not isinstance(free_moves, int):
            raise TypeError("game payload free_moves_remaining must be an int")
        buyback_cost = getattr(payload, "wind_buyback_cost", None)
        if isinstance(buyback_cost, bool) or not isinstance(buyback_cost, int):
            raise TypeError("game payload wind_buyback_cost must be an int")
        players = getattr(payload, "players", None)
        if not isinstance(players, Sequence):
            raise TypeError("game payload players must be a Sequence")
        for player in players:
            GameScreen._validate_player(player, "player")
        if not hasattr(payload, "current_player"):
            raise TypeError("game payload must provide current_player")
        GameScreen._validate_player(payload.current_player, "current_player")
        clock = getattr(payload, "clock", None)
        if clock is not None:
            GameScreen._validate_clock(clock, len(players))
            if not callable(getattr(payload, "update_clock", None)):
                raise TypeError(
                    "game payload must provide a callable update_clock"
                )
        if not hasattr(payload, "outcome"):
            raise TypeError("game payload must provide outcome")
        outcome = payload.outcome
        if outcome is not None:
            if not hasattr(outcome, "winner"):
                raise TypeError("game payload outcome must provide winner")
            winner = outcome.winner
            if winner is not None:
                GameScreen._validate_player(winner, "outcome winner")
            if not hasattr(outcome, "reason"):
                raise TypeError("game payload outcome must provide reason")
            reason_name = getattr(outcome.reason, "name", None)
            if reason_name not in (
                REASON_IMMEDIATE_WIN,
                REASON_FORCED_PASS,
                REASON_TIMEOUT,
                REASON_RESIGN,
            ):
                raise TypeError(
                    "game payload outcome reason must be an end reason"
                )
            if reason_name == REASON_IMMEDIATE_WIN and winner is None:
                raise TypeError(
                    "game payload outcome immediate win must have a winner"
                )

    @staticmethod
    def _validate_series(series: object, game: object | None) -> None:
        if game is None:
            raise TypeError("series requires a game")
        player_names = {player.name for player in game.players}  # type: ignore[attr-defined]
        wins = getattr(series, "wins", None)
        if not isinstance(wins, dict) or set(wins) != player_names:
            raise TypeError("series wins must be keyed by player names")
        for value in wins.values():
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise TypeError("series wins must be non-negative ints")
        for attr in ("wins_needed", "current_game_number"):
            value = getattr(series, attr, None)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise TypeError(f"series {attr} must be a positive int")
        if not callable(getattr(series, "advance", None)):
            raise TypeError("series must provide a callable advance")

    def enter(self, payload: object | None = None) -> None:
        if isinstance(payload, GameStartPayload):
            game = payload.game
            starter = payload.starter
            snapshot = payload.snapshot
            series = payload.series
        else:
            game = payload
            starter = None
            snapshot = None
            series = None
        self._validate_game_payload(game)
        if series is not None:
            self._validate_series(series, game)
        self.game = game  # type: ignore[assignment]
        self._starter = starter
        self._setup_snapshot = snapshot
        self._series = series
        self._reset_input_state()

    def layout_changed(self, layout: Layout) -> None:
        self._layout = layout

    def _reset_input_state(self) -> None:
        self.selected_index: int | None = None
        self.dragging = False
        self._pressed_was_selected = False
        self._hover_pos: tuple[int, int] | None = None
        self._feedback_text = ""
        self._feedback_time = 0.0
        self.exchange_mode = False
        self.exchange_selection: set[int] = set()
        self.pending_action: (
            PendingPlacement | PendingExchange | PendingWindAction | None
        ) = None
        self.wind_index: int | None = None
        self.wind_source: tuple[int, int] | None = None
        self._resign_dialog_open = False
        self._reset_computer_turn()

    def _reset_computer_turn(self) -> None:
        self._computer_timer = 0.0
        self._computer_turn_player: object | None = None
        self._skip_computer_dt = False

    @staticmethod
    def _is_computer_player(player: object) -> bool:
        kind = getattr(player, "kind", None)
        return getattr(kind, "name", None) == COMPUTER_KIND_NAME

    def _is_computer_turn(self, game: GameProtocol) -> bool:
        return self._is_computer_player(game.current_player)

    def _winner(self) -> PlayerProtocol | None:
        game = self.game
        if game is None or not game.game_over:
            return None
        outcome = game.outcome
        return None if outcome is None else outcome.winner

    def _overlay_visible(self) -> bool:
        game = self.game
        return (
            game is not None
            and game.game_over
            and game.outcome is not None
        )

    def _pending_wins(self) -> dict[str, int]:
        series = self._series
        if series is None:
            return {}
        wins = dict(series.wins)
        game = self.game
        if game is not None and game.outcome is not None:
            winner = game.outcome.winner
            if winner is not None and winner.name in wins:
                wins[winner.name] += 1
        return wins

    def _series_pending_finished(self) -> bool:
        series = self._series
        game = self.game
        if series is None or game is None or game.outcome is None:
            return False
        winner = game.outcome.winner
        if winner is None:
            return False
        return self._pending_wins().get(winner.name, 0) >= series.wins_needed

    @staticmethod
    def _remaining_count(player: PlayerProtocol) -> int:
        return len(player.pool) + len(player.rack)

    def _tied_players(self) -> list[PlayerProtocol]:
        game = self.game
        if game is None:
            return []
        players = [
            player
            for player in game.players
            if not getattr(player, "resigned", False)
        ]
        if not players:
            return []
        lowest = min(self._remaining_count(player) for player in players)
        return [
            player
            for player in players
            if self._remaining_count(player) == lowest
        ]

    @staticmethod
    def _format_names(names: Sequence[str]) -> str:
        if not names:
            return ""
        if len(names) == 1:
            return names[0]
        if len(names) == 2:
            return f"{names[0]} and {names[1]}"
        return ", ".join(names[:-1]) + f", and {names[-1]}"

    def _overlay_heading(self) -> str:
        game = self.game
        if game is None or game.outcome is None:
            return ""
        winner = game.outcome.winner
        if winner is not None:
            series = self._series
            if series is not None:
                if self._series_pending_finished():
                    return f"{winner.name} wins the series"
                return (
                    f"{winner.name} wins game {series.current_game_number}"
                )
            return f"{winner.name} wins"
        tied = [player.name for player in self._tied_players()]
        return f"{self._format_names(tied)} tie"

    def _overlay_reason(self) -> str:
        game = self.game
        if game is None or game.outcome is None:
            return ""
        outcome = game.outcome
        if getattr(outcome.reason, "name", None) == REASON_IMMEDIATE_WIN:
            return f"{outcome.winner.name} ran out of tiles."
        if getattr(outcome.reason, "name", None) == REASON_RESIGN:
            resigned = [
                player.name
                for player in game.players
                if getattr(player, "resigned", False)
            ]
            if not resigned:
                return "A player resigned."
            return f"{self._format_names(resigned)} resigned."
        if getattr(outcome.reason, "name", None) == REASON_TIMEOUT:
            clock = getattr(game, "clock", None)
            loser = None
            if clock is not None:
                loser = clock.expired_player
            if loser is None:
                loser = next(
                    (
                        player
                        for player in game.players
                        if player is not outcome.winner
                    ),
                    None,
                )
            if loser is None:
                return "Time ran out."
            return f"{loser.name}'s time ran out."
        if outcome.winner is not None:
            return (
                f"No moves remain. {outcome.winner.name} has the fewest "
                "tiles left."
            )
        tied = [player.name for player in self._tied_players()]
        reason = (
            f"No moves remain. {self._format_names(tied)} have the fewest "
            "tiles left."
        )
        if self._series is not None:
            reason += " The game will be replayed. No score change."
        return reason

    def _overlay_count_lines(self) -> list[str]:
        game = self.game
        if game is None:
            return []
        series = self._series
        if series is not None:
            wins = self._pending_wins()
            return [
                (
                    f"{player.name}: {wins[player.name]} "
                    f"of {series.wins_needed} wins"
                )
                for player in game.players
            ]
        lines = []
        for player in game.players:
            count = self._remaining_count(player)
            unit = "tile" if count == 1 else "tiles"
            lines.append(f"{player.name} — {count} {unit} left")
        return lines

    def _overlay_card_rect(self, layout: Layout) -> pygame.Rect:
        card = pygame.Rect(
            0, 0, OVERLAY_CARD_WIDTH, OVERLAY_CARD_HEIGHT
        )
        card.center = layout.content_rect.center
        return card

    def _can_start_new_game(self) -> bool:
        return (
            self._starter is not None
            and self._setup_snapshot is not None
        )

    def _overlay_buttons(self, layout: Layout) -> list[OverlayButton]:
        card = self._overlay_card_rect(layout)
        top = card.bottom - OVERLAY_PADDING - OVERLAY_BUTTON_HEIGHT
        new_rect = pygame.Rect(
            card.x + OVERLAY_PADDING,
            top,
            OVERLAY_BUTTON_WIDTH,
            OVERLAY_BUTTON_HEIGHT,
        )
        return_rect = pygame.Rect(
            new_rect.right + OVERLAY_BUTTON_GAP,
            top,
            OVERLAY_BUTTON_WIDTH,
            OVERLAY_BUTTON_HEIGHT,
        )
        if self._series is not None and not self._series_pending_finished():
            first_button = OverlayButton(
                new_rect,
                "Next Game",
                True,
                OverlayAction.NEXT_GAME,
            )
        else:
            first_button = OverlayButton(
                new_rect,
                "New Game",
                self._can_start_new_game(),
                OverlayAction.NEW_GAME,
            )
        return [
            first_button,
            OverlayButton(
                return_rect,
                "Return to Setup",
                True,
                OverlayAction.RETURN_TO_SETUP,
            ),
        ]

    def _handle_overlay_press(self, pos: tuple[int, int]) -> None:
        for button in self._overlay_buttons(self._layout):
            if button.rect.collidepoint(pos):
                if button.enabled:
                    self._run_overlay_action(button.action)
                return

    def _run_overlay_action(self, action: OverlayAction) -> None:
        if action is OverlayAction.NEW_GAME:
            self._start_new_game()
        elif action is OverlayAction.NEXT_GAME:
            self._start_next_game()
        elif action is OverlayAction.RETURN_TO_SETUP:
            self.switch_to(ScreenId.SETUP)
        else:
            raise AssertionError(f"unknown overlay action: {action}")

    def _start_next_game(self) -> None:
        series = self._series
        if series is None:
            return
        try:
            series.advance()
            new_game = getattr(series, "current_game", None)
            if new_game is None:
                raise TypeError("series current_game must not be None")
            self._validate_game_payload(new_game)
            self._validate_series(series, new_game)
        except Exception:  # noqa: BLE001 - advance/validation failure must not crash
            return
        self.game = new_game  # type: ignore[assignment]
        self._reset_input_state()

    def _start_new_game(self) -> None:
        starter = self._starter
        snapshot = self._setup_snapshot
        if starter is None or snapshot is None:
            return
        try:
            config = replace(snapshot.config, seed=None)
            result = starter(config)
            new_game, new_series = _unpack_starter_result(config, result)
            self._validate_game_payload(new_game)
            if new_series is not None:
                self._validate_series(new_series, new_game)
        except Exception:  # noqa: BLE001 - starter/validation failure must not crash
            return
        self.game = new_game  # type: ignore[assignment]
        self._starter = starter
        self._setup_snapshot = snapshot
        self._series = new_series
        self._reset_input_state()

    def update(self, dt: float) -> None:
        if self._feedback_time > 0:
            self._feedback_time -= dt
            if self._feedback_time <= 0:
                self._clear_feedback()
        game = self.game
        if game is None or game.game_over or self._overlay_visible():
            self._reset_computer_turn()
            return
        clock = getattr(game, "clock", None)
        if clock is not None:
            is_chess = isinstance(clock.remaining_seconds, (tuple, list))
            timed_out_name = game.current_player.name
            if game.update_clock():
                self._cancel()
                self._reset_computer_turn()
                if is_chess or game.game_over:
                    return
                self._set_feedback(
                    f"{timed_out_name}'s turn timed out. Rack refilled."
                )
                return
        if not self._is_computer_turn(game):
            self._reset_computer_turn()
            return
        current = game.current_player
        if current is not self._computer_turn_player:
            self._computer_turn_player = current
            self._computer_timer = 0.0
        if self._skip_computer_dt:
            self._skip_computer_dt = False
        else:
            self._computer_timer += dt
        if self._computer_timer < COMPUTER_ACTION_DELAY:
            return
        if game.game_over or not self._is_computer_turn(game):
            self._reset_computer_turn()
            return
        controller = getattr(game, "ai", None)
        next_action = getattr(controller, "next_action", None)
        if not callable(next_action):
            self._reset_computer_turn()
            return
        action = next_action()
        if action is None:
            self._reset_computer_turn()
            return
        self._cancel()
        action.apply(game)
        if (
            game.game_over
            or not self._is_computer_turn(game)
            or game.current_player is not current
        ):
            self._reset_computer_turn()
        else:
            self._computer_timer -= COMPUTER_ACTION_DELAY

    def _set_feedback(self, text: str) -> None:
        self._feedback_text = text
        self._feedback_time = 2.0

    def _clear_feedback(self) -> None:
        self._feedback_text = ""
        self._feedback_time = 0.0

    def _enter_wind_mode(self, slot: int) -> None:
        self.wind_index = slot
        self.wind_source = None
        self.selected_index = slot
        self.dragging = False
        self._pressed_was_selected = False
        self._clear_feedback()

    def _select_colour_tile(self, slot: int) -> None:
        self.wind_index = None
        self.wind_source = None
        self._clear_feedback()
        self._pressed_was_selected = self.selected_index == slot
        self.selected_index = slot
        self.dragging = True

    def _clear_selection(self) -> None:
        self.selected_index = None
        self.dragging = False
        self._pressed_was_selected = False
        self._clear_feedback()

    def _scaled(
        self, image: pygame.Surface, size: Sequence[int]
    ) -> pygame.Surface:
        key = (image, (int(size[0]), int(size[1])))
        scaled = self._scaled_cache.get(key)
        if scaled is None:
            scaled = pygame.transform.smoothscale(image, key[1])
            self._scaled_cache[key] = scaled
        return scaled

    def _selected_tile(self) -> Tile | None:
        game = self.game
        if game is None or self.selected_index is None:
            return None
        rack = game.current_player.rack
        if not 0 <= self.selected_index < len(rack):
            return None
        return rack[self.selected_index]

    def _status_text(self) -> str:
        if self._feedback_text:
            return self._feedback_text
        game = self.game
        if game is None:
            return ""
        if game.game_over:
            winner = self._winner()
            if winner is not None:
                return f"{winner.name} wins"
            return "Game over"
        return f"{game.current_player.name}'s turn"

    @staticmethod
    def _board_edges(board_rect: pygame.Rect) -> tuple[list[int], list[int]]:
        side = board_rect.width
        col_edges = [
            board_rect.x + (col * side) // BOARD_DIMENSION
            for col in range(BOARD_DIMENSION + 1)
        ]
        row_edges = [
            board_rect.y + (row * side) // BOARD_DIMENSION
            for row in range(BOARD_DIMENSION + 1)
        ]
        return col_edges, row_edges

    def _board_cell_at(self, pos: tuple[int, int]) -> tuple[int, int] | None:
        board_rect = self._layout.board_rect
        if not board_rect.collidepoint(pos):
            return None
        col_edges, row_edges = self._board_edges(board_rect)
        x, y = pos
        col = next(
            index
            for index in range(BOARD_DIMENSION)
            if col_edges[index] <= x < col_edges[index + 1]
        )
        row = next(
            index
            for index in range(BOARD_DIMENSION)
            if row_edges[index] <= y < row_edges[index + 1]
        )
        return row, col

    def _slot_rects(self, layout: Layout) -> list[pygame.Rect]:
        rack_rect = layout.rack_rect
        side = rack_rect.height
        gap = self.theme.gap
        total = RACK_SLOT_COUNT * side + (RACK_SLOT_COUNT - 1) * gap
        start_x = rack_rect.x + (rack_rect.width - total) // 2
        return [
            pygame.Rect(
                start_x + index * (side + gap),
                rack_rect.y,
                side,
                side,
            )
            for index in range(RACK_SLOT_COUNT)
        ]

    def _slot_at(self, pos: tuple[int, int]) -> int | None:
        game = self.game
        if game is None:
            return None
        rack = game.current_player.rack
        for index, rect in enumerate(self._slot_rects(self._layout)):
            if index < len(rack) and rect.collidepoint(pos):
                return index
        return None

    def _orthogonal_neighbors(
        self, pos: tuple[int, int]
    ) -> list[tuple[int, int]]:
        row, col = pos
        neighbors = []
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = row + dr, col + dc
            if 0 <= nr < BOARD_DIMENSION and 0 <= nc < BOARD_DIMENSION:
                neighbors.append((nr, nc))
        return neighbors

    def _wind_candidate_sources(self) -> set[tuple[int, int]]:
        game = self.game
        sources: set[tuple[int, int]] = set()
        if game is None:
            return sources
        for row in range(BOARD_DIMENSION):
            for col in range(BOARD_DIMENSION):
                pos = (row, col)
                tile = game.board.tile_at(pos)
                if tile is None or tile.is_wind:
                    continue
                if any(
                    game.board.can_shift(pos, dest)
                    for dest in self._orthogonal_neighbors(pos)
                ):
                    sources.add(pos)
        return sources

    def _wind_legal_destinations(
        self, source: tuple[int, int]
    ) -> set[tuple[int, int]]:
        game = self.game
        if game is None:
            return set()
        return {
            dest
            for dest in self._orthogonal_neighbors(source)
            if game.board.can_shift(source, dest)
        }

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.WINDOWFOCUSLOST:
            self._cancel()
            return
        game = self.game
        if game is None or game.game_over:
            if (
                self._overlay_visible()
                and event.type == pygame.MOUSEBUTTONDOWN
                and event.button == 1
            ):
                self._handle_overlay_press(event.pos)
            return
        if self._resign_dialog_open:
            self._handle_resign_dialog_event(event)
            return
        if self._is_computer_turn(game):
            if self._is_undo_key(event):
                self._undo()
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self._handle_computer_turn_press(event.pos)
            return
        if event.type in (
            pygame.MOUSEMOTION,
            pygame.MOUSEBUTTONDOWN,
            pygame.MOUSEBUTTONUP,
        ):
            self._hover_pos = event.pos
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self._cancel()
            elif self._is_undo_key(event):
                self._undo()
            return
        if event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 3:
                self._cancel()
                return
            if event.button != 1:
                return
            if self._handle_panel_press(event.pos):
                return
            if self.pending_action is not None:
                return
            if self.exchange_mode:
                self._handle_exchange_press(event.pos)
                return
            if self.dragging:
                return
            slot = self._slot_at(event.pos)
            if slot is not None:
                rack = game.current_player.rack
                if self.wind_index is not None:
                    if rack[slot].is_wind:
                        if slot == self.wind_index:
                            self._cancel()
                        else:
                            self._enter_wind_mode(slot)
                    else:
                        self._select_colour_tile(slot)
                    return
                if rack[slot].is_wind:
                    if not self._wind_candidate_sources() or (
                        not game.is_next_move_free
                        and not game.available_payments()
                    ):
                        self._set_feedback("No legal wind shift.")
                        return
                    self._enter_wind_mode(slot)
                    return
                self._select_colour_tile(slot)
                return
            cell = self._board_cell_at(event.pos)
            if self.wind_index is not None:
                if cell is not None:
                    self._handle_wind_board_press(cell)
                return
            if cell is not None and self.selected_index is not None:
                self._attempt_placement(cell)
        elif event.type == pygame.MOUSEBUTTONUP:
            if event.button != 1 or not self.dragging:
                return
            if self.wind_index is not None:
                return
            if self.pending_action is not None or self.exchange_mode:
                return
            self.dragging = False
            cell = self._board_cell_at(event.pos)
            if cell is not None:
                if self.selected_index is not None:
                    self._attempt_placement(cell)
                self._pressed_was_selected = False
                return
            slot = self._slot_at(event.pos)
            if (
                slot is not None
                and slot == self.selected_index
                and self._pressed_was_selected
            ):
                self._clear_selection()
            else:
                self._pressed_was_selected = False

    @staticmethod
    def _is_undo_key(event: pygame.event.Event) -> bool:
        return (
            event.type == pygame.KEYDOWN
            and event.key == pygame.K_z
            and bool(getattr(event, "mod", 0) & pygame.KMOD_CTRL)
            and not getattr(event, "repeat", False)
        )

    def _active_player_count(self) -> int:
        game = self.game
        if game is None:
            return 0
        return sum(
            1
            for player in game.players
            if not getattr(player, "resigned", False)
        )

    def _resign_dialog_heading(self) -> str:
        return "Resign game?"

    def _resign_dialog_name(self) -> str:
        game = self.game
        if game is None:
            return ""
        return game.current_player.name

    def _resign_dialog_consequence(self) -> str:
        if self.game is None:
            return ""
        if self._active_player_count() <= 2:
            return "will lose the game."
        return (
            "will be out and play continues only if legal moves remain; "
            "otherwise the game ends at once."
        )

    def _resign_dialog_text(self) -> str:
        name = self._resign_dialog_name()
        consequence = self._resign_dialog_consequence()
        return f"{name} {consequence}" if name else consequence

    def _resign_dialog_lines(
        self, font: pygame.font.Font, max_width: int
    ) -> list[str]:
        lines = []
        name = self._resign_dialog_name()
        if name:
            lines.append(self._fit_text(font, name, max_width))
        line = ""
        for word in self._resign_dialog_consequence().split():
            candidate = word if not line else f"{line} {word}"
            if not line or font.size(candidate)[0] <= max_width:
                line = candidate
            else:
                lines.append(line)
                line = word
        if line:
            lines.append(line)
        return lines

    def _draw_resign_dialog_text(
        self,
        surface: pygame.Surface,
        font: pygame.font.Font,
        color: tuple[int, int, int],
        rect: pygame.Rect,
    ) -> None:
        line_height = font.get_linesize()
        for index, line in enumerate(
            self._resign_dialog_lines(font, rect.width - 4)
        ):
            self._blit_text(
                surface,
                font,
                line,
                color,
                pygame.Rect(
                    rect.x,
                    rect.y + index * line_height,
                    rect.width,
                    line_height,
                ),
            )

    def _resign_dialog_card_rect(self, layout: Layout) -> pygame.Rect:
        return self._overlay_card_rect(layout)

    def _resign_dialog_buttons(
        self, layout: Layout
    ) -> list[ResignDialogButton]:
        card = self._resign_dialog_card_rect(layout)
        top = card.bottom - OVERLAY_PADDING - OVERLAY_BUTTON_HEIGHT
        resign_rect = pygame.Rect(
            card.x + OVERLAY_PADDING,
            top,
            OVERLAY_BUTTON_WIDTH,
            OVERLAY_BUTTON_HEIGHT,
        )
        cancel_rect = pygame.Rect(
            resign_rect.right + OVERLAY_BUTTON_GAP,
            top,
            OVERLAY_BUTTON_WIDTH,
            OVERLAY_BUTTON_HEIGHT,
        )
        return [
            ResignDialogButton(resign_rect, "Resign", True),
            ResignDialogButton(cancel_rect, "Cancel", False),
        ]

    def _open_resign_dialog(self) -> None:
        game = self.game
        if game is None or game.game_over:
            return
        if (
            self.pending_action is not None
            or self.exchange_mode
            or self.wind_index is not None
            or self._is_computer_turn(game)
        ):
            return
        self._resign_dialog_open = True

    def _close_resign_dialog(self) -> None:
        self._resign_dialog_open = False

    def _confirm_resign(self) -> None:
        game = self.game
        if game is None:
            return
        try:
            game.resign()
        except ValueError as error:
            self._set_feedback(str(error) or "Cannot resign.")
            return
        self._cancel()
        self._reset_computer_turn()

    def _handle_resign_dialog_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self._close_resign_dialog()
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for button in self._resign_dialog_buttons(self._layout):
                if button.rect.collidepoint(event.pos):
                    if button.confirm:
                        self._confirm_resign()
                    else:
                        self._close_resign_dialog()
                    return

    def _handle_computer_turn_press(self, pos: tuple[int, int]) -> None:
        for control in self._panel_controls(self._layout):
            if control.rect.collidepoint(pos):
                if control.action is PanelAction.UNDO and control.enabled:
                    self._run_panel_action(control.action)
                return

    def _undo(self) -> None:
        game = self.game
        if game is None or game.game_over:
            return
        if (
            self.pending_action is not None
            or self.exchange_mode
            or self.wind_index is not None
        ):
            return
        if not game.undo():
            return
        self._cancel()
        self._reset_computer_turn()
        self._skip_computer_dt = True

    def _cancel(self) -> None:
        self._resign_dialog_open = False
        self.pending_action = None
        self.wind_index = None
        self.wind_source = None
        self.exchange_mode = False
        self.exchange_selection.clear()
        self._clear_selection()

    def _handle_wind_board_press(self, cell: tuple[int, int]) -> None:
        game = self.game
        if game is None:
            return
        if self.wind_source is None:
            if cell in self._wind_candidate_sources():
                self.wind_source = cell
                self._clear_feedback()
            return
        if cell == self.wind_source:
            self.wind_source = None
            self._clear_feedback()
            return
        if cell in self._wind_candidate_sources():
            self.wind_source = cell
            self._clear_feedback()
            return
        if cell in self._wind_legal_destinations(self.wind_source):
            self._complete_wind_pick(cell)
            return
        self._set_feedback("Illegal shift.")

    def _complete_wind_pick(self, dest: tuple[int, int]) -> None:
        game = self.game
        if game is None or self.wind_index is None or self.wind_source is None:
            return
        index = self.wind_index
        source = self.wind_source
        if not game.is_next_move_free:
            self.pending_action = PendingWindAction(index, source, dest)
            self._clear_feedback()
            return
        try:
            game.play_wind_tile(index, source, dest)
        except ValueError as error:
            self._set_feedback(str(error) or "Illegal shift.")
            return
        self._cancel()

    def _panel_row_rects(self, layout: Layout) -> list[pygame.Rect]:
        panel = layout.panel_rect
        inner_x = panel.x + self.theme.gap
        inner_width = panel.width - 2 * self.theme.gap
        stack_top = panel.bottom - BUTTON_STACK_HEIGHT
        return [
            pygame.Rect(
                inner_x,
                stack_top
                + row * (BUTTON_HEIGHT + self.theme.gap),
                inner_width,
                BUTTON_HEIGHT,
            )
            for row in range(BUTTON_ROWS)
        ]

    def _panel_button_rects(self, layout: Layout) -> list[pygame.Rect]:
        rows = self._panel_row_rects(layout)
        left_width = (rows[0].width - self.theme.gap) // 2
        right_width = rows[0].width - left_width - self.theme.gap
        left_x = rows[0].x
        split_x = left_x + left_width + self.theme.gap
        return [
            pygame.Rect(left_x, rows[0].y, left_width, BUTTON_HEIGHT),
            pygame.Rect(split_x, rows[0].y, right_width, BUTTON_HEIGHT),
            rows[1],
            pygame.Rect(left_x, rows[2].y, left_width, BUTTON_HEIGHT),
            pygame.Rect(split_x, rows[2].y, right_width, BUTTON_HEIGHT),
        ]

    def _panel_controls(self, layout: Layout) -> list[PanelControl]:
        rects = self._panel_button_rects(layout)
        rows = self._panel_row_rects(layout)
        game = self.game
        buy_label = (
            "Buy Wind"
            if game is None
            else f"Buy Wind ({game.wind_buyback_cost})"
        )
        if game is None or game.game_over:
            return [
                PanelControl(
                    rects[0], "End Turn", False, PanelAction.END_TURN
                ),
                PanelControl(rects[1], "Undo", False, PanelAction.UNDO),
                PanelControl(
                    rects[2], "Exchange", False, PanelAction.EXCHANGE
                ),
                PanelControl(
                    rects[3], buy_label, False, PanelAction.BUY_WIND
                ),
                PanelControl(rects[4], "Resign", False, PanelAction.RESIGN),
            ]
        player = game.current_player
        if self.pending_action is not None:
            return [
                PanelControl(
                    rows[0],
                    f"1 Sunstone (have {player.sunstones})",
                    player.sunstones >= 1,
                    PanelAction.PAY_SUNSTONE,
                ),
                PanelControl(
                    rows[1],
                    f"2 Halfstones (have {player.halfstones})",
                    player.halfstones >= 2,
                    PanelAction.PAY_HALFSTONES,
                ),
                PanelControl(rects[3], "Cancel", True, PanelAction.CANCEL),
            ]
        if self.wind_index is not None:
            return [
                PanelControl(rows[0], "Cancel", True, PanelAction.CANCEL)
            ]
        if self.exchange_mode:
            return [
                PanelControl(
                    rows[0],
                    "Confirm",
                    bool(self.exchange_selection),
                    PanelAction.CONFIRM,
                ),
                PanelControl(rows[1], "Cancel", True, PanelAction.CANCEL),
            ]
        exchange_enabled = (
            bool(player.rack)
            and bool(player.pool)
            and (
                game.is_next_move_free
                or bool(game.available_payments())
            )
        )
        return [
            PanelControl(rects[0], "End Turn", True, PanelAction.END_TURN),
            PanelControl(
                rects[1], "Undo", game.can_undo, PanelAction.UNDO
            ),
            PanelControl(
                rects[2], "Exchange", exchange_enabled, PanelAction.EXCHANGE
            ),
            PanelControl(
                rects[3],
                buy_label,
                game.can_buy_back_wind(),
                PanelAction.BUY_WIND,
            ),
            PanelControl(
                rects[4],
                "Resign",
                not self._is_computer_turn(game),
                PanelAction.RESIGN,
            ),
        ]

    def _handle_panel_press(self, pos: tuple[int, int]) -> bool:
        for control in self._panel_controls(self._layout):
            if control.rect.collidepoint(pos):
                if control.enabled:
                    self._run_panel_action(control.action)
                return True
        return False

    def _run_panel_action(self, action: PanelAction) -> None:
        if action is PanelAction.END_TURN:
            self._end_turn()
        elif action is PanelAction.UNDO:
            self._undo()
        elif action is PanelAction.EXCHANGE:
            self._clear_selection()
            self.exchange_mode = True
            self.exchange_selection.clear()
        elif action is PanelAction.BUY_WIND:
            self._buy_back_wind()
        elif action is PanelAction.RESIGN:
            self._open_resign_dialog()
        elif action is PanelAction.CONFIRM:
            self._confirm_exchange()
        elif action is PanelAction.CANCEL:
            self._cancel()
        elif action is PanelAction.PAY_SUNSTONE:
            self._pay_pending("SUNSTONE")
        elif action is PanelAction.PAY_HALFSTONES:
            self._pay_pending("HALFSTONES")
        else:
            raise AssertionError(f"unknown panel action: {action}")

    def _end_turn(self) -> None:
        game = self.game
        if game is None:
            return
        try:
            game.end_turn()
        except ValueError as error:
            self._set_feedback(str(error) or "Cannot end turn.")
            return
        self._clear_selection()

    def _buy_back_wind(self) -> None:
        game = self.game
        if game is None:
            return
        try:
            game.buy_back_wind()
        except ValueError as error:
            self._set_feedback(str(error) or "Cannot buy back wind.")
            return
        self._clear_feedback()

    def _handle_exchange_press(self, pos: tuple[int, int]) -> None:
        slot = self._slot_at(pos)
        if slot is None:
            return
        if slot in self.exchange_selection:
            self.exchange_selection.remove(slot)
            self._clear_feedback()
            return
        game = self.game
        if game is None:
            return
        if len(self.exchange_selection) >= len(game.current_player.pool):
            self._set_feedback("Not enough tiles in pool.")
            return
        self.exchange_selection.add(slot)
        self._clear_feedback()

    def _confirm_exchange(self) -> None:
        game = self.game
        if game is None or not self.exchange_selection:
            return
        indices = tuple(sorted(self.exchange_selection))
        if not game.is_next_move_free:
            self.pending_action = PendingExchange(indices)
            self.exchange_mode = False
            self._clear_feedback()
            return
        try:
            game.exchange_tiles(indices)
        except ValueError as error:
            self._set_feedback(str(error) or "Illegal exchange.")
            return
        self._cancel()

    def _pay_pending(self, payment_name: str) -> None:
        game = self.game
        pending = self.pending_action
        if game is None or pending is None:
            return
        payment = next(
            (
                candidate
                for candidate in game.available_payments()
                if candidate.name == payment_name
            ),
            None,
        )
        if payment is None:
            self._set_feedback("Payment unavailable.")
            return
        try:
            if isinstance(pending, PendingPlacement):
                game.place_tile(pending.index, pending.cell, payment)
            elif isinstance(pending, PendingExchange):
                game.exchange_tiles(pending.indices, payment)
            elif isinstance(pending, PendingWindAction):
                game.play_wind_tile(
                    pending.index,
                    pending.source,
                    pending.dest,
                    payment,
                )
            else:
                raise TypeError(f"unknown pending action: {pending!r}")
        except ValueError as error:
            fallback = (
                "Illegal shift."
                if isinstance(pending, PendingWindAction)
                else "Illegal move."
            )
            self._set_feedback(str(error) or fallback)
            return
        self._cancel()

    def _attempt_placement(self, pos: tuple[int, int]) -> None:
        game = self.game
        tile = self._selected_tile()
        if game is None or self.selected_index is None or tile is None:
            return
        index = self.selected_index
        if not game.board.can_place(tile, pos):
            self._set_feedback("Illegal placement.")
            return
        if not game.is_next_move_free:
            self.pending_action = PendingPlacement(index, pos)
            self.dragging = False
            self._clear_feedback()
            return
        try:
            game.place_tile(index, pos)
        except ValueError as error:
            self._set_feedback(str(error) or "Illegal placement.")
            return
        self._clear_selection()

    def _themed_mode_summary(self) -> str:
        snapshot = self._setup_snapshot
        if snapshot is None:
            return "Local game"
        config = getattr(snapshot, "config", None)
        if config is None:
            return "Local game"
        try:
            return (
                f"{BOARD_LABELS[config.board]}  ·  "
                f"{TIMER_LABELS[config.timed]}  ·  "
                f"{MATCH_LABELS[config.match]}"
            )
        except (AttributeError, KeyError):
            return "Local game"

    def _draw_themed(self, surface: pygame.Surface, layout: Layout) -> None:
        self.theme.paint_background(surface, layout.window_size)
        self._draw_theme_header(
            surface,
            layout,
            "Game",
            self._themed_mode_summary(),
            self._status_text() or "Latice",
        )
        self._draw_board(surface, layout)
        self._draw_rack(surface, layout)
        self._draw_panel(surface, layout)
        self._draw_overlay(surface, layout)
        self._draw_resign_dialog(surface, layout)

    def _draw_board_themed(
        self, surface: pygame.Surface, layout: Layout
    ) -> None:
        theme = self.theme
        board_rect = layout.board_rect
        col_edges, row_edges = self._board_edges(board_rect)
        game = self.game
        wind_mode = game is not None and self.wind_index is not None
        selected_tile = None if wind_mode else self._selected_tile()
        legal_cells: set[tuple[int, int]] = set()
        preview_tile: Tile | None = None
        preview_cells: set[tuple[int, int]] = set()
        if game is not None:
            if wind_mode:
                if self.wind_source is None:
                    legal_cells = self._wind_candidate_sources()
                else:
                    destinations = self._wind_legal_destinations(
                        self.wind_source
                    )
                    legal_cells = {self.wind_source} | destinations
                    preview_tile = game.board.tile_at(self.wind_source)
                    preview_cells = destinations
            elif selected_tile is not None:
                for row in range(BOARD_DIMENSION):
                    for col in range(BOARD_DIMENSION):
                        pos = (row, col)
                        if (
                            game.board.tile_at(pos) is None
                            and game.board.can_place(selected_tile, pos)
                        ):
                            legal_cells.add(pos)
        hover_cell = (
            self._board_cell_at(self._hover_pos)
            if self._hover_pos is not None
            else None
        )
        shell = board_rect.inflate(20, 20)
        ocean.draw_panel(
            surface,
            shell,
            radius=theme.board_radius,  # type: ignore[attr-defined]
            fill=theme.board_fill,  # type: ignore[attr-defined]
            border=theme.board_border,  # type: ignore[attr-defined]
            shadow_alpha=135,
            shadow_grow=10,
            shadow_offset=14,
        )
        icon_size = max(18, min(col_edges[1] - col_edges[0], row_edges[1] - row_edges[0]) - 22)
        for row in range(BOARD_DIMENSION):
            for col in range(BOARD_DIMENSION):
                pos = (row, col)
                cell = pygame.Rect(
                    col_edges[col],
                    row_edges[row],
                    col_edges[col + 1] - col_edges[col],
                    row_edges[row + 1] - row_edges[row],
                )
                if pos in legal_cells:
                    fill = theme.cell_legal  # type: ignore[attr-defined]
                elif (row + col) % 2:
                    fill = theme.cell_alt  # type: ignore[attr-defined]
                else:
                    fill = theme.cell_fill  # type: ignore[attr-defined]
                pygame.draw.rect(surface, fill, cell)

                if game is None:
                    tile = None
                    sun = pos in LOCAL_SUN_SQUARES
                    moon = pos == LOCAL_MOON_SQUARE
                else:
                    tile = game.board.tile_at(pos)
                    sun = game.board.is_sun_square(pos)
                    moon = game.board.is_moon_square(pos)
                if tile is not None:
                    scaled = self._scaled(self.assets.tile(tile), cell.size)
                    surface.blit(scaled, cell.topleft)
                elif sun:
                    marker = ocean.sun_marker(
                        icon_size,
                        theme.sun_color,  # type: ignore[attr-defined]
                    )
                    surface.blit(marker, marker.get_rect(center=cell.center))
                elif moon:
                    marker = ocean.moon_marker(
                        icon_size,
                        theme.moon_color,  # type: ignore[attr-defined]
                    )
                    surface.blit(marker, marker.get_rect(center=cell.center))

                if hover_cell == pos and pos in preview_cells:
                    if preview_tile is not None:
                        preview = self._scaled(
                            self.assets.tile(preview_tile), cell.size
                        ).copy()
                        preview.set_alpha(205)
                        surface.blit(preview, cell.topleft)
                elif (
                    selected_tile is not None
                    and hover_cell == pos
                    and pos in legal_cells
                ):
                    preview = self._scaled(
                        self.assets.tile(selected_tile), cell.size
                    )
                    surface.blit(preview, cell.topleft)

        for edge in col_edges[1:-1]:
            pygame.draw.line(
                surface,
                theme.grid_line,  # type: ignore[attr-defined]
                (edge, board_rect.top),
                (edge, board_rect.bottom - 1),
                1,
            )
        for edge in row_edges[1:-1]:
            pygame.draw.line(
                surface,
                theme.grid_line,  # type: ignore[attr-defined]
                (board_rect.left, edge),
                (board_rect.right - 1, edge),
                1,
            )
        pygame.draw.rect(surface, theme.grid_line, board_rect, width=1)  # type: ignore[attr-defined]
        for row, col in legal_cells:
            cell = pygame.Rect(
                col_edges[col],
                row_edges[row],
                col_edges[col + 1] - col_edges[col],
                row_edges[row + 1] - row_edges[row],
            )
            pygame.draw.rect(
                surface,
                theme.accent,
                cell.inflate(-3, -3),
                width=3,
                border_radius=5,
            )

    def _draw_rack_themed(
        self, surface: pygame.Surface, layout: Layout
    ) -> None:
        theme = self.theme
        rack = (
            list(self.game.current_player.rack)
            if self.game is not None
            else []
        )
        rack_rect = layout.rack_rect
        shelf = rack_rect.inflate(18, 10)
        ocean.draw_panel(
            surface,
            shelf,
            radius=theme.rack_radius,  # type: ignore[attr-defined]
            fill=theme.rack_fill,  # type: ignore[attr-defined]
            border=theme.rack_border,  # type: ignore[attr-defined]
            shadow_alpha=55,
            shadow_grow=6,
            shadow_offset=6,
        )
        slots = self._slot_rects(layout)
        label_font = theme.black_font(10)  # type: ignore[attr-defined]
        label = label_font.render("RACK", True, theme.muted)  # type: ignore[attr-defined]
        if slots and shelf.x + 80 < slots[0].x:
            surface.blit(
                label,
                (
                    shelf.x + 15,
                    shelf.centery - label.get_height() // 2,
                ),
            )
        for index, slot in enumerate(slots):
            selected = (
                index == self.selected_index
                or index in self.exchange_selection
            )
            inner = slot.inflate(-2, -2)
            ocean.draw_round_rect(
                surface,
                inner,
                radius=11,
                fill=theme.slot_selected_fill  # type: ignore[attr-defined]
                if selected
                else theme.slot_fill,  # type: ignore[attr-defined]
                border=theme.accent
                if selected
                else theme.slot_border,  # type: ignore[attr-defined]
                border_width=2 if selected else 1,
            )
            if index < len(rack):
                scaled = self._scaled(self.assets.tile(rack[index]), slot.size)
                surface.blit(scaled, slot.topleft)
            else:
                cx, cy = slot.center
                arm = max(5, slot.width // 8)
                plus_color = (42, 86, 102)
                pygame.draw.line(
                    surface, plus_color, (cx - arm, cy), (cx + arm, cy), 1
                )
                pygame.draw.line(
                    surface, plus_color, (cx, cy - arm), (cx, cy + arm), 1
                )
            if selected:
                ocean.draw_round_rect(
                    surface,
                    slot.inflate(4, 4),
                    radius=11,
                    fill=(0, 0, 0, 0),
                    border=theme.accent,
                    border_width=4,
                )

    def _draw_board(self, surface: pygame.Surface, layout: Layout) -> None:
        if self.theme.decorated:
            self._draw_board_themed(surface, layout)
            return
        board_rect = layout.board_rect
        col_edges, row_edges = self._board_edges(board_rect)
        game = self.game
        wind_mode = game is not None and self.wind_index is not None
        selected_tile = None if wind_mode else self._selected_tile()
        legal_cells: set[tuple[int, int]] = set()
        preview_tile: Tile | None = None
        preview_cells: set[tuple[int, int]] = set()
        if game is not None:
            if wind_mode:
                if self.wind_source is None:
                    legal_cells = self._wind_candidate_sources()
                else:
                    destinations = self._wind_legal_destinations(
                        self.wind_source
                    )
                    legal_cells = {self.wind_source} | destinations
                    preview_tile = game.board.tile_at(self.wind_source)
                    preview_cells = destinations
            elif selected_tile is not None:
                for row in range(BOARD_DIMENSION):
                    for col in range(BOARD_DIMENSION):
                        pos = (row, col)
                        if (
                            game.board.tile_at(pos) is None
                            and game.board.can_place(selected_tile, pos)
                        ):
                            legal_cells.add(pos)
        hover_cell = (
            self._board_cell_at(self._hover_pos)
            if self._hover_pos is not None
            else None
        )
        for row in range(BOARD_DIMENSION):
            for col in range(BOARD_DIMENSION):
                pos = (row, col)
                if game is None:
                    tile = None
                    sun = pos in LOCAL_SUN_SQUARES
                    moon = pos == LOCAL_MOON_SQUARE
                else:
                    tile = game.board.tile_at(pos)
                    sun = game.board.is_sun_square(pos)
                    moon = game.board.is_moon_square(pos)
                if tile is not None:
                    image = self.assets.tile(tile)
                elif sun:
                    image = self.assets.sun_square()
                elif moon:
                    image = self.assets.moon_square()
                else:
                    image = None
                cell = pygame.Rect(
                    col_edges[col],
                    row_edges[row],
                    col_edges[col + 1] - col_edges[col],
                    row_edges[row + 1] - row_edges[row],
                )
                if image is not None:
                    scaled = self._scaled(image, cell.size)
                    surface.blit(scaled, cell.topleft)
                if hover_cell == pos and pos in preview_cells:
                    if preview_tile is not None:
                        preview = self._scaled(
                            self.assets.tile(preview_tile), cell.size
                        )
                        surface.blit(preview, cell.topleft)
                elif (
                    selected_tile is not None
                    and hover_cell == pos
                    and pos in legal_cells
                ):
                    preview = self._scaled(
                        self.assets.tile(selected_tile), cell.size
                    )
                    surface.blit(preview, cell.topleft)
                pygame.draw.rect(surface, self.theme.text, cell, width=1)
                if pos in legal_cells:
                    pygame.draw.rect(
                        surface, self.theme.accent, cell, width=3
                    )

    def _draw_rack(self, surface: pygame.Surface, layout: Layout) -> None:
        if self.theme.decorated:
            self._draw_rack_themed(surface, layout)
            return
        rack = (
            list(self.game.current_player.rack)
            if self.game is not None
            else []
        )
        rack_rect = layout.rack_rect
        side = rack_rect.height
        for index, slot in enumerate(self._slot_rects(layout)):
            if index < len(rack):
                scaled = self._scaled(
                    self.assets.tile(rack[index]), (side, side)
                )
                surface.blit(scaled, slot.topleft)
            else:
                pygame.draw.rect(
                    surface, self.theme.text, slot, width=2
                )
            if index == self.selected_index or index in self.exchange_selection:
                pygame.draw.rect(
                    surface, self.theme.accent, slot, width=4
                )

    @staticmethod
    def _format_clock_time(remaining: float) -> str:
        total = max(0, math.ceil(remaining))
        minutes, seconds = divmod(total, 60)
        return f"{minutes}:{seconds:02d}"

    @staticmethod
    def _clock_line(
        clock: ClockProtocol, player_index: int
    ) -> tuple[str, bool]:
        remaining = clock.remaining_seconds
        if isinstance(remaining, (tuple, list)):
            text = (
                "Clock: "
                + GameScreen._format_clock_time(remaining[player_index])
            )
            increment = clock.increment_seconds
            if isinstance(increment, int) and not isinstance(increment, bool):
                text += f" +{increment}s"
            return text, clock.active_player_index == player_index
        if clock.active_player_index == player_index:
            return (
                f"Clock: {GameScreen._format_clock_time(remaining)}",
                True,
            )
        return "", False

    def _select_panel_font_size(
        self,
        layout: Layout,
        player_count: int,
        line_count: int = PLAYER_BLOCK_LINES,
        status_line_count: int = STATUS_LINE_COUNT,
    ) -> int:
        for size in PANEL_FONT_SIZES:
            linesize = self.theme.get_font(size).get_linesize()
            area = (
                layout.panel_rect.height
                - BUTTON_STACK_HEIGHT
                - status_line_count * linesize
                - 2 * self.theme.gap
            )
            required = (
                player_count * (line_count * linesize)
                + (player_count - 1) * PLAYER_BLOCK_GAP
            )
            if required <= area:
                return size
        return PANEL_FONT_SIZES[-1]

    def _draw_stone(
        self,
        surface: pygame.Surface,
        font: pygame.font.Font,
        image: pygame.Surface,
        count: int,
        x: int,
        line_rect: pygame.Rect,
        linesize: int,
    ) -> int:
        previous = surface.get_clip()
        surface.set_clip(line_rect)
        icon_rect = pygame.Rect(x, line_rect.y, linesize, linesize)
        scaled = self._scaled(image, (linesize, linesize))
        surface.blit(scaled, icon_rect.topleft)
        x = icon_rect.right + 4
        rendered = font.render(str(count), True, self.theme.text)
        surface.blit(
            rendered,
            (x, line_rect.centery - rendered.get_height() // 2),
        )
        surface.set_clip(previous)
        return x + rendered.get_width()

    def _draw_player_block(
        self,
        surface: pygame.Surface,
        block: pygame.Rect,
        player: PlayerProtocol,
        font: pygame.font.Font,
        linesize: int,
        *,
        clock_text: str = "",
        clock_color: tuple[int, int, int] | None = None,
        wins_text: str = "",
        wins_line_index: int = SERIES_WINS_LINE_INDEX,
    ) -> None:
        if getattr(player, "resigned", False):
            marker = " (out)"
            name_width = block.width - 4 - font.size(marker)[0]
            name = self._fit_text(font, player.name, name_width) + marker
        else:
            name = player.name
        lines = [
            name,
            f"Pool: {len(player.pool)}",
            f"Rack: {len(player.rack)}",
        ]
        for line_index, text in enumerate(lines):
            line_rect = pygame.Rect(
                block.x,
                block.y + line_index * linesize,
                block.width,
                linesize,
            )
            self._blit_text(
                surface, font, text, self.theme.text, line_rect
            )
        stone_line = pygame.Rect(
            block.x,
            block.y + STONE_LINE_INDEX * linesize,
            block.width,
            linesize,
        )
        x = block.x + 4
        x = self._draw_stone(
            surface,
            font,
            self.assets.sunstone(),
            player.sunstones,
            x,
            stone_line,
            linesize,
        )
        x += 8
        self._draw_stone(
            surface,
            font,
            self.assets.halfstone(),
            player.halfstones,
            x,
            stone_line,
            linesize,
        )
        if clock_text:
            clock_line = pygame.Rect(
                block.x,
                block.y + CLOCK_LINE_INDEX * linesize,
                block.width,
                linesize,
            )
            self._blit_text(
                surface,
                font,
                clock_text,
                self.theme.text if clock_color is None else clock_color,
                clock_line,
            )
        if wins_text:
            wins_line = pygame.Rect(
                block.x,
                block.y + wins_line_index * linesize,
                block.width,
                linesize,
            )
            self._blit_text(surface, font, wins_text, self.theme.text, wins_line)

    def _draw_status_lines(
        self,
        surface: pygame.Surface,
        layout: Layout,
        font: pygame.font.Font,
        linesize: int,
    ) -> None:
        game = self.game
        if game is None or game.game_over:
            return
        panel = layout.panel_rect
        inner_x = panel.x + self.theme.gap
        inner_width = panel.width - 2 * self.theme.gap
        stack_top = panel.bottom - BUTTON_STACK_HEIGHT
        series = self._series
        line_count = (
            SERIES_STATUS_LINE_COUNT
            if series is not None
            else STATUS_LINE_COUNT
        )
        top = stack_top - self.theme.gap - line_count * linesize
        texts = []
        if series is not None:
            texts.append(
                f"Game {series.current_game_number}. "
                f"First to {series.wins_needed} wins."
            )
        texts.extend(
            [
                "Next move: Free"
                if game.is_next_move_free
                else "Next move: Paid",
                (
                    f"Free moves: {game.free_moves_remaining}"
                    if game.free_moves_remaining > 0
                    else ""
                ),
            ]
        )
        for index, text in enumerate(texts):
            rect = pygame.Rect(
                inner_x, top + index * linesize, inner_width, linesize
            )
            self._blit_text(surface, font, text, self.theme.text, rect)

    def _draw_status_card_themed(
        self,
        surface: pygame.Surface,
        layout: Layout,
        line_count: int,
        linesize: int,
    ) -> None:
        game = self.game
        if game is None or game.game_over:
            return
        theme = self.theme
        panel = layout.panel_rect
        inner_x = panel.x + theme.gap
        inner_width = panel.width - 2 * theme.gap
        stack_top = panel.bottom - BUTTON_STACK_HEIGHT
        series = self._series
        reserved_top = stack_top - theme.gap - line_count * linesize
        card_bottom = stack_top - theme.gap
        card_height = 64 if series is not None else 52
        card = pygame.Rect(
            inner_x,
            max(reserved_top - 4, card_bottom - card_height),
            inner_width,
            card_height,
        )
        ocean.draw_round_rect(
            surface,
            card,
            radius=12,
            fill=theme.status_fill,  # type: ignore[attr-defined]
            border=theme.status_border,  # type: ignore[attr-defined]
            border_width=1,
        )
        title_y = card.y + 9
        subtitle_y = title_y + 19
        if series is not None:
            series_font = theme.bold_font(10)  # type: ignore[attr-defined]
            self._blit_text(
                surface,
                series_font,
                f"Game {series.current_game_number}  ·  First to "
                f"{series.wins_needed} wins",
                theme.muted,  # type: ignore[attr-defined]
                pygame.Rect(card.x + 32, card.y + 5, card.width - 42, 14),
            )
            title_y = card.y + 21
            subtitle_y = title_y + 17
        free = game.is_next_move_free
        title_font = theme.bold_font(14)  # type: ignore[attr-defined]
        title_text = "Next move: Free" if free else "Next move: Paid"
        dot_center = (card.x + 18, title_y + 8)
        if free:
            halo = pygame.Surface((22, 22), pygame.SRCALPHA)
            pygame.draw.circle(halo, (*theme.accent, 48), (11, 11), 10)
            surface.blit(halo, (dot_center[0] - 11, dot_center[1] - 11))
        pygame.draw.circle(
            surface,
            theme.accent if free else theme.muted,  # type: ignore[attr-defined]
            dot_center,
            4,
        )
        pill_width = 42
        pill = pygame.Rect(
            card.right - 12 - pill_width, title_y, pill_width, 20
        )
        ocean.draw_round_rect(
            surface,
            pill,
            radius=10,
            fill=theme.soft_fill,  # type: ignore[attr-defined]
            border=theme.soft_border,  # type: ignore[attr-defined]
            border_width=1,
        )
        pill_font = theme.bold_font(10)  # type: ignore[attr-defined]
        pill_label = "FREE" if free else "PAID"
        rendered_pill = pill_font.render(
            pill_label,
            True,
            theme.accent if free else theme.muted,  # type: ignore[attr-defined]
        )
        surface.blit(
            rendered_pill, rendered_pill.get_rect(center=pill.center)
        )
        title_width = max(
            20, pill.x - (card.x + 32) - 8
        )
        self._blit_text(
            surface,
            title_font,
            title_text,
            theme.text,
            pygame.Rect(card.x + 32, title_y, title_width, 18),
        )
        if game.free_moves_remaining > 0:
            subtitle = (
                f"Free moves remaining: {game.free_moves_remaining}"
            )
        else:
            subtitle = "Place a tile or exchange"
        subtitle_font = theme.get_font(12)
        self._blit_text(
            surface,
            subtitle_font,
            subtitle,
            theme.muted,  # type: ignore[attr-defined]
            pygame.Rect(
                card.x + 32,
                subtitle_y,
                card.width - 44,
                max(14, card.bottom - subtitle_y - 6),
            ),
        )

    def _draw_buttons(self, surface: pygame.Surface, layout: Layout) -> None:
        for control in self._panel_controls(layout):
            button = control.rect
            color = (
                self.theme.text if control.enabled else self.theme.disabled
            )
            pygame.draw.rect(surface, color, button, width=2)
            max_width = button.width - 8
            font = self.theme.get_font(PANEL_FONT_SIZES[-1])
            text = control.label
            for size in PANEL_FONT_SIZES:
                candidate = self.theme.get_font(size)
                if candidate.size(text)[0] <= max_width:
                    font = candidate
                    break
            else:
                text = self._fit_text(font, text, max_width)
            if text:
                label = font.render(text, True, color)
                surface.blit(label, label.get_rect(center=button.center))

    def _draw_panel_themed(
        self, surface: pygame.Surface, layout: Layout
    ) -> None:
        theme = self.theme
        panel = layout.panel_rect
        ocean.draw_panel(
            surface,
            panel,
            radius=theme.panel_radius,  # type: ignore[attr-defined]
            fill=theme.panel_fill,  # type: ignore[attr-defined]
            border=theme.panel_border,  # type: ignore[attr-defined]
            accent_top=theme.panel_accent,  # type: ignore[attr-defined]
            accent_margin=18,
            shadow_alpha=125,
            shadow_grow=8,
            shadow_offset=12,
        )
        inner_x = panel.x + theme.gap
        inner_width = panel.width - 2 * theme.gap
        game = self.game
        players = list(game.players) if game is not None else []
        clock = getattr(game, "clock", None) if game is not None else None
        series = self._series

        kicker_font = theme.black_font(10)  # type: ignore[attr-defined]
        self._blit_text(
            surface,
            kicker_font,
            "TABLE",
            theme.accent,
            pygame.Rect(inner_x, panel.y + 12, inner_width, 14),
        )
        title_font = theme.black_font(22)  # type: ignore[attr-defined]
        self._blit_text(
            surface,
            title_font,
            "Players",
            theme.text,
            pygame.Rect(inner_x, panel.y + 23, inner_width, 28),
        )
        count_font = theme.bold_font(11)  # type: ignore[attr-defined]
        count_label = f"{len(players)} players" if players else "No game"
        count_width = count_font.size(count_label)[0] + 16
        count_rect = pygame.Rect(
            panel.right - theme.gap - count_width, panel.y + 20, count_width, 24
        )
        ocean.draw_round_rect(
            surface,
            count_rect,
            radius=12,
            fill=theme.soft_fill,  # type: ignore[attr-defined]
            border=theme.soft_border,  # type: ignore[attr-defined]
            border_width=1,
        )
        rendered_count = count_font.render(count_label, True, theme.muted)  # type: ignore[attr-defined]
        surface.blit(
            rendered_count,
            rendered_count.get_rect(center=count_rect.center),
        )

        if series is not None:
            line_count = (
                SERIES_TIMED_PLAYER_BLOCK_LINES
                if clock is not None
                else SERIES_PLAYER_BLOCK_LINES
            )
            status_line_count = SERIES_STATUS_LINE_COUNT
            wins = (
                self._pending_wins()
                if self._overlay_visible()
                else series.wins
            )
        else:
            line_count = (
                TIMED_PLAYER_BLOCK_LINES
                if clock is not None
                else PLAYER_BLOCK_LINES
            )
            status_line_count = STATUS_LINE_COUNT
            wins = None
        header_extra = 54
        font_size = PANEL_FONT_SIZES[-1]
        for size in PANEL_FONT_SIZES:
            linesize = theme.get_font(size).get_linesize()
            area = (
                panel.height
                - BUTTON_STACK_HEIGHT
                - status_line_count * linesize
                - 2 * theme.gap
                - header_extra
            )
            required = (
                len(players) * (line_count * linesize)
                + max(0, len(players) - 1) * PLAYER_BLOCK_GAP
            )
            if required <= area:
                font_size = size
                break
        font = theme.get_font(font_size)
        linesize = font.get_linesize()
        block_height = line_count * linesize
        if game is None:
            accent_player = None
        elif game.game_over:
            accent_player = self._winner()
        else:
            accent_player = game.current_player
        wins_line_index = (
            SERIES_TIMED_WINS_LINE_INDEX
            if clock is not None
            else SERIES_WINS_LINE_INDEX
        )
        for index, player in enumerate(players):
            block = pygame.Rect(
                inner_x,
                panel.y
                + header_extra
                + index * (block_height + PLAYER_BLOCK_GAP),
                inner_width,
                block_height,
            )
            active = player is accent_player
            ocean.draw_round_rect(
                surface,
                block.inflate(0, 8),
                radius=theme.card_radius,  # type: ignore[attr-defined]
                fill=theme.active_fill  # type: ignore[attr-defined]
                if active
                else theme.card_fill,  # type: ignore[attr-defined]
                border=theme.active_border  # type: ignore[attr-defined]
                if active
                else theme.card_border,  # type: ignore[attr-defined]
                border_width=2 if active else 1,
            )
            clock_text = ""
            clock_color = None
            if clock is not None:
                clock_text, is_active_clock = self._clock_line(clock, index)
                if clock.is_running and is_active_clock:
                    clock_color = theme.accent
            wins_text = (
                f"Wins: {wins[player.name]}" if wins is not None else ""
            )
            self._draw_player_block(
                surface,
                block,
                player,
                font,
                linesize,
                clock_text=clock_text,
                clock_color=clock_color,
                wins_text=wins_text,
                wins_line_index=wins_line_index,
            )
        self._draw_status_card_themed(
            surface, layout, status_line_count, linesize
        )
        for index, control in enumerate(self._panel_controls(layout)):
            button = control.rect
            max_width = button.width - 12
            label_font = theme.bold_font(PANEL_FONT_SIZES[-1])  # type: ignore[attr-defined]
            text = control.label
            for size in PANEL_FONT_SIZES:
                candidate = theme.get_font(size)
                if candidate.size(text)[0] <= max_width:
                    label_font = theme.bold_font(size)  # type: ignore[attr-defined]
                    break
            else:
                text = self._fit_text(label_font, text, max_width)
            ocean.draw_button(
                surface,
                button,
                text,
                label_font,
                primary=index == 0,
                enabled=control.enabled,
                radius=theme.button_radius,  # type: ignore[attr-defined]
                arrow=index == 0,
            )

    def _draw_panel(self, surface: pygame.Surface, layout: Layout) -> None:
        if self.theme.decorated:
            self._draw_panel_themed(surface, layout)
            return
        panel = layout.panel_rect
        pygame.draw.rect(surface, self.theme.text, panel, width=2)
        inner_x = panel.x + self.theme.gap
        inner_width = panel.width - 2 * self.theme.gap
        game = self.game
        players = list(game.players) if game is not None else []
        clock = getattr(game, "clock", None) if game is not None else None
        series = self._series
        if series is not None:
            line_count = (
                SERIES_TIMED_PLAYER_BLOCK_LINES
                if clock is not None
                else SERIES_PLAYER_BLOCK_LINES
            )
            status_line_count = SERIES_STATUS_LINE_COUNT
            wins = (
                self._pending_wins()
                if self._overlay_visible()
                else series.wins
            )
        else:
            line_count = (
                TIMED_PLAYER_BLOCK_LINES
                if clock is not None
                else PLAYER_BLOCK_LINES
            )
            status_line_count = STATUS_LINE_COUNT
            wins = None
        font_size = self._select_panel_font_size(
            layout, len(players), line_count, status_line_count
        )
        font = self.theme.get_font(font_size)
        linesize = font.get_linesize()
        block_height = line_count * linesize
        if game is None:
            accent_player = None
        elif game.game_over:
            accent_player = self._winner()
        else:
            accent_player = game.current_player
        wins_line_index = (
            SERIES_TIMED_WINS_LINE_INDEX
            if clock is not None
            else SERIES_WINS_LINE_INDEX
        )
        for index, player in enumerate(players):
            block = pygame.Rect(
                inner_x,
                panel.y + index * (block_height + PLAYER_BLOCK_GAP),
                inner_width,
                block_height,
            )
            clock_text = ""
            clock_color = None
            if clock is not None:
                clock_text, is_active_clock = self._clock_line(clock, index)
                if clock.is_running and is_active_clock:
                    clock_color = self.theme.accent
            wins_text = (
                f"Wins: {wins[player.name]}" if wins is not None else ""
            )
            self._draw_player_block(
                surface,
                block,
                player,
                font,
                linesize,
                clock_text=clock_text,
                clock_color=clock_color,
                wins_text=wins_text,
                wins_line_index=wins_line_index,
            )
            if player is accent_player:
                pygame.draw.rect(
                    surface, self.theme.accent, block, width=2
                )
        self._draw_status_lines(surface, layout, font, linesize)
        self._draw_buttons(surface, layout)

    def draw(self, surface: pygame.Surface, layout: Layout) -> None:
        self._layout = layout
        if self.theme.decorated:
            self._draw_themed(surface, layout)
            return
        surface.fill(self.theme.background)
        title = self.theme.get_font(48).render(
            self._title, True, self.theme.text
        )
        title_rect = layout.title_rect
        surface.blit(
            title,
            (title_rect.x, title_rect.centery - title.get_height() // 2),
        )
        status = self._status_text()
        if status:
            status_left = title_rect.x + title.get_width() + self.theme.gap
            status_rect = pygame.Rect(
                status_left,
                title_rect.y,
                max(0, title_rect.right - status_left),
                title_rect.height,
            )
            if status_rect.width > 0:
                font = self.theme.get_font(24)
                fitted = self._fit_text(font, status, status_rect.width)
                if fitted:
                    rendered = font.render(fitted, True, self.theme.text)
                    previous = surface.get_clip()
                    surface.set_clip(status_rect)
                    surface.blit(
                        rendered,
                        rendered.get_rect(midright=title_rect.midright),
                    )
                    surface.set_clip(previous)
        self._draw_board(surface, layout)
        self._draw_rack(surface, layout)
        self._draw_panel(surface, layout)
        self._draw_overlay(surface, layout)
        self._draw_resign_dialog(surface, layout)

    def _draw_overlay_themed(
        self, surface: pygame.Surface, layout: Layout
    ) -> None:
        theme = self.theme
        scrim = pygame.Surface(layout.window_size, pygame.SRCALPHA)
        scrim.fill((0, 7, 14, 156))
        surface.blit(scrim, (0, 0))
        card = self._overlay_card_rect(layout)
        ocean.draw_panel(
            surface,
            card,
            radius=20,
            fill=theme.panel_fill,  # type: ignore[attr-defined]
            border=theme.panel_border,  # type: ignore[attr-defined]
            accent_top=theme.panel_accent,  # type: ignore[attr-defined]
            accent_margin=20,
            shadow_alpha=150,
            shadow_grow=12,
            shadow_offset=16,
        )
        inner_x = card.x + OVERLAY_PADDING
        inner_width = card.width - 2 * OVERLAY_PADDING
        heading_font = theme.black_font(26)  # type: ignore[attr-defined]
        self._blit_text(
            surface,
            heading_font,
            self._overlay_heading(),
            theme.text,
            pygame.Rect(
                inner_x,
                card.y + OVERLAY_HEADING_TOP + 4,
                inner_width,
                OVERLAY_HEADING_HEIGHT,
            ),
        )
        text_font = theme.get_font(16)
        self._blit_text(
            surface,
            text_font,
            self._overlay_reason(),
            theme.muted,  # type: ignore[attr-defined]
            pygame.Rect(
                inner_x,
                card.y + OVERLAY_REASON_TOP + 6,
                inner_width,
                OVERLAY_REASON_HEIGHT,
            ),
        )
        for index, line in enumerate(self._overlay_count_lines()):
            self._blit_text(
                surface,
                text_font,
                line,
                theme.text,
                pygame.Rect(
                    inner_x,
                    card.y + OVERLAY_COUNT_TOP + 9 + index * 22,
                    inner_width,
                    22,
                ),
            )
        button_font = theme.bold_font(14)  # type: ignore[attr-defined]
        for index, button in enumerate(self._overlay_buttons(layout)):
            label = self._fit_text(
                button_font, button.label, button.rect.width - 12
            )
            ocean.draw_button(
                surface,
                button.rect,
                label,
                button_font,
                primary=index == 0,
                enabled=button.enabled,
                radius=theme.button_radius,  # type: ignore[attr-defined]
            )

    def _draw_overlay(
        self, surface: pygame.Surface, layout: Layout
    ) -> None:
        if not self._overlay_visible():
            return
        if self.theme.decorated:
            self._draw_overlay_themed(surface, layout)
            return
        scrim = pygame.Surface(layout.window_size, pygame.SRCALPHA)
        scrim.fill(OVERLAY_SCRIM_RGBA)
        surface.blit(scrim, (0, 0))
        card = self._overlay_card_rect(layout)
        pygame.draw.rect(surface, self.theme.background, card)
        pygame.draw.rect(surface, self.theme.text, card, width=2)
        inner_x = card.x + OVERLAY_PADDING
        inner_width = card.width - 2 * OVERLAY_PADDING
        heading_font = self.theme.get_font(OVERLAY_HEADING_FONT_SIZE)
        text_font = self.theme.get_font(OVERLAY_TEXT_FONT_SIZE)
        self._blit_text(
            surface,
            heading_font,
            self._overlay_heading(),
            self.theme.text,
            pygame.Rect(
                inner_x,
                card.y + OVERLAY_HEADING_TOP,
                inner_width,
                OVERLAY_HEADING_HEIGHT,
            ),
        )
        self._blit_text(
            surface,
            text_font,
            self._overlay_reason(),
            self.theme.text,
            pygame.Rect(
                inner_x,
                card.y + OVERLAY_REASON_TOP,
                inner_width,
                OVERLAY_REASON_HEIGHT,
            ),
        )
        for index, line in enumerate(self._overlay_count_lines()):
            self._blit_text(
                surface,
                text_font,
                line,
                self.theme.text,
                pygame.Rect(
                    inner_x,
                    card.y + OVERLAY_COUNT_TOP + index * OVERLAY_COUNT_HEIGHT,
                    inner_width,
                    OVERLAY_COUNT_HEIGHT,
                ),
            )
        for button in self._overlay_buttons(layout):
            color = (
                self.theme.text if button.enabled else self.theme.disabled
            )
            pygame.draw.rect(surface, color, button.rect, width=2)
            label = self._fit_text(
                text_font, button.label, button.rect.width - 8
            )
            if label:
                rendered = text_font.render(label, True, color)
                surface.blit(
                    rendered,
                    rendered.get_rect(center=button.rect.center),
                )

    def _draw_resign_dialog(
        self, surface: pygame.Surface, layout: Layout
    ) -> None:
        if not self._resign_dialog_open or self.game is None:
            return
        if self.theme.decorated:
            self._draw_resign_dialog_themed(surface, layout)
            return
        self._draw_resign_dialog_plain(surface, layout)

    def _draw_resign_dialog_themed(
        self, surface: pygame.Surface, layout: Layout
    ) -> None:
        theme = self.theme
        scrim = pygame.Surface(layout.window_size, pygame.SRCALPHA)
        scrim.fill((0, 7, 14, 156))
        surface.blit(scrim, (0, 0))
        card = self._resign_dialog_card_rect(layout)
        ocean.draw_panel(
            surface,
            card,
            radius=20,
            fill=theme.panel_fill,  # type: ignore[attr-defined]
            border=theme.panel_border,  # type: ignore[attr-defined]
            accent_top=theme.panel_accent,  # type: ignore[attr-defined]
            accent_margin=20,
            shadow_alpha=150,
            shadow_grow=12,
            shadow_offset=16,
        )
        inner_x = card.x + OVERLAY_PADDING
        inner_width = card.width - 2 * OVERLAY_PADDING
        heading_font = theme.black_font(26)  # type: ignore[attr-defined]
        self._blit_text(
            surface,
            heading_font,
            self._resign_dialog_heading(),
            theme.text,
            pygame.Rect(
                inner_x,
                card.y + OVERLAY_HEADING_TOP + 4,
                inner_width,
                OVERLAY_HEADING_HEIGHT,
            ),
        )
        text_font = theme.get_font(16)
        text_top = card.y + OVERLAY_REASON_TOP + 6
        text_bottom = card.bottom - OVERLAY_PADDING - OVERLAY_BUTTON_HEIGHT
        self._draw_resign_dialog_text(
            surface,
            text_font,
            theme.muted,  # type: ignore[attr-defined]
            pygame.Rect(
                inner_x,
                text_top,
                inner_width,
                text_bottom - text_top,
            ),
        )
        button_font = theme.bold_font(14)  # type: ignore[attr-defined]
        for index, button in enumerate(self._resign_dialog_buttons(layout)):
            label = self._fit_text(
                button_font, button.label, button.rect.width - 12
            )
            ocean.draw_button(
                surface,
                button.rect,
                label,
                button_font,
                primary=index == 0,
                enabled=True,
                radius=theme.button_radius,  # type: ignore[attr-defined]
            )

    def _draw_resign_dialog_plain(
        self, surface: pygame.Surface, layout: Layout
    ) -> None:
        scrim = pygame.Surface(layout.window_size, pygame.SRCALPHA)
        scrim.fill(OVERLAY_SCRIM_RGBA)
        surface.blit(scrim, (0, 0))
        card = self._resign_dialog_card_rect(layout)
        pygame.draw.rect(surface, self.theme.background, card)
        pygame.draw.rect(surface, self.theme.text, card, width=2)
        inner_x = card.x + OVERLAY_PADDING
        inner_width = card.width - 2 * OVERLAY_PADDING
        heading_font = self.theme.get_font(OVERLAY_HEADING_FONT_SIZE)
        text_font = self.theme.get_font(OVERLAY_TEXT_FONT_SIZE)
        self._blit_text(
            surface,
            heading_font,
            self._resign_dialog_heading(),
            self.theme.text,
            pygame.Rect(
                inner_x,
                card.y + OVERLAY_HEADING_TOP,
                inner_width,
                OVERLAY_HEADING_HEIGHT,
            ),
        )
        text_top = card.y + OVERLAY_REASON_TOP
        text_bottom = card.bottom - OVERLAY_PADDING - OVERLAY_BUTTON_HEIGHT
        self._draw_resign_dialog_text(
            surface,
            text_font,
            self.theme.text,
            pygame.Rect(
                inner_x,
                text_top,
                inner_width,
                text_bottom - text_top,
            ),
        )
        for button in self._resign_dialog_buttons(layout):
            pygame.draw.rect(surface, self.theme.text, button.rect, width=2)
            label = self._fit_text(
                text_font, button.label, button.rect.width - 8
            )
            if label:
                rendered = text_font.render(label, True, self.theme.text)
                surface.blit(
                    rendered,
                    rendered.get_rect(center=button.rect.center),
                )


class ResultScreen(Screen):
    _title = "Result"

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
            self.switch_to(ScreenId.SETUP)

    def draw(self, surface: pygame.Surface, layout: Layout) -> None:
        if self.theme.decorated:
            self.theme.paint_background(surface, layout.window_size)
            self._draw_theme_header(
                surface, layout, "Result", "", "Local play"
            )
            card = pygame.Rect(0, 0, 420, 170)
            card.center = layout.content_rect.center
            ocean.draw_panel(
                surface,
                card,
                radius=self.theme.panel_radius,  # type: ignore[attr-defined]
                fill=self.theme.panel_fill,  # type: ignore[attr-defined]
                border=self.theme.panel_border,  # type: ignore[attr-defined]
                accent_top=self.theme.panel_accent,  # type: ignore[attr-defined]
                accent_margin=24,
                shadow_alpha=125,
                shadow_grow=10,
                shadow_offset=14,
            )
            text = self.theme.black_font(40).render(  # type: ignore[attr-defined]
                self._title, True, self.theme.text
            )
            surface.blit(text, text.get_rect(center=card.center))
            return
        surface.fill(self.theme.background)
        text = self.theme.get_font(48).render(self._title, True, self.theme.text)
        surface.blit(text, text.get_rect(center=layout.title_rect.center))
