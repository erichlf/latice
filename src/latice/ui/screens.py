from collections.abc import Callable, Sequence
from typing import Protocol

import pygame

from latice.assets import AssetLoader
from latice.ui.layout import Layout, compute_layout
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


class SwitchTo(Protocol):
    def __call__(
        self, screen_id: ScreenId, payload: object | None = None
    ) -> None: ...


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
        self.game: object | None = None

    def enter(self, payload: object | None = None) -> None:
        self.game = payload

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
            self.switch_to(ScreenId.RESULT)

    def draw(self, surface: pygame.Surface, layout: Layout) -> None:
        surface.fill(self.theme.background)
        text = self.theme.get_font(48).render(self._title, True, self.theme.text)
        surface.blit(text, text.get_rect(center=layout.title_rect.center))


class ResultScreen(Screen):
    _title = "Result"

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
            self.switch_to(ScreenId.SETUP)

    def draw(self, surface: pygame.Surface, layout: Layout) -> None:
        surface.fill(self.theme.background)
        text = self.theme.get_font(48).render(self._title, True, self.theme.text)
        surface.blit(text, text.get_rect(center=layout.title_rect.center))
