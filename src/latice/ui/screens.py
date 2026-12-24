from collections.abc import Callable, Sequence
from typing import Protocol

import pygame

from latice.assets import AssetLoader
from latice.ui.layout import BOARD_DIMENSION, Layout, compute_layout
from latice.ui.manager import ScreenId
from latice.ui.theme import Theme

GameFactory = Callable[[Sequence[str], int, int | None], object]

COUNT_BUTTON_WIDTH = 64
COUNT_BUTTON_HEIGHT = 40
COUNT_BUTTON_GAP = 8
COUNT_BUTTON_STRIDE = COUNT_BUTTON_WIDTH + COUNT_BUTTON_GAP
NAME_FIELD_WIDTH = 400
NAME_FIELD_HEIGHT = 40
NAME_FIELD_TOP = 56
NAME_FIELD_GAP = 8
NAME_FIELD_STRIDE = NAME_FIELD_HEIGHT + NAME_FIELD_GAP
RADIO_WIDTH = 400
RADIO_HEIGHT = 28
RADIO_TOP_GAP = 16
RADIO_GAP = 4
RADIO_STRIDE = RADIO_HEIGHT + RADIO_GAP
RADIO_MARKER_INSET = 4
RADIO_MARKER_SIZE = 20
RADIO_TEXT_OFFSET = 32
START_BUTTON_WIDTH = 160
START_BUTTON_HEIGHT = 44
ERROR_HEIGHT = 24
ERROR_GAP = 32
PANEL_FONT_SIZES = (24, 22, 20, 18, 16, 14, 12, 10)
BUTTON_LABELS = ("Place", "Exchange", "Wind", "Pass")
BUTTON_HEIGHT = 40
BUTTON_STACK_HEIGHT = 208
RACK_SLOT_COUNT = 5
PLAYER_BLOCK_LINES = 4
STONE_LINE_INDEX = PLAYER_BLOCK_LINES - 1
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


class TileProtocol(Protocol):
    is_wind: bool


class BoardProtocol(Protocol):
    def tile_at(self, pos: tuple[int, int]) -> object | None: ...

    def is_sun_square(self, pos: tuple[int, int]) -> bool: ...

    def is_moon_square(self, pos: tuple[int, int]) -> bool: ...

    def can_place(self, tile: TileProtocol, pos: tuple[int, int]) -> bool: ...


class PlayerProtocol(Protocol):
    name: str
    pool: Sequence[object]
    rack: Sequence[TileProtocol]
    sunstones: int
    halfstones: int


class OutcomeProtocol(Protocol):
    winner: PlayerProtocol | None


class GameProtocol(Protocol):
    board: BoardProtocol
    players: Sequence[PlayerProtocol]
    current_player: PlayerProtocol
    game_over: bool
    outcome: OutcomeProtocol | None
    is_next_move_free: bool

    def place_tile(
        self,
        index: int,
        pos: tuple[int, int],
        payment: object | None = None,
    ) -> object: ...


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

    def draw(self, surface: pygame.Surface, layout: Layout) -> None:
        return None

    @staticmethod
    def _blit_text(
        surface: pygame.Surface,
        font: pygame.font.Font,
        text: str,
        color: tuple[int, int, int],
        rect: pygame.Rect,
    ) -> None:
        previous = surface.get_clip()
        surface.set_clip(rect)
        rendered = font.render(text, True, color)
        surface.blit(
            rendered,
            (rect.x + 4, rect.centery - rendered.get_height() // 2),
        )
        surface.set_clip(previous)


class SetupScreen(Screen):
    _title = "Setup"

    def __init__(
        self,
        theme: Theme,
        assets: AssetLoader,
        switch_to: SwitchTo,
        game_factory: GameFactory | None = None,
        seed: int | None = None,
    ) -> None:
        super().__init__(theme, assets, switch_to)
        self.game_factory = game_factory
        self.seed = seed
        self._layout = compute_layout((1200, 800))
        self._reset_form()

    def _get_name(self, slot: int) -> str:
        return getattr(self, f"name_{slot}")

    def _set_name(self, slot: int, value: str) -> None:
        setattr(self, f"name_{slot}", value)

    def _reset_form(self) -> None:
        self.player_count = 2
        for slot in range(1, 5):
            self._set_name(slot, f"Player {slot}")
        self.starting_player_index = 0
        self.error_message = None
        self.focused_control = "name_1"
        self._set_rects(self._layout)

    def _set_rects(self, layout: Layout) -> None:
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
        if self._radio_rects:
            self._starting_rect = self._radio_rects[0].union(
                self._radio_rects[-1]
            )
        else:
            self._starting_rect = pygame.Rect(form.left, radio_top, RADIO_WIDTH, 0)
        self._start_rect = pygame.Rect(
            form.left,
            form.bottom - START_BUTTON_HEIGHT,
            START_BUTTON_WIDTH,
            START_BUTTON_HEIGHT,
        )
        self._error_rect = pygame.Rect(
            form.left, self._start_rect.top - ERROR_GAP, form.width, ERROR_HEIGHT
        )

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
        self.player_count = new_count
        if not 0 <= self.starting_player_index < new_count:
            self.starting_player_index = 0
        self.error_message = None
        self._set_rects(self._layout)

    def enter(self, payload: object | None = None) -> None:
        self._reset_form()

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._handle_click(event.pos)
        elif event.type == pygame.KEYDOWN:
            self._handle_key_down(event)

    @staticmethod
    def _typed_char(event: pygame.event.Event) -> str | None:
        text = getattr(event, "unicode", "")
        if text:
            return text[0] if text[0].isprintable() else None
        if 32 <= event.key <= 126:
            return chr(event.key)
        return None

    def _focus_controls(self) -> list[str]:
        names = [f"name_{index}" for index in range(1, self.player_count + 1)]
        return ["count", *names, "starting", "start"]

    def _move_focus_tab(self, step: int) -> None:
        controls = self._focus_controls()
        index = controls.index(self.focused_control)
        self.focused_control = controls[(index + step) % len(controls)]

    def _advance_focus(self) -> None:
        controls = self._focus_controls()
        index = controls.index(self.focused_control)
        self.focused_control = controls[min(index + 1, len(controls) - 1)]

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
            for earlier_slot, earlier_name in enumerate(stripped_names, start=1):
                if name == earlier_name:
                    return f"Player {slot} name duplicates Player {earlier_slot}."
            stripped_names.append(name)
        index = self.starting_player_index
        if not self._is_plain_int(index) or not 0 <= index < self.player_count:
            return "Select a starting player."
        return None

    def _attempt_start(self) -> None:
        error = self._validate_form()
        if error is not None:
            self.error_message = error
            return
        self.error_message = None
        if self.game_factory is None:
            raise RuntimeError("no game factory is configured")
        names = [
            self._get_name(slot).strip()
            for slot in range(1, self.player_count + 1)
        ]
        game = self.game_factory(names, self.starting_player_index, self.seed)
        self.switch_to(ScreenId.GAME, game)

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
                    index = min(controls.index("starting"), index + 1)
                self.focused_control = controls[index]
            elif event.key == pygame.K_RETURN:
                self._advance_focus()
            elif event.key == pygame.K_BACKSPACE:
                self._set_name(slot, self._get_name(slot)[:-1])
                self.error_message = None
            else:
                char = self._typed_char(event)
                if char is not None:
                    self._set_name(slot, self._get_name(slot) + char)
                    self.error_message = None

    def _handle_click(self, pos: tuple[int, int]) -> None:
        for index, rect in enumerate(self._count_button_rects):
            if rect.collidepoint(pos):
                self._set_player_count(2 + index)
                self.focused_control = "count"
                return
        for index, rect in enumerate(self._name_rects):
            if rect.collidepoint(pos):
                self.focused_control = f"name_{index + 1}"
                return
        for index, rect in enumerate(self._radio_rects):
            if rect.collidepoint(pos):
                self._set_starting_index(index)
                self.focused_control = "starting"
                return
        if self._start_rect.collidepoint(pos):
            self._attempt_start()

    def draw(self, surface: pygame.Surface, layout: Layout) -> None:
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
            pygame.draw.rect(surface, text_color, rect, width=2)
            self._blit_text(surface, font, name, text_color, rect)
            if self.focused_control == f"name_{slot}":
                pygame.draw.rect(surface, accent, rect, width=2)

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
        self._layout = compute_layout((1200, 800))
        self.selected_index: int | None = None
        self.dragging = False
        self._pressed_was_selected = False
        self._hover_pos: tuple[int, int] | None = None
        self._feedback_text = ""
        self._feedback_time = 0.0

    def enter(self, payload: object | None = None) -> None:
        self.game = payload  # type: ignore[assignment]
        self.selected_index = None
        self.dragging = False
        self._pressed_was_selected = False
        self._hover_pos = None
        self._feedback_text = ""
        self._feedback_time = 0.0

    def _winner(self) -> PlayerProtocol | None:
        game = self.game
        if game is None or not game.game_over:
            return None
        outcome = game.outcome
        return None if outcome is None else outcome.winner

    def update(self, dt: float) -> None:
        if self._feedback_time > 0:
            self._feedback_time -= dt
            if self._feedback_time <= 0:
                self._clear_feedback()

    def _set_feedback(self, text: str) -> None:
        self._feedback_text = text
        self._feedback_time = 2.0

    def _clear_feedback(self) -> None:
        self._feedback_text = ""
        self._feedback_time = 0.0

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

    def handle_event(self, event: pygame.event.Event) -> None:
        game = self.game
        if game is None or game.game_over:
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
            return
        if event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 3:
                self._cancel()
                return
            if event.button != 1 or self.dragging:
                return
            slot = self._slot_at(event.pos)
            if slot is not None:
                if game.current_player.rack[slot].is_wind:
                    self._set_feedback("Wind tiles cannot be placed.")
                    return
                self._clear_feedback()
                self._pressed_was_selected = self.selected_index == slot
                self.selected_index = slot
                self.dragging = True
                return
            cell = self._board_cell_at(event.pos)
            if cell is not None and self.selected_index is not None:
                self._attempt_placement(cell)
        elif event.type == pygame.MOUSEBUTTONUP:
            if event.button != 1 or not self.dragging:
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
                self.selected_index = None
                self._clear_feedback()
            self._pressed_was_selected = False

    def _cancel(self) -> None:
        self.selected_index = None
        self.dragging = False
        self._pressed_was_selected = False
        self._clear_feedback()

    def _attempt_placement(self, pos: tuple[int, int]) -> None:
        game = self.game
        if game is None or self.selected_index is None:
            return
        index = self.selected_index
        tile = game.current_player.rack[index]
        if not game.board.can_place(tile, pos):
            self._set_feedback("Illegal placement.")
            return
        if not game.is_next_move_free:
            self._set_feedback("Extra move requires payment.")
            return
        try:
            game.place_tile(index, pos)
        except ValueError as error:
            self._set_feedback(str(error) or "Illegal placement.")
            return
        self.selected_index = None
        self.dragging = False
        self._pressed_was_selected = False
        self._clear_feedback()

    def _draw_board(self, surface: pygame.Surface, layout: Layout) -> None:
        board_rect = layout.board_rect
        col_edges, row_edges = self._board_edges(board_rect)
        game = self.game
        selected_tile = None
        if game is not None and self.selected_index is not None:
            rack = game.current_player.rack
            if 0 <= self.selected_index < len(rack):
                selected_tile = rack[self.selected_index]
        legal_cells: set[tuple[int, int]] = set()
        if game is not None and selected_tile is not None:
            for row in range(BOARD_DIMENSION):
                for col in range(BOARD_DIMENSION):
                    pos = (row, col)
                    if game.board.tile_at(pos) is None and game.board.can_place(
                        selected_tile, pos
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
                    scaled = pygame.transform.smoothscale(image, cell.size)
                    surface.blit(scaled, cell.topleft)
                if (
                    selected_tile is not None
                    and hover_cell == pos
                    and pos in legal_cells
                ):
                    preview = pygame.transform.smoothscale(
                        self.assets.tile(selected_tile), cell.size
                    )
                    surface.blit(preview, cell.topleft)
                pygame.draw.rect(surface, self.theme.text, cell, width=1)
                if pos in legal_cells:
                    pygame.draw.rect(
                        surface, self.theme.accent, cell, width=3
                    )

    def _draw_rack(self, surface: pygame.Surface, layout: Layout) -> None:
        rack = (
            list(self.game.current_player.rack)
            if self.game is not None
            else []
        )
        rack_rect = layout.rack_rect
        side = rack_rect.height
        for index, slot in enumerate(self._slot_rects(layout)):
            if index < len(rack):
                scaled = pygame.transform.smoothscale(
                    self.assets.tile(rack[index]), (side, side)
                )
                surface.blit(scaled, slot.topleft)
            else:
                pygame.draw.rect(
                    surface, self.theme.text, slot, width=2
                )
            if index == self.selected_index:
                pygame.draw.rect(
                    surface, self.theme.accent, slot, width=4
                )

    def _select_panel_font_size(
        self, layout: Layout, player_count: int
    ) -> int:
        area = (
            layout.panel_rect.height
            - BUTTON_STACK_HEIGHT
            - self.theme.gap
        )
        for size in PANEL_FONT_SIZES:
            linesize = self.theme.get_font(size).get_linesize()
            required = (
                player_count * (PLAYER_BLOCK_LINES * linesize)
                + (player_count - 1) * self.theme.gap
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
        scaled = pygame.transform.smoothscale(
            image, (linesize, linesize)
        )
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
    ) -> None:
        lines = [
            player.name,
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

    def _draw_buttons(
        self,
        surface: pygame.Surface,
        layout: Layout,
        inner_x: int,
        inner_width: int,
    ) -> None:
        stack_top = layout.panel_rect.bottom - BUTTON_STACK_HEIGHT
        font = self.theme.get_font(24)
        for index, label_text in enumerate(BUTTON_LABELS):
            button = pygame.Rect(
                inner_x,
                stack_top
                + index * (BUTTON_HEIGHT + self.theme.gap),
                inner_width,
                BUTTON_HEIGHT,
            )
            pygame.draw.rect(
                surface, self.theme.disabled, button, width=2
            )
            label = font.render(label_text, True, self.theme.disabled)
            surface.blit(label, label.get_rect(center=button.center))

    def _draw_panel(self, surface: pygame.Surface, layout: Layout) -> None:
        panel = layout.panel_rect
        pygame.draw.rect(surface, self.theme.text, panel, width=2)
        inner_x = panel.x + self.theme.gap
        inner_width = panel.width - 2 * self.theme.gap
        game = self.game
        players = list(game.players) if game is not None else []
        font_size = self._select_panel_font_size(layout, len(players))
        font = self.theme.get_font(font_size)
        linesize = font.get_linesize()
        block_height = PLAYER_BLOCK_LINES * linesize
        if game is None:
            accent_player = None
        elif game.game_over:
            accent_player = self._winner()
        else:
            accent_player = game.current_player
        for index, player in enumerate(players):
            block = pygame.Rect(
                inner_x,
                panel.y + index * (block_height + self.theme.gap),
                inner_width,
                block_height,
            )
            self._draw_player_block(
                surface, block, player, font, linesize
            )
            if player is accent_player:
                pygame.draw.rect(
                    surface, self.theme.accent, block, width=2
                )
        self._draw_buttons(surface, layout, inner_x, inner_width)

    def draw(self, surface: pygame.Surface, layout: Layout) -> None:
        self._layout = layout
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
            rendered = self.theme.get_font(24).render(
                status, True, self.theme.text
            )
            previous = surface.get_clip()
            surface.set_clip(title_rect)
            surface.blit(
                rendered, rendered.get_rect(midright=title_rect.midright)
            )
            surface.set_clip(previous)
        self._draw_board(surface, layout)
        self._draw_rack(surface, layout)
        self._draw_panel(surface, layout)


class ResultScreen(Screen):
    _title = "Result"

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
            self.switch_to(ScreenId.SETUP)

    def draw(self, surface: pygame.Surface, layout: Layout) -> None:
        surface.fill(self.theme.background)
        text = self.theme.get_font(48).render(self._title, True, self.theme.text)
        surface.blit(text, text.get_rect(center=layout.title_rect.center))
