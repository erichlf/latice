import ast
import dataclasses
import os
import random
import subprocess
import sys
from collections import Counter
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace

import pygame
import pytest

from latice.ai import Difficulty, PlayerKind
from latice.assets import AssetLoader
from latice.board import SUN_SQUARES, Board
from latice.clock import ChessClock, ChessPreset, TurnTimer
from latice.game import EndReason, Game, Outcome, Payment
from latice.game_factory import SetupKind, create_game
from latice.match import MatchKind, MatchSeries
from latice.player import Player
from latice.scoring import ScoringMode
from latice.tiles import WIND_TILE, Color, Shape, Tile
from latice.ui import app as app_module
from latice.ui.app import App, main
from latice.ui.layout import GAP, Layout, compute_layout
from latice.ui.manager import ScreenId, ScreenManager
from latice.ui.screens import (
    BOARD_OPTIONS,
    HINT_FONT_SIZE,
    MATCH_OPTIONS,
    TIMER_OPTIONS,
    GameScreen,
    GameStartPayload,
    OverlayAction,
    PanelAction,
    PendingExchange,
    PendingPlacement,
    PendingWindAction,
    ResultScreen,
    Screen,
    SetupBoard,
    SetupConfig,
    SetupDifficulty,
    SetupMatch,
    SetupPlayerKind,
    SetupScreen,
    SetupSnapshot,
    SetupTimer,
)
from latice.ui.theme import AbyssalTheme, Theme


@pytest.fixture(autouse=True)
def dummy_driver(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    yield
    pygame.quit()


def keydown(key, mod=0):
    return pygame.event.Event(pygame.KEYDOWN, {"key": key, "mod": mod})


def start_setup_events():
    return [
        keydown(pygame.K_TAB, pygame.KMOD_SHIFT),
        keydown(pygame.K_TAB, pygame.KMOD_SHIFT),
        keydown(pygame.K_RETURN),
    ]


class GameStub:
    def __init__(self):
        self.board = Board()
        self.players = []
        self.current_player = Player("Player 1")
        self.game_over = False
        self.outcome = None
        self.is_next_move_free = True
        self.free_moves_remaining = 0
        self.wind_buyback_cost = 3
        self.can_undo = False

    def place_tile(self, index, pos, payment=None):
        return None

    def end_turn(self):
        return None

    def exchange_tiles(self, indices, payment=None):
        return None

    def available_payments(self):
        return ()

    def play_wind_tile(self, index, source, dest, payment=None):
        return None

    def buy_back_wind(self):
        return None

    def can_buy_back_wind(self):
        return False

    def undo(self):
        return False

    def resign(self):
        return None


@pytest.mark.parametrize(
    ("size", "board_rect", "rack_rect"),
    [
        ((800, 600), (92, 104, 411, 411), (92, 531, 411, 45)),
        ((1200, 800), (152, 104, 591, 591), (152, 711, 591, 65)),
        ((1600, 1000), (212, 104, 771, 771), (212, 891, 771, 85)),
    ],
)
def test_layout_board_and_rack_rects(size, board_rect, rack_rect):
    layout = compute_layout(size)

    assert isinstance(layout, Layout)
    assert layout.window_size == size
    assert layout.board_rect == board_rect
    assert layout.rack_rect == rack_rect


def test_layout_at_1200_by_800():
    layout = compute_layout((1200, 800))

    assert layout.content_rect == (24, 24, 1152, 752)
    assert layout.title_rect == (24, 24, 1152, 64)
    assert layout.panel_rect == (888, 104, 288, 672)


def test_layout_at_800_by_600():
    layout = compute_layout((800, 600))

    assert layout.content_rect == (24, 24, 752, 552)
    assert layout.title_rect == (24, 24, 752, 64)
    assert layout.panel_rect == (588, 104, 188, 472)


def test_layout_is_frozen():
    layout = compute_layout((1200, 800))

    with pytest.raises(FrozenInstanceError):
        layout.window_size = (800, 600)


def test_layout_positional_constructor_derives_rack_rect():
    layout = Layout(
        (1200, 800),
        (24, 24, 1152, 752),
        (24, 24, 1152, 64),
        (152, 104, 591, 591),
        (888, 104, 288, 672),
    )

    assert layout.window_size == (1200, 800)
    assert layout.content_rect == (24, 24, 1152, 752)
    assert layout.title_rect == (24, 24, 1152, 64)
    assert layout.board_rect == (152, 104, 591, 591)
    assert layout.rack_rect == (152, 711, 591, 65)
    assert layout.panel_rect == (888, 104, 288, 672)


def test_layout_returned_rects_are_fresh_copies_not_mutable_storage():
    layout = compute_layout((1200, 800))
    properties = (
        "content_rect",
        "title_rect",
        "board_rect",
        "rack_rect",
        "panel_rect",
    )
    expected = {name: getattr(layout, name) for name in properties}

    for name in properties:
        rect = getattr(layout, name)
        rect.x += 100
        rect.y += 100
        rect.width += 100
        rect.height += 100

    for name in properties:
        assert getattr(layout, name) == expected[name]
    assert layout.window_size == (1200, 800)
    first = layout.content_rect
    assert layout.content_rect is not first


def test_layout_public_surface_matches_constructor_without_dataclass_fields():
    layout = compute_layout((1200, 800))
    same = Layout(
        (1200, 800),
        layout.content_rect,
        layout.title_rect,
        layout.board_rect,
        layout.panel_rect,
    )

    assert not dataclasses.is_dataclass(layout)
    assert same == layout
    assert repr(layout) == repr(same)
    assert layout != compute_layout((800, 600))
    with pytest.raises(FrozenInstanceError):
        layout._board_rect = pygame.Rect(0, 0, 1, 1)


class StubScreen:
    def __init__(self, manager=None):
        self.manager = manager
        self.enters = []

    def enter(self, payload=None):
        state = None
        if self.manager is not None:
            state = (self.manager.current_screen, self.manager.current_screen_id)
        self.enters.append((payload, state))


def test_manager_starts_without_current_screen():
    manager = ScreenManager()

    assert manager.current_screen is None
    assert manager.current_screen_id is None


def test_manager_register_rejects_non_screen_id():
    manager = ScreenManager()

    with pytest.raises(TypeError):
        manager.register("SETUP", StubScreen())


def test_manager_register_rejects_duplicate_id():
    manager = ScreenManager()
    manager.register(ScreenId.SETUP, StubScreen())

    with pytest.raises(ValueError):
        manager.register(ScreenId.SETUP, StubScreen())


def test_manager_switch_rejects_non_screen_id():
    manager = ScreenManager()

    with pytest.raises(TypeError):
        manager.switch_to("SETUP")


def test_manager_switch_rejects_unregistered_id():
    manager = ScreenManager()
    manager.register(ScreenId.SETUP, StubScreen())

    with pytest.raises(ValueError):
        manager.switch_to(ScreenId.GAME)


def test_manager_switch_sets_current_before_enter_with_payload():
    manager = ScreenManager()
    screen = StubScreen(manager)
    manager.register(ScreenId.SETUP, screen)
    payload = object()

    manager.switch_to(ScreenId.SETUP, payload)

    assert manager.current_screen is screen
    assert manager.current_screen_id is ScreenId.SETUP
    assert screen.enters == [(payload, (screen, ScreenId.SETUP))]
    assert screen.enters[0][0] is payload


def test_manager_switch_to_current_does_not_reenter():
    manager = ScreenManager()
    screen = StubScreen()
    manager.register(ScreenId.SETUP, screen)

    manager.switch_to(ScreenId.SETUP)
    manager.switch_to(ScreenId.SETUP)

    assert len(screen.enters) == 1


class FailingScreen(StubScreen):
    def enter(self, payload=None):
        raise ValueError("bad payload")


def test_manager_switch_rolls_back_previous_screen_when_enter_raises():
    manager = ScreenManager()
    setup = StubScreen()
    failing = FailingScreen()
    manager.register(ScreenId.SETUP, setup)
    manager.register(ScreenId.GAME, failing)
    manager.switch_to(ScreenId.SETUP)

    with pytest.raises(ValueError, match="bad payload"):
        manager.switch_to(ScreenId.GAME, object())

    assert manager.current_screen is setup
    assert manager.current_screen_id is ScreenId.SETUP


def test_manager_switch_rolls_back_to_none_when_first_enter_raises():
    manager = ScreenManager()
    failing = FailingScreen()
    manager.register(ScreenId.SETUP, failing)

    with pytest.raises(ValueError, match="bad payload"):
        manager.switch_to(ScreenId.SETUP, object())

    assert manager.current_screen is None
    assert manager.current_screen_id is None


def test_theme_values():
    theme = Theme()

    assert theme.background == (241, 227, 195)
    assert theme.text == (29, 53, 87)
    assert theme.accent == (239, 160, 11)
    assert theme.disabled == (128, 128, 128)
    assert theme.margin == 24
    assert theme.gap == 16
    assert theme.title_height == 64


def test_theme_get_font_caches_by_size():
    pygame.font.init()
    theme = Theme()

    first = theme.get_font(48)
    assert isinstance(first, pygame.font.Font)
    assert theme.get_font(48) is first
    assert theme.get_font(24) is not first


def test_theme_init_creates_no_font(monkeypatch):
    calls = []
    monkeypatch.setattr(pygame.font, "Font", lambda *args: calls.append(args))

    Theme()

    assert calls == []


def test_abyssal_theme_values():
    theme = AbyssalTheme()

    assert theme.decorated is True
    assert theme.background == (2, 11, 21)
    assert theme.text == (233, 252, 255)
    assert theme.accent == (71, 240, 211)
    assert isinstance(theme, Theme)


def test_app_uses_abyssal_theme():
    app = App()

    assert isinstance(app.theme, AbyssalTheme)


def test_abyssal_theme_paints_gradient_background():
    theme = AbyssalTheme()
    surface = pygame.Surface((320, 240))

    theme.paint_background(surface, (320, 240))

    samples = {
        surface.get_at((0, 0))[:3],
        surface.get_at((160, 120))[:3],
        surface.get_at((319, 239))[:3],
    }
    assert theme.background in samples
    assert len(samples) > 1


def test_abyssal_theme_weighted_fonts_are_cached():
    pygame.font.init()
    theme = AbyssalTheme()

    regular = theme.get_font(24)
    bold = theme.bold_font(24)
    black = theme.black_font(40)

    assert theme.get_font(24) is regular
    assert theme.bold_font(24) is bold
    assert theme.black_font(40) is black
    assert len({id(regular), id(bold), id(black)}) == 3


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_abyssal_setup_layout_keeps_labels_clear_of_fields(player_count):
    layout = compute_layout((1200, 800))
    screen = SetupScreen(AbyssalTheme(), object(), lambda _id: None)
    screen.player_count = player_count

    screen._set_rects(layout)

    metrics = screen._themed_metrics
    for item in metrics["name_layout"]:
        rect = item["rect"]
        label_bottom = item["label_y"] + 16
        assert label_bottom <= rect.top
    for previous, current in zip(
        screen._name_rects, screen._name_rects[1:], strict=False
    ):
        assert previous.bottom < current.top
    assert screen._starting_rect.top > screen._name_rects[-1].bottom
    assert screen._radio_rects[-1].bottom < metrics["tip_rect"].top
    assert metrics["card"].contains(screen._start_rect)


@pytest.mark.parametrize("player_count", [2, 4])
def test_abyssal_setup_draws_without_error(player_count):
    pygame.font.init()
    layout = compute_layout((1200, 800))
    screen = SetupScreen(AbyssalTheme(), object(), lambda _id: None)
    screen.player_count = player_count
    surface = pygame.Surface(layout.window_size)

    screen.draw(surface, layout)

    assert surface.get_at((600, 400))[:3] != AbyssalTheme.background


def test_base_screen_defaults_are_noops():
    theme = Theme()
    assets = object()
    calls = []

    def callback(screen_id):
        calls.append(screen_id)

    screen = Screen(theme, assets, callback)

    assert screen.theme is theme
    assert screen.assets is assets
    assert screen.switch_to is callback
    assert screen.handle_event(pygame.event.Event(pygame.KEYDOWN)) is None
    assert screen.update(0.5) is None
    assert screen.enter(object()) is None
    layout = compute_layout((1200, 800))
    assert screen.layout_changed(layout) is None
    surface = pygame.Surface((1200, 800))
    surface.fill((1, 2, 3))
    assert screen.draw(surface, compute_layout((1200, 800))) is None
    assert surface.get_at((0, 0))[:3] == (1, 2, 3)
    assert calls == []


def test_placeholder_enter_cycles_on_return_only():
    switches = []
    assets = object()
    screen = ResultScreen(Theme(), assets, switches.append)

    assert screen.assets is assets
    screen.enter({"ignored": True})
    assert screen.update(0.25) is None
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    screen.handle_event(pygame.event.Event(pygame.KEYUP, key=pygame.K_RETURN))
    assert switches == []

    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert switches == [ScreenId.SETUP]


@pytest.mark.parametrize(
    ("screen_cls", "title"),
    [
        (SetupScreen, "Setup"),
        (ResultScreen, "Result"),
    ],
)
def test_placeholder_draw_fills_background_and_centres_title(screen_cls, title):
    pygame.font.init()
    theme = Theme()
    screen = screen_cls(theme, object(), lambda _id: None)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface((1200, 800))
    surface.fill((1, 2, 3))

    screen.draw(surface, layout)

    assert surface.get_at((0, 0))[:3] == theme.background
    assert surface.get_at((1199, 799))[:3] == theme.background
    assert surface.get_at((500, 500))[:3] == theme.background
    rect = layout.title_rect
    text_pixels = [
        (x, y)
        for x in range(rect.left, rect.right)
        for y in range(rect.top, rect.bottom)
        if surface.get_at((x, y))[:3] == theme.text
    ]
    assert text_pixels
    assert all(rect.collidepoint(x, y) for x, y in text_pixels)

    expected = pygame.Surface((1200, 800))
    expected.fill(theme.background)
    rendered = theme.get_font(48).render(title, True, theme.text)
    expected.blit(rendered, rendered.get_rect(center=rect.center))
    assert surface.subsurface(rect).get_buffer().raw == expected.subsurface(rect).get_buffer().raw
    if screen_cls is ResultScreen:
        # Placeholder screen: every pixel matches background-plus-title,
        # so everything outside the title is exactly the background.
        assert surface.get_buffer().raw == expected.get_buffer().raw


class RecordingScreen(Screen):
    def __init__(self):
        self.events = []
        self.enters = []
        self.updates = []
        self.draws = []

    def handle_event(self, event):
        self.events.append(event)

    def enter(self, payload=None):
        self.enters.append(payload)

    def update(self, dt):
        self.updates.append(dt)

    def draw(self, surface, layout):
        self.draws.append((surface, layout))


def install_recording_screen(app):
    screen = RecordingScreen()
    manager = ScreenManager()
    manager.register(ScreenId.SETUP, screen)
    manager.switch_to(ScreenId.SETUP)
    screen.enters.clear()
    app.manager = manager
    return screen


def test_app_startup_sets_display_caption_icon_and_setup_screen(monkeypatch):
    created_loaders = []
    icon_calls = []

    class LoaderSpy(AssetLoader):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.icon_surface = None
            created_loaders.append(self)

        def app_icon(self):
            self.icon_surface = super().app_icon()
            return self.icon_surface

    monkeypatch.setattr(app_module, "AssetLoader", LoaderSpy)
    monkeypatch.setattr(pygame.display, "set_icon", icon_calls.append)
    entered = []

    def record_enter(self, payload=None):
        entered.append((self, payload))

    monkeypatch.setattr(SetupScreen, "enter", record_enter)

    app = App()

    assert len(created_loaders) == 1
    loader = created_loaders[0]
    assert icon_calls == [loader.icon_surface]
    assert icon_calls[0].get_size() == (512, 512)
    assert pygame.display.get_caption()[0] == "Latice"
    surface = pygame.display.get_surface()
    assert surface.get_size() == (1200, 800)
    assert surface.get_flags() & pygame.RESIZABLE
    assert app.layout.window_size == (1200, 800)
    assert app.manager.current_screen_id is ScreenId.SETUP
    assert isinstance(app.manager.current_screen, SetupScreen)
    assert entered == [(app.manager.current_screen, None)]
    for screen_id in ScreenId:
        assert app.manager._screens[screen_id].assets is loader


def test_app_step_quit_returns_false_and_skips_screen_and_later_events():
    app = App()
    screen = install_recording_screen(app)
    events = [
        pygame.event.Event(pygame.QUIT),
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN),
    ]

    assert app.step(dt=0.5, events=events) is False

    assert app.running is False
    assert screen.events == []
    assert screen.updates == []
    assert screen.draws == []


def test_app_run_returns_when_quit_is_posted():
    app = App()
    pygame.event.clear()
    pygame.event.post(pygame.event.Event(pygame.QUIT))

    assert app.run() is None

    assert app.running is False
    assert not pygame.display.get_init()


def test_app_step_game_screen_stays_and_result_returns_to_setup():
    app = App(starter=lambda _config: GameStub())

    assert app.step(events=start_setup_events())
    assert app.manager.current_screen_id is ScreenId.GAME
    assert app.step(events=[pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)])
    assert app.manager.current_screen_id is ScreenId.GAME
    app.manager.switch_to(ScreenId.RESULT)
    assert app.step(events=[pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)])
    assert app.manager.current_screen_id is ScreenId.SETUP


def test_app_step_posts_events_to_current_screen():
    app = App(starter=lambda _config: GameStub())
    pygame.event.clear()
    app.step(events=[])
    for event in start_setup_events():
        pygame.event.post(event)

    assert app.step() is True

    assert app.manager.current_screen_id is ScreenId.GAME


def test_app_step_draws_and_updates_result_screen(monkeypatch):
    drawn = []
    updated = []
    for screen_cls in (SetupScreen, GameScreen, ResultScreen):
        original_draw = screen_cls.draw

        def draw(self, surface, layout, screen_cls=screen_cls, original_draw=original_draw):
            drawn.append(screen_cls)
            original_draw(self, surface, layout)

        monkeypatch.setattr(screen_cls, "draw", draw)

    original_update = Screen.update

    def update(self, dt):
        updated.append(type(self))
        return original_update(self, dt)

    monkeypatch.setattr(Screen, "update", update)

    app = App(starter=lambda _config: object())
    app.manager.switch_to(ScreenId.RESULT)

    assert app.step(dt=0.25, events=[]) is True

    assert app.manager.current_screen_id is ScreenId.RESULT
    assert drawn == [ResultScreen]
    assert updated == [ResultScreen]


def test_app_resize_updates_display_and_next_draw_layout(monkeypatch):
    app = App()
    handled = []
    drawn_layouts = []
    original_handle = SetupScreen.handle_event
    original_draw = SetupScreen.draw

    def handle_event(self, event):
        handled.append(event)
        return original_handle(self, event)

    def draw(self, surface, layout):
        drawn_layouts.append(layout)
        return original_draw(self, surface, layout)

    monkeypatch.setattr(SetupScreen, "handle_event", handle_event)
    monkeypatch.setattr(SetupScreen, "draw", draw)
    event = pygame.event.Event(
        pygame.VIDEORESIZE, {"size": (900, 700), "w": 900, "h": 700}
    )

    assert app.step(events=[event]) is True

    assert pygame.display.get_surface().get_size() == (900, 700)
    assert app.layout.window_size == (900, 700)
    assert drawn_layouts == [app.layout]
    assert handled == []


def test_app_sub_minimum_resize_clamps_to_minimum_window_size():
    app = App()
    event = pygame.event.Event(
        pygame.VIDEORESIZE, {"size": (700, 500), "w": 700, "h": 500}
    )

    assert app.step(events=[event]) is True

    assert pygame.display.get_surface().get_size() == (800, 600)
    assert app.layout.window_size == (800, 600)
    assert app.layout == compute_layout((800, 600))


@pytest.mark.parametrize(
    ("requested", "enforced"),
    [((700, 700), (800, 700)), ((900, 500), (900, 600))],
)
def test_app_resize_clamps_each_dimension_independently(requested, enforced):
    app = App()
    event = pygame.event.Event(
        pygame.VIDEORESIZE,
        {"size": requested, "w": requested[0], "h": requested[1]},
    )

    assert app.step(events=[event]) is True

    assert pygame.display.get_surface().get_size() == enforced
    assert app.layout.window_size == enforced
    assert app.layout == compute_layout(enforced)


def test_app_step_flips_display_after_drawing_once(monkeypatch):
    app = App()
    flips = []
    original_flip = pygame.display.flip

    def record_flip():
        flips.append(app.manager.current_screen_id)
        original_flip()

    monkeypatch.setattr(pygame.display, "flip", record_flip)
    assert app.step(events=[]) is True
    assert flips == [ScreenId.SETUP]
    flips.clear()
    assert app.step(events=[pygame.event.Event(pygame.QUIT)]) is False
    assert flips == []


class LayoutRecordingScreen(RecordingScreen):
    def __init__(self):
        super().__init__()
        self.layout_changes = []

    def layout_changed(self, layout):
        self.layout_changes.append(layout)


class SwitchOnEventScreen(LayoutRecordingScreen):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager

    def handle_event(self, event):
        super().handle_event(event)
        self.manager.switch_to(ScreenId.GAME)


def test_app_step_dispatches_later_batch_events_to_captured_screen():
    app = App()
    manager = ScreenManager()
    old_screen = SwitchOnEventScreen(manager)
    new_screen = RecordingScreen()
    manager.register(ScreenId.SETUP, old_screen)
    manager.register(ScreenId.GAME, new_screen)
    manager.switch_to(ScreenId.SETUP)
    app.manager = manager
    first = keydown(pygame.K_a)
    second = keydown(pygame.K_b)

    assert app.step(events=[first, second]) is True

    assert manager.current_screen is new_screen
    assert old_screen.events == [first, second]
    assert new_screen.events == []


def test_app_step_switch_then_resize_notifies_captured_screen():
    app = App()
    manager = ScreenManager()
    old_screen = SwitchOnEventScreen(manager)
    new_screen = LayoutRecordingScreen()
    manager.register(ScreenId.SETUP, old_screen)
    manager.register(ScreenId.GAME, new_screen)
    manager.switch_to(ScreenId.SETUP)
    app.manager = manager
    switch_event = keydown(pygame.K_a)
    resize = pygame.event.Event(
        pygame.VIDEORESIZE, {"size": (900, 700), "w": 900, "h": 700}
    )
    click_event = pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1, pos=(100, 100)
    )

    assert app.step(events=[switch_event, resize, click_event]) is True

    assert app.layout.window_size == (900, 700)
    assert manager.current_screen is new_screen
    assert old_screen.events == [switch_event, click_event]
    assert old_screen.layout_changes == [app.layout]
    assert new_screen.events == []
    assert new_screen.layout_changes == []


def test_app_step_resize_then_clicks_in_same_batch_use_new_layout():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    place_calls = spy_place_tile(game)
    _screen, theme, _assets, _switches = make_render_screen()
    app = App(starter=lambda _config: game)
    app.manager.switch_to(ScreenId.GAME, game)
    new_layout = compute_layout((1600, 1000))
    slot = rack_slots(new_layout, theme.gap)[0]
    cell = cell_rect(new_layout, 4, 4)
    resize = pygame.event.Event(
        pygame.VIDEORESIZE,
        {"size": (1600, 1000), "w": 1600, "h": 1000},
    )
    events = [
        resize,
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=slot.center
        ),
        pygame.event.Event(
            pygame.MOUSEBUTTONUP, button=1, pos=slot.center
        ),
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=cell.center
        ),
    ]

    assert app.step(events=events) is True

    assert place_calls == [(0, (4, 4), None)]
    assert game.board.tile_at((4, 4)) == tile
    assert game.current_player.rack == []
    assert app.manager.current_screen.selected_index is None


def test_app_step_resize_notifies_active_screen_layout_changed():
    app = App()
    changes = []
    screen = app.manager.current_screen

    def record(layout):
        changes.append(layout)

    screen.layout_changed = record
    event = pygame.event.Event(
        pygame.VIDEORESIZE, {"size": (900, 700), "w": 900, "h": 700}
    )

    assert app.step(events=[event]) is True

    assert changes == [app.layout]
    assert app.layout.window_size == (900, 700)


def test_app_default_factory_starts_real_game():
    app = App()

    assert app.step(events=start_setup_events()) is True

    assert app.manager.current_screen_id is ScreenId.GAME
    game = app.manager.current_screen.game
    assert isinstance(game, Game)
    assert [player.name for player in game.players] == ["Player 1", "Player 2"]


def test_main_returns_without_running_under_dummy_driver(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    calls = []

    class FakeApp:
        def __init__(self, starter=None, seed=None):
            calls.append(("init", starter, seed))

        def run(self):
            calls.append("run")

    monkeypatch.setattr(app_module, "App", FakeApp)

    assert main() is None
    assert calls == [("init", None, None)]


def test_main_runs_app_without_dummy_driver(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "x11")
    calls = []

    class FakeApp:
        def __init__(self, starter=None, seed=None):
            calls.append(("init", starter, seed))

        def run(self):
            calls.append("run")

    monkeypatch.setattr(app_module, "App", FakeApp)

    assert main() is None
    assert calls == [("init", None, None), "run"]


def default_config(**overrides):
    values = {
        "names": ("Player 1", "Player 2"),
        "starting_player_index": 0,
        "seed": None,
        "board": SetupBoard.STANDARD,
        "timed": SetupTimer.NONE,
        "match": SetupMatch.SINGLE,
    }
    values.update(overrides)
    return SetupConfig(**values)


def make_setup_screen(starter=None, seed=None):
    switches = []
    screen = SetupScreen(
        Theme(),
        object(),
        lambda screen_id, payload=None: switches.append((screen_id, payload)),
        starter=starter,
        seed=seed,
    )
    return screen, switches


def press(screen, key, mod=0):
    screen.handle_event(
        pygame.event.Event(pygame.KEYDOWN, {"key": key, "mod": mod})
    )


def type_text(screen, text):
    screen.handle_event(pygame.event.Event(pygame.TEXTINPUT, text=text))


def click(screen, pos, button=1):
    screen.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=button, pos=pos)
    )


def click_center(screen, rect, button=1):
    click(screen, rect.center, button=button)


def draw_screen(screen, size=(1200, 800)):
    pygame.font.init()
    layout = compute_layout(size)
    surface = pygame.Surface(size)
    screen.draw(surface, layout)
    return surface, layout


def test_setup_entry_defaults_and_reset_on_enter():
    screen, _ = make_setup_screen()

    assert screen.player_count == 2
    assert (screen.name_1, screen.name_2, screen.name_3, screen.name_4) == (
        "Player 1",
        "Player 2",
        "Player 3",
        "Player 4",
    )
    assert screen.starting_player_index == 0
    assert screen.board is SetupBoard.STANDARD
    assert screen.timed is SetupTimer.NONE
    assert screen.match is SetupMatch.SINGLE
    assert screen.hint_message == screen._build_hint()
    assert screen.error_message is None
    assert screen.focused_control == "name_1"

    screen.player_count = 4
    screen.name_1 = "Alice"
    screen.name_4 = ""
    screen.starting_player_index = 3
    screen.board = SetupBoard.SPIKE
    screen.timed = SetupTimer.BLITZ
    screen.match = SetupMatch.CHAMPIONSHIP
    screen.hint_message = "old hint"
    screen.error_message = "bad"
    screen.focused_control = "start"

    screen.enter()

    assert screen.player_count == 2
    assert (screen.name_1, screen.name_2, screen.name_3, screen.name_4) == (
        "Player 1",
        "Player 2",
        "Player 3",
        "Player 4",
    )
    assert screen.starting_player_index == 0
    assert screen.board is SetupBoard.STANDARD
    assert screen.timed is SetupTimer.NONE
    assert screen.match is SetupMatch.SINGLE
    assert screen.hint_message == screen._build_hint()
    assert screen.error_message is None
    assert screen.focused_control == "name_1"


def test_setup_enter_preserves_last_drawn_rects():
    screen, _ = make_setup_screen()
    draw_screen(screen, (800, 600))
    start_rect = screen._start_rect.copy()
    radio_rects = [rect.copy() for rect in screen._radio_rects]

    screen.enter()

    assert start_rect == pygame.Rect(24, 542, 160, 34)
    assert screen._start_rect == start_rect
    assert screen._radio_rects == radio_rects


def test_game_screen_stores_payload_and_defaults_to_none():
    screen = GameScreen(Theme(), object(), lambda _id: None)

    assert screen.game is None

    payload = GameStub()
    screen.enter(payload)
    assert screen.game is payload

    screen.enter()
    assert screen.game is None


def make_invalid_payload(case):
    stub = GameStub()
    if case == "missing-board":
        del stub.board
    elif case == "board-missing-can-place":
        stub.board = SimpleNamespace(
            tile_at=lambda pos: None,
            is_sun_square=lambda pos: False,
            is_moon_square=lambda pos: False,
            can_shift=lambda source, dest: False,
        )
    elif case == "board-missing-can-shift":
        stub.board = SimpleNamespace(
            tile_at=lambda pos: None,
            is_sun_square=lambda pos: False,
            is_moon_square=lambda pos: False,
            can_place=lambda tile, pos: False,
        )
    elif case == "player-missing-attr":
        stub.players = [
            SimpleNamespace(name="Bob", pool=[], rack=[], sunstones=0)
        ]
    elif case == "current-player-missing-name":
        stub.current_player = SimpleNamespace(
            pool=[], rack=[], sunstones=0, halfstones=0
        )
    elif case == "outcome-missing-winner":
        stub.game_over = True
        stub.outcome = SimpleNamespace()
    elif case == "outcome-winner-not-player":
        stub.game_over = True
        stub.outcome = SimpleNamespace(winner=object())
    elif case == "outcome-missing-reason":
        stub.game_over = True
        stub.outcome = SimpleNamespace(winner=make_player("Alice"))
    elif case == "outcome-reason-missing-name":
        stub.game_over = True
        stub.outcome = SimpleNamespace(winner=None, reason=object())
    elif case == "outcome-reason-unknown-name":
        stub.game_over = True
        stub.outcome = SimpleNamespace(
            winner=None, reason=SimpleNamespace(name="UNKNOWN")
        )
    elif case == "outcome-immediate-win-without-winner":
        stub.game_over = True
        stub.outcome = SimpleNamespace(
            winner=None, reason=SimpleNamespace(name="IMMEDIATE_WIN")
        )
    elif case == "missing-place-tile":
        stub.place_tile = None
    elif case == "missing-is-next-move-free":
        del stub.is_next_move_free
    elif case == "missing-end-turn":
        stub.end_turn = None
    elif case == "missing-exchange-tiles":
        stub.exchange_tiles = None
    elif case == "missing-available-payments":
        stub.available_payments = None
    elif case == "missing-play-wind-tile":
        stub.play_wind_tile = None
    elif case == "missing-buy-back-wind":
        stub.buy_back_wind = None
    elif case == "missing-can-buy-back-wind":
        stub.can_buy_back_wind = None
    elif case in ("missing-undo", "non-callable-undo"):
        stub.undo = None
    elif case in ("missing-resign", "non-callable-resign"):
        stub.resign = None
    elif case == "missing-can-undo":
        del stub.can_undo
    elif case == "can-undo-not-bool":
        stub.can_undo = "yes"
    elif case == "missing-wind-buyback-cost":
        del stub.wind_buyback_cost
    elif case == "wind-buyback-cost-not-int":
        stub.wind_buyback_cost = "3"
    elif case == "wind-buyback-cost-bool":
        stub.wind_buyback_cost = True
    elif case == "missing-free-moves-remaining":
        del stub.free_moves_remaining
    elif case == "free-moves-remaining-not-int":
        stub.free_moves_remaining = "1"
    elif case == "free-moves-remaining-bool":
        stub.free_moves_remaining = True
    elif case == "game-over-not-bool":
        stub.game_over = "no"
    elif case == "players-not-iterable":
        stub.players = 5
    elif case == "players-generator":
        stub.players = (make_player(name) for name in ("Alice", "Bob"))
    else:
        raise AssertionError(case)
    return stub


@pytest.mark.parametrize(
    "case",
    [
        "missing-board",
        "board-missing-can-place",
        "board-missing-can-shift",
        "player-missing-attr",
        "current-player-missing-name",
        "outcome-missing-winner",
        "outcome-winner-not-player",
        "outcome-missing-reason",
        "outcome-reason-missing-name",
        "outcome-reason-unknown-name",
        "outcome-immediate-win-without-winner",
        "missing-place-tile",
        "missing-is-next-move-free",
        "missing-end-turn",
        "missing-exchange-tiles",
        "missing-available-payments",
        "missing-play-wind-tile",
        "missing-buy-back-wind",
        "missing-can-buy-back-wind",
        "missing-undo",
        "non-callable-undo",
        "missing-resign",
        "non-callable-resign",
        "missing-can-undo",
        "can-undo-not-bool",
        "missing-wind-buyback-cost",
        "wind-buyback-cost-not-int",
        "wind-buyback-cost-bool",
        "missing-free-moves-remaining",
        "free-moves-remaining-not-int",
        "free-moves-remaining-bool",
        "game-over-not-bool",
        "players-not-iterable",
        "players-generator",
    ],
)
def test_game_screen_enter_rejects_invalid_payload_at_entry(case):
    screen, _theme, _assets, _switches = make_render_screen()
    invalid = make_invalid_payload(case)

    with pytest.raises(TypeError):
        screen.enter(invalid)

    assert screen.game is None
    surface = pygame.Surface((1200, 800))
    assert screen.draw(surface, compute_layout((1200, 800))) is None


def test_game_screen_enter_rejects_generator_players_without_consuming():
    screen, _theme, _assets, _switches = make_render_screen()
    stub = GameStub()
    consumed = []

    def players():
        for name in ("Alice", "Bob"):
            consumed.append(name)
            yield make_player(name)

    stub.players = players()

    with pytest.raises(TypeError, match="players"):
        screen.enter(stub)

    assert consumed == []
    assert screen.game is None


def test_setup_count_buttons_click_sets_count_and_focuses_group():
    screen, _ = make_setup_screen()

    click_center(screen, screen._count_button_rects[2])
    assert screen.player_count == 4
    assert screen.focused_control == "count"

    click_center(screen, screen._count_button_rects[1])
    assert screen.player_count == 3
    assert screen.focused_control == "count"

    click_center(screen, screen._count_button_rects[0])
    assert screen.player_count == 2
    assert screen.focused_control == "count"


def test_setup_count_group_keys_change_count_and_numbers_type_in_name_field():
    screen, _ = make_setup_screen()
    screen.focused_control = "count"

    press(screen, pygame.K_RIGHT)
    assert screen.player_count == 3
    press(screen, pygame.K_RIGHT)
    assert screen.player_count == 4
    press(screen, pygame.K_RIGHT)
    assert screen.player_count == 2
    press(screen, pygame.K_LEFT)
    assert screen.player_count == 4
    press(screen, pygame.K_LEFT)
    assert screen.player_count == 3

    press(screen, pygame.K_2)
    assert screen.player_count == 2
    press(screen, pygame.K_3)
    assert screen.player_count == 3
    press(screen, pygame.K_4)
    assert screen.player_count == 4

    screen.focused_control = "name_1"
    type_text(screen, "2")
    type_text(screen, "3")
    assert screen.player_count == 4
    assert screen.name_1 == "Player 123"


def test_setup_count_changes_reset_new_slots_and_invalid_starting_index():
    screen, _ = make_setup_screen()
    click_center(screen, screen._count_button_rects[2])
    screen.name_3 = "Cara"
    screen.name_4 = "Dana"

    click_center(screen, screen._count_button_rects[0])
    assert screen.name_3 == "Cara"
    click_center(screen, screen._count_button_rects[1])
    assert screen.name_3 == "Player 3"
    assert screen.name_4 == "Dana"
    click_center(screen, screen._count_button_rects[2])
    assert screen.name_4 == "Player 4"

    screen.starting_player_index = 2
    click_center(screen, screen._count_button_rects[1])
    assert screen.starting_player_index == 2
    click_center(screen, screen._count_button_rects[0])
    assert screen.starting_player_index == 0

    screen.starting_player_index = 1
    click_center(screen, screen._count_button_rects[1])
    assert screen.starting_player_index == 1
    click_center(screen, screen._count_button_rects[0])
    assert screen.starting_player_index == 1


def test_setup_name_field_click_focus_typing_space_backspace_and_long_text():
    screen, _ = make_setup_screen()

    click_center(screen, screen._name_rects[1])
    assert screen.focused_control == "name_2"

    press(screen, pygame.K_BACKSPACE)
    assert screen.name_2 == "Player "
    type_text(screen, "A")
    assert screen.name_2 == "Player A"
    type_text(screen, " ")
    assert screen.name_2 == "Player A "
    type_text(screen, "b")
    assert screen.name_2 == "Player A b"
    press(screen, pygame.K_BACKSPACE)
    assert screen.name_2 == "Player A "

    screen.focused_control = "name_1"
    long_name = "X" * 120
    type_text(screen, long_name)
    assert screen.name_1 == "Player 1" + "X" * 32


def test_setup_text_input_multichar_ime_truncates_to_remaining_allowance():
    screen, _ = make_setup_screen()
    screen.name_1 = "X" * 38

    type_text(screen, "ab玩家")
    assert screen.name_1 == "X" * 38 + "ab"
    type_text(screen, "Z")
    assert screen.name_1 == "X" * 38 + "ab"

    screen.name_1 = ""
    type_text(screen, "玩家")
    assert screen.name_1 == "玩家"


def test_setup_text_input_filters_non_printable_and_ignores_non_name_focus():
    screen, _ = make_setup_screen()
    screen.name_1 = ""

    type_text(screen, "a\nb\tc")
    assert screen.name_1 == "abc"

    screen.focused_control = "count"
    type_text(screen, "ignored")
    assert screen.name_1 == "abc"

    screen.focused_control = "start"
    type_text(screen, "ignored")
    assert screen.name_1 == "abc"


def test_setup_text_input_enables_and_disables_keyboard_text_mode(monkeypatch):
    started = []
    stopped = []
    monkeypatch.setattr(
        pygame.key, "start_text_input", lambda: started.append(True)
    )
    monkeypatch.setattr(
        pygame.key, "stop_text_input", lambda: stopped.append(True)
    )
    screen, _ = make_setup_screen()
    assert started == [True]
    assert stopped == []

    started.clear()
    press(screen, pygame.K_TAB)
    assert screen.focused_control == "kind_1"
    assert started == []
    assert stopped == [True]
    started.clear()
    stopped.clear()
    press(screen, pygame.K_TAB)
    assert screen.focused_control == "name_2"
    assert started == [True]
    assert stopped == []

    click_center(screen, screen._count_button_rects[0])
    assert screen.focused_control == "count"
    assert stopped == [True]
    started.clear()
    stopped.clear()

    click_center(screen, screen._name_rects[1])
    assert screen.focused_control == "name_2"
    assert started == [True]
    assert stopped == []

    press(screen, pygame.K_TAB)
    press(screen, pygame.K_TAB)
    press(screen, pygame.K_TAB)
    press(screen, pygame.K_TAB)
    assert screen.focused_control == "board"
    press(screen, pygame.K_TAB)
    press(screen, pygame.K_TAB)
    press(screen, pygame.K_TAB)
    assert screen.focused_control == "start"
    assert stopped == [True]

    screen.enter()
    assert screen.focused_control == "name_1"
    assert started[-1] is True


def test_setup_switching_to_game_stops_text_input(monkeypatch):
    started = []
    stopped = []
    monkeypatch.setattr(
        pygame.key, "start_text_input", lambda: started.append(True)
    )
    monkeypatch.setattr(
        pygame.key, "stop_text_input", lambda: stopped.append(True)
    )
    screen, _ = make_setup_screen(starter=lambda _config: GameStub())

    screen.focused_control = "start"
    press(screen, pygame.K_RETURN)

    assert started
    assert stopped == [True]


def test_setup_failed_start_keeps_text_input_active_after_rollback(monkeypatch):
    started = []
    stopped = []
    monkeypatch.setattr(
        pygame.key, "start_text_input", lambda: started.append(True)
    )
    monkeypatch.setattr(
        pygame.key, "stop_text_input", lambda: stopped.append(True)
    )
    manager = ScreenManager()
    theme = Theme()
    assets = AssetLoader()
    setup = SetupScreen(
        theme,
        assets,
        manager.switch_to,
        starter=lambda _config: object(),
    )
    manager.register(ScreenId.SETUP, setup)
    manager.register(ScreenId.GAME, GameScreen(theme, assets, manager.switch_to))
    manager.switch_to(ScreenId.SETUP)
    setup._set_rects(compute_layout((1200, 800)))

    assert setup.focused_control == "name_1"
    assert setup._text_input_active is True

    with pytest.raises(TypeError):
        click_center(setup, setup._start_rect)

    assert manager.current_screen_id is ScreenId.SETUP
    assert manager.current_screen is setup
    assert setup.focused_control == "name_1"
    assert setup._text_input_active is True
    assert stopped == []
    assert started


def test_setup_validation_rejects_directly_assigned_over_length_name():
    calls = []

    def starter(config):
        calls.append(config)
        return object()

    screen, _switches = make_setup_screen(starter=starter)
    screen.name_1 = "X" * 41
    screen.focused_control = "start"

    press(screen, pygame.K_RETURN)

    assert screen.error_message == "Player 1 name must be at most 40 characters."
    assert calls == []

    screen.name_1 = " " + "X" * 40 + " "
    press(screen, pygame.K_RETURN)

    assert screen.error_message is None
    assert calls == [default_config(names=("X" * 40, "Player 2"))]


def test_blit_text_clips_render_to_longest_fitting_prefix():
    class RecordingFont:
        def __init__(self):
            self.size_calls = []
            self.rendered = []

        def size(self, text):
            self.size_calls.append(text)
            return (len(text) * 10, 20)

        def render(self, text, antialias, color):
            self.rendered.append(text)
            surface = pygame.Surface(
                (max(1, len(text) * 10), 20), pygame.SRCALPHA
            )
            surface.fill((*color, 255))
            return surface

    surface = pygame.Surface((300, 100))
    font = RecordingFont()
    rect = pygame.Rect(10, 10, 54, 24)

    Screen._blit_text(surface, font, "X" * 10000, (255, 255, 255), rect)

    assert font.rendered == ["XXXXX"]
    assert surface.get_at((rect.x + 4, rect.centery))[:3] == (255, 255, 255)
    assert surface.get_at((rect.right - 1, rect.centery))[:3] == (
        255,
        255,
        255,
    )


def test_setup_starting_control_click_and_arrow_keys_wrap():
    screen, _ = make_setup_screen()

    click_center(screen, screen._radio_rects[1])
    assert screen.starting_player_index == 1
    assert screen.focused_control == "starting"

    press(screen, pygame.K_RIGHT)
    assert screen.starting_player_index == 0
    press(screen, pygame.K_LEFT)
    assert screen.starting_player_index == 1
    press(screen, pygame.K_UP)
    assert screen.starting_player_index == 0
    press(screen, pygame.K_DOWN)
    assert screen.starting_player_index == 1
    press(screen, pygame.K_LEFT)
    assert screen.starting_player_index == 0

    screen.focused_control = "name_1"
    click(screen, (screen._radio_rects[-1].centerx, screen._radio_rects[-1].bottom + 18))
    assert screen.starting_player_index == 0
    assert screen.focused_control == "name_1"

    click_center(screen, screen._count_button_rects[2])
    click_center(screen, screen._radio_rects[3])
    assert screen.starting_player_index == 3
    assert screen.focused_control == "starting"

    click_center(screen, screen._count_button_rects[1])
    assert screen.starting_player_index == 0


def test_setup_radio_labels_strip_names_and_fallback_to_player_slot():
    screen, _ = make_setup_screen()
    screen.player_count = 4
    screen.name_1 = " Alice "
    screen.name_2 = "   "
    screen.name_3 = " Bob "
    screen.name_4 = ""

    actual_surface, _ = draw_screen(screen)
    theme = screen.theme
    # Independently rendered expected labels: stripped names, falling back
    # to "Player <slot>" for blank names; first entry is the selected
    # (accent) starting player by default.
    expected_labels = ["Alice", "Player 2", "Bob", "Player 4"]
    font = theme.get_font(24)
    for index, (rect, label_text) in enumerate(
        zip(screen._radio_rects, expected_labels)
    ):
        expected_row = pygame.Surface(rect.size)
        expected_row.fill(theme.background)
        marker = pygame.Rect(3, 3, 14, 14)
        selected = index == 0
        color = theme.accent if selected else theme.text
        pygame.draw.rect(
            expected_row, color, marker, width=0 if selected else 2
        )
        label = font.render(label_text, True, color)
        expected_row.blit(
            label, (28, rect.height // 2 - label.get_height() // 2)
        )
        assert pygame.image.tobytes(
            actual_surface.subsurface(rect), "RGB"
        ) == pygame.image.tobytes(expected_row, "RGB")


def test_setup_mouse_hit_testing_follows_last_drawn_layout():
    game = object()
    calls = []

    def starter(config):
        calls.append(config)
        return game

    screen, switches = make_setup_screen(starter=starter)
    draw_screen(screen, (800, 600))

    assert screen._start_rect == pygame.Rect(24, 542, 160, 34)
    click_center(screen, screen._start_rect)

    config = default_config()
    assert calls == [config]
    assert len(switches) == 1
    screen_id, payload = switches[0]
    assert screen_id is ScreenId.GAME
    assert isinstance(payload, GameStartPayload)
    assert payload.game is game
    assert payload.starter is starter
    assert payload.snapshot == SetupSnapshot(("Player 1", "Player 2"), 0, config)
    assert payload.series is None


def test_setup_draws_four_players_at_800_by_600():
    screen, _ = make_setup_screen()
    screen.player_count = 4

    surface, layout = draw_screen(screen, (800, 600))

    assert surface.get_size() == (800, 600)
    assert len(screen._name_rects) == 4
    assert screen._name_rects[-1].bottom == 234
    assert screen._radio_rects[-1].bottom == 323
    assert screen._error_rect.top == 516
    assert screen._error_rect.bottom == 536
    assert screen._start_rect == pygame.Rect(24, 542, 160, 34)
    assert screen._start_rect.bottom <= layout.content_rect.bottom


def test_setup_focus_navigation_and_advancement():
    screen, _ = make_setup_screen()
    assert screen.focused_control == "name_1"

    press(screen, pygame.K_TAB)
    assert screen.focused_control == "kind_1"
    press(screen, pygame.K_TAB)
    assert screen.focused_control == "name_2"
    press(screen, pygame.K_TAB)
    assert screen.focused_control == "kind_2"
    press(screen, pygame.K_TAB)
    assert screen.focused_control == "starting"
    press(screen, pygame.K_TAB)
    assert screen.focused_control == "difficulty"
    press(screen, pygame.K_TAB)
    assert screen.focused_control == "board"
    press(screen, pygame.K_TAB)
    assert screen.focused_control == "timed"
    press(screen, pygame.K_TAB)
    assert screen.focused_control == "match"
    press(screen, pygame.K_TAB)
    assert screen.focused_control == "start"
    press(screen, pygame.K_TAB)
    assert screen.focused_control == "count"
    press(screen, pygame.K_TAB)
    assert screen.focused_control == "name_1"

    press(screen, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    assert screen.focused_control == "count"
    press(screen, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    assert screen.focused_control == "start"
    press(screen, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    assert screen.focused_control == "match"
    press(screen, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    assert screen.focused_control == "timed"
    press(screen, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    assert screen.focused_control == "board"
    press(screen, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    assert screen.focused_control == "difficulty"
    press(screen, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    assert screen.focused_control == "starting"
    press(screen, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    assert screen.focused_control == "kind_2"
    press(screen, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    assert screen.focused_control == "name_2"
    press(screen, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    assert screen.focused_control == "kind_1"
    press(screen, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    assert screen.focused_control == "name_1"

    press(screen, pygame.K_LEFT)
    assert screen.focused_control == "count"
    screen.focused_control = "name_1"
    press(screen, pygame.K_RIGHT)
    assert screen.focused_control == "kind_1"
    screen.focused_control = "name_2"
    press(screen, pygame.K_RIGHT)
    assert screen.focused_control == "kind_2"
    screen.focused_control = "name_2"
    press(screen, pygame.K_LEFT)
    assert screen.focused_control == "kind_1"
    screen.focused_control = "name_1"
    press(screen, pygame.K_LEFT)
    assert screen.focused_control == "count"

    screen.focused_control = "count"
    press(screen, pygame.K_RETURN)
    assert screen.focused_control == "name_1"
    screen.focused_control = "count"
    press(screen, pygame.K_SPACE)
    assert screen.focused_control == "name_1"
    press(screen, pygame.K_RETURN)
    assert screen.focused_control == "kind_1"
    press(screen, pygame.K_RETURN)
    assert screen.focused_control == "name_2"
    press(screen, pygame.K_RETURN)
    assert screen.focused_control == "kind_2"
    press(screen, pygame.K_SPACE)
    assert screen.focused_control == "starting"
    press(screen, pygame.K_RETURN)
    assert screen.focused_control == "difficulty"
    press(screen, pygame.K_SPACE)
    assert screen.focused_control == "board"
    press(screen, pygame.K_RETURN)
    assert screen.focused_control == "timed"
    press(screen, pygame.K_SPACE)
    assert screen.focused_control == "match"
    press(screen, pygame.K_RETURN)
    assert screen.focused_control == "start"
    screen.focused_control = "starting"
    press(screen, pygame.K_RETURN)
    assert screen.focused_control == "difficulty"


def test_setup_validation_reports_first_error_in_order():
    calls = []

    def starter(config):
        calls.append(config)
        return object()

    screen, switches = make_setup_screen(starter=starter, seed=7)

    def attempt():
        screen.focused_control = "start"
        press(screen, pygame.K_RETURN)

    screen.player_count = 5
    screen.name_1 = ""
    screen.starting_player_index = 9
    attempt()
    assert screen.error_message == "Player count must be 2, 3, or 4."

    screen.player_count = True
    attempt()
    assert screen.error_message == "Player count must be 2, 3, or 4."

    screen.player_count = 3
    screen.name_1 = "Alice"
    screen.name_2 = "  "
    screen.name_3 = "Alice"
    screen.starting_player_index = 9
    attempt()
    assert screen.error_message == "Player 2 name must not be empty."

    screen.player_count = 3
    screen.name_1 = "Alice"
    screen.name_2 = "Bob"
    screen.name_3 = "Alice"
    screen.starting_player_index = 0
    attempt()
    assert screen.error_message == "Player 3 name duplicates Player 1."

    screen.player_count = 2
    screen.name_1 = "Alice"
    screen.name_2 = " Alice "
    attempt()
    assert screen.error_message == "Player 2 name duplicates Player 1."

    screen.name_2 = "alice"
    screen.starting_player_index = 2
    attempt()
    assert screen.error_message == "Select a starting player."

    screen.starting_player_index = None
    attempt()
    assert screen.error_message == "Select a starting player."

    screen.starting_player_index = True
    attempt()
    assert screen.error_message == "Select a starting player."

    assert calls == []
    assert switches == []


def test_setup_validation_runs_only_on_start_and_edits_clear_error():
    screen, _ = make_setup_screen(starter=lambda _config: object())
    screen.name_1 = ""
    assert screen.error_message is None

    screen.focused_control = "start"
    press(screen, pygame.K_RETURN)
    assert screen.error_message == "Player 1 name must not be empty."

    screen.focused_control = "name_1"
    type_text(screen, "a")
    assert screen.error_message is None
    assert screen.name_1 == "a"

    screen.name_1 = ""
    screen.focused_control = "start"
    press(screen, pygame.K_RETURN)
    assert screen.error_message == "Player 1 name must not be empty."
    screen.focused_control = "name_1"
    press(screen, pygame.K_BACKSPACE)
    assert screen.error_message is None
    assert screen.name_1 == ""

    screen.name_1 = "A"
    screen.name_2 = "   "
    screen.focused_control = "start"
    press(screen, pygame.K_RETURN)
    assert screen.error_message == "Player 2 name must not be empty."

    click_center(screen, screen._count_button_rects[0])
    assert screen.error_message == "Player 2 name must not be empty."
    click_center(screen, screen._count_button_rects[1])
    assert screen.error_message is None

    screen.name_2 = "B"
    screen.starting_player_index = 5
    screen.focused_control = "start"
    press(screen, pygame.K_RETURN)
    assert screen.error_message == "Select a starting player."

    click_center(screen, screen._radio_rects[0])
    assert screen.starting_player_index == 0
    assert screen.error_message is None


def test_setup_missing_starter_raises_only_on_valid_start():
    screen, _ = make_setup_screen()
    screen.name_1 = ""
    screen.focused_control = "start"
    press(screen, pygame.K_RETURN)
    assert screen.error_message == "Player 1 name must not be empty."

    screen.name_1 = " Alice "
    screen.name_2 = " Bob "
    screen.focused_control = "start"
    with pytest.raises(RuntimeError, match="no starter is configured"):
        press(screen, pygame.K_RETURN)
    assert screen.error_message is None


def test_setup_valid_start_calls_starter_and_switches_with_payload():
    game = object()
    calls = []

    def starter(config):
        calls.append(config)
        return game

    screen, switches = make_setup_screen(starter=starter, seed=42)
    screen.name_1 = " Alice "
    screen.name_2 = " Bob "
    screen.starting_player_index = 1
    screen.focused_control = "start"

    press(screen, pygame.K_RETURN)

    config = default_config(
        names=("Alice", "Bob"), starting_player_index=1, seed=42
    )
    assert calls == [config]
    assert len(switches) == 1
    screen_id, payload = switches[0]
    assert screen_id is ScreenId.GAME
    assert isinstance(payload, GameStartPayload)
    assert payload.game is game
    assert payload.starter is starter
    assert payload.snapshot == SetupSnapshot(("Alice", "Bob"), 1, config)
    assert payload.series is None
    assert screen.error_message is None


def test_setup_start_button_click_and_space_attempt_to_start():
    calls = []

    def starter(config):
        calls.append(config)
        return object()

    screen, switches = make_setup_screen(starter=starter, seed=3)
    screen.focused_control = "start"
    press(screen, pygame.K_SPACE)
    assert len(calls) == 1
    assert switches[0][0] is ScreenId.GAME

    screen.enter()
    calls.clear()
    switches.clear()
    click_center(screen, screen._start_rect)
    assert len(calls) == 1
    assert switches[0][0] is ScreenId.GAME


def test_app_start_flow_passes_starter_seed_and_sets_game_screen():
    game = GameStub()
    calls = []

    def starter(config):
        calls.append(config)
        return game

    app = App(starter=starter, seed=42)

    assert app.step(events=start_setup_events()) is True

    assert calls == [default_config(seed=42)]
    assert app.manager.current_screen_id is ScreenId.GAME
    assert app.manager.current_screen.game is game


def test_app_returning_to_setup_from_result_resets_form():
    app = App()
    setup = app.manager.current_screen
    setup.player_count = 4
    setup.name_1 = "Alice"
    setup.name_4 = ""
    setup.starting_player_index = 3
    setup.error_message = "bad"
    setup.focused_control = "start"
    app.manager.switch_to(ScreenId.RESULT)

    assert app.step(
        events=[pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)]
    ) is True

    assert app.manager.current_screen_id is ScreenId.SETUP
    assert setup.player_count == 2
    assert (setup.name_1, setup.name_2, setup.name_3, setup.name_4) == (
        "Player 1",
        "Player 2",
        "Player 3",
        "Player 4",
    )
    assert setup.starting_player_index == 0
    assert setup.error_message is None
    assert setup.focused_control == "name_1"


def test_main_passes_starter_and_seed_to_app(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    seen = []

    class FakeApp:
        def __init__(self, starter=None, seed=None):
            seen.append((starter, seed))

        def run(self):
            pass

    monkeypatch.setattr(app_module, "App", FakeApp)
    starter = object()

    assert main(starter=starter, seed=42) is None
    assert seen == [(starter, 42)]


def test_create_game_with_seed_42_deals_identical_games():
    from latice.board import BOARD_SIZE
    from latice.game_factory import create_game

    names = ["Alice", "Bob", "Cara"]
    first = create_game(names, 1, seed=42)
    second = create_game(names, 1, seed=42)

    assert [player.name for player in first.players] == names
    assert first.current_player_index == 1
    assert first.current_player.name == "Bob"
    assert len(first.board.empty_squares()) == BOARD_SIZE * BOARD_SIZE
    for left, right in zip(first.players, second.players):
        assert left.name == right.name
        assert left.rack == right.rack
        assert left.pool == right.pool


def test_module_main_forwards_starter_and_seed_to_ui_main(monkeypatch):
    from latice import __main__ as main_module

    calls = []

    def fake_main(starter=None, seed=None):
        calls.append((starter, seed))

    monkeypatch.setattr(app_module, "main", fake_main)
    starter = object()

    assert main_module.main(starter=starter, seed=42) is None
    assert calls == [(starter, 42)]

    assert main_module.main() is None
    assert calls[-1] == (None, None)


def test_ui_modules_do_not_import_rules_modules():
    forbidden = {
        "latice.board",
        "latice.game",
        "latice.player",
        "latice.scoring",
        "latice.tiles",
    }
    ui_dir = Path(__file__).resolve().parent.parent / "src" / "latice" / "ui"
    files = sorted(ui_dir.glob("*.py"))
    assert files, "no UI modules discovered"

    def is_type_checking_test(test):
        return isinstance(test, ast.Name) and test.id == "TYPE_CHECKING"

    def runtime_nodes(node):
        # Yield nodes outside `if TYPE_CHECKING:` blocks.
        if isinstance(node, ast.If) and is_type_checking_test(node.test):
            for child in node.orelse:
                yield from runtime_nodes(child)
            return
        yield node
        for child in ast.iter_child_nodes(node):
            yield from runtime_nodes(child)

    for path in files:
        tree = ast.parse(path.read_text())
        for node in runtime_nodes(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            else:
                continue
            for module in modules:
                assert not any(
                    module == bad or module.startswith(bad + ".") for bad in forbidden
                ), f"{path.name} imports {module}"

    module_names = [
        f"latice.ui.{path.stem}" if path.stem != "__init__" else "latice.ui"
        for path in files
    ]
    code = (
        "import importlib, sys\n"
        f"mods = {module_names!r}\n"
        "for name in mods:\n"
        "    importlib.import_module(name)\n"
        f"bad = [m for m in {sorted(forbidden)!r} if m in sys.modules]\n"
        "assert not bad, bad\n"
        "print('RUNTIME_IMPORT_OK')\n"
    )
    env = {**os.environ, "SDL_VIDEODRIVER": "dummy"}
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=Path(__file__).resolve().parent.parent,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "RUNTIME_IMPORT_OK" in result.stdout


def make_render_screen(theme_cls=Theme):
    pygame.init()
    pygame.display.set_mode((1, 1))
    pygame.font.init()
    theme = theme_cls()
    assets = AssetLoader()
    switches = []
    screen = GameScreen(
        theme,
        assets,
        lambda screen_id, payload=None: switches.append((screen_id, payload)),
    )
    return screen, theme, assets, switches


def make_player(name="Alice", rack=None, pool=None, sunstones=0, halfstones=0):
    return Player(
        name,
        pool=[] if pool is None else list(pool),
        rack=[] if rack is None else list(rack),
        sunstones=sunstones,
        halfstones=halfstones,
    )


def cell_rect(layout, row, col):
    side = layout.board_rect.width
    x0 = layout.board_rect.x + (col * side) // 9
    x1 = layout.board_rect.x + ((col + 1) * side) // 9
    y0 = layout.board_rect.y + (row * side) // 9
    y1 = layout.board_rect.y + ((row + 1) * side) // 9
    return pygame.Rect(x0, y0, x1 - x0, y1 - y0)


def scaled_center(surface, rect, background):
    scaled = pygame.transform.smoothscale(surface, rect.size)
    canvas = pygame.Surface(rect.size)
    canvas.fill(background)
    canvas.blit(scaled, (0, 0))
    return canvas.get_at((rect.width // 2, rect.height // 2))[:3]


def test_game_screen_ignores_return_space_and_update_without_switching():
    screen, _theme, _assets, switches = make_render_screen()
    screen.enter(None)

    assert screen.update(0.25) is None
    screen.handle_event(keydown(pygame.K_RETURN))
    screen.handle_event(keydown(pygame.K_SPACE))

    assert switches == []


def status_clip_rect(theme, layout, title_text="Game"):
    title_width = theme.get_font(48).size(title_text)[0]
    left = layout.title_rect.x + title_width + theme.gap
    return pygame.Rect(
        left,
        layout.title_rect.y,
        max(0, layout.title_rect.right - left),
        layout.title_rect.height,
    )


def _expected_title_screen(theme, layout, title_text, status_text):
    expected = pygame.Surface(layout.window_size)
    expected.fill(theme.background)
    title = theme.get_font(48).render(title_text, True, theme.text)
    expected.blit(
        title,
        (layout.title_rect.x, layout.title_rect.centery - title.get_height() // 2),
    )
    status = theme.get_font(24).render(status_text, True, theme.text)
    previous = expected.get_clip()
    expected.set_clip(status_clip_rect(theme, layout, title_text))
    expected.blit(status, status.get_rect(midright=layout.title_rect.midright))
    expected.set_clip(previous)
    return expected


def assert_status_text(surface, theme, layout, status_text, *, dimmed=False):
    expected = _expected_title_screen(theme, layout, "Game", status_text)
    if dimmed:
        apply_scrim(expected)
    title = layout.title_rect
    right = pygame.Rect(title.right - 300, title.y, 300, title.height)
    assert (
        surface.subsurface(right).get_buffer().raw
        == expected.subsurface(right).get_buffer().raw
    )


def test_game_screen_draws_header_with_left_title_and_right_turn_status():
    screen, theme, _assets, _switches = make_render_screen()
    game = Game(Board(), [make_player("Alice"), make_player("Bob")], 0)
    screen.enter(game)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface((1200, 800))
    surface.fill((1, 2, 3))

    screen.draw(surface, layout)

    assert surface.get_at((0, 0))[:3] == theme.background
    expected = _expected_title_screen(theme, layout, "Game", "Alice's turn")
    title = layout.title_rect
    left = pygame.Rect(title.x, title.y, 300, title.height)
    assert (
        surface.subsurface(left).get_buffer().raw
        == expected.subsurface(left).get_buffer().raw
    )
    assert_status_text(surface, theme, layout, "Alice's turn")


def test_game_screen_long_status_name_clipped_right_of_title():
    screen, theme, _assets, _switches = make_render_screen()
    game = make_panel_game(2)
    game.players[0].name = "X" * 120
    screen.enter(game)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface((1200, 800))

    screen.draw(surface, layout)

    title_rect = layout.title_rect
    title_width = theme.get_font(48).size("Game")[0]
    title_only = _expected_title_screen(theme, layout, "Game", "")
    left = pygame.Rect(
        title_rect.x,
        title_rect.y,
        title_width + theme.gap,
        title_rect.height,
    )
    assert pygame.image.tobytes(
        surface.subsurface(left), "RGB"
    ) == pygame.image.tobytes(title_only.subsurface(left), "RGB")
    status_area = status_clip_rect(theme, layout)
    assert status_area.width > 0
    assert pygame.image.tobytes(
        surface.subsurface(status_area), "RGB"
    ) != pygame.image.tobytes(title_only.subsurface(status_area), "RGB")


def test_game_screen_long_status_name_is_fitted_before_render(monkeypatch):
    screen, theme, _assets, _switches = make_render_screen()
    game = make_panel_game(2)
    game.players[0].name = "X" * 100_000
    screen.enter(game)
    rendered_texts = []
    original_get_font = theme.get_font

    class RecordingFont:
        def __init__(self, font):
            self._font = font

        def __getattr__(self, name):
            return getattr(self._font, name)

        def render(self, text, *args, **kwargs):
            rendered_texts.append(text)
            return self._font.render(text, *args, **kwargs)

    monkeypatch.setattr(
        theme, "get_font", lambda size: RecordingFont(original_get_font(size))
    )

    surface = pygame.Surface((1200, 800))
    screen.draw(surface, compute_layout((1200, 800)))

    assert rendered_texts
    assert max(len(text) for text in rendered_texts) <= 100


@pytest.mark.parametrize(
    "size", [(800, 600), (1200, 800), (1600, 1000)]
)
def test_game_screen_draws_empty_markers_and_empty_cells(size):
    screen, theme, assets, _switches = make_render_screen()
    game = Game(Board(), [make_player("Alice"), make_player("Bob")], 0)
    screen.enter(game)
    layout = compute_layout(size)
    surface = pygame.Surface(size)

    screen.draw(surface, layout)

    sun = cell_rect(layout, 0, 0)
    moon = cell_rect(layout, 4, 4)
    empty = cell_rect(layout, 3, 5)
    assert surface.get_at(sun.center)[:3] == scaled_center(
        assets.sun_square(), sun, theme.background
    )
    assert surface.get_at(moon.center)[:3] == scaled_center(
        assets.moon_square(), moon, theme.background
    )
    assert surface.get_at(empty.center)[:3] == theme.background
    assert surface.get_at((sun.x, sun.y))[:3] == theme.text


@pytest.mark.parametrize(
    "size", [(800, 600), (1200, 800), (1600, 1000)]
)
def test_game_screen_draws_seeded_tiles_in_cells_and_over_markers(size):
    screen, theme, assets, _switches = make_render_screen()
    board = Board()
    color_tile = Tile(Color.YELLOW, Shape.FEATHER)
    other_tile = Tile(Color.NAVY, Shape.TURTLE)
    board.seed((0, 8), WIND_TILE)
    board.seed((4, 4), color_tile)
    board.seed((8, 0), other_tile)
    game = Game(board, [make_player("Alice"), make_player("Bob")], 0)
    screen.enter(game)
    layout = compute_layout(size)
    surface = pygame.Surface(size)

    screen.draw(surface, layout)

    wind_rect = cell_rect(layout, 0, 8)
    moon_rect = cell_rect(layout, 4, 4)
    corner_rect = cell_rect(layout, 8, 0)
    wind_center = surface.get_at(wind_rect.center)[:3]
    moon_center = surface.get_at(moon_rect.center)[:3]
    corner_center = surface.get_at(corner_rect.center)[:3]
    assert wind_center == scaled_center(
        assets.tile(WIND_TILE), wind_rect, theme.background
    )
    assert wind_center != scaled_center(
        assets.sun_square(), wind_rect, theme.background
    )
    assert moon_center == scaled_center(
        assets.tile(color_tile), moon_rect, theme.background
    )
    assert moon_center != scaled_center(
        assets.moon_square(), moon_rect, theme.background
    )
    assert corner_center == scaled_center(
        assets.tile(other_tile), corner_rect, theme.background
    )


def rack_slots(layout, gap):
    side = layout.rack_rect.height
    total = 5 * side + 4 * gap
    start_x = layout.rack_rect.x + (layout.rack_rect.width - total) // 2
    return [
        pygame.Rect(
            start_x + index * (side + gap),
            layout.rack_rect.y,
            side,
            side,
        )
        for index in range(5)
    ]


@pytest.mark.parametrize(
    "size", [(800, 600), (1200, 800), (1600, 1000)]
)
def test_game_screen_draws_current_player_rack_in_order_with_empty_outlines(size):
    screen, theme, assets, _switches = make_render_screen()
    rack_tiles = [
        Tile(Color.YELLOW, Shape.FEATHER),
        WIND_TILE,
        Tile(Color.NAVY, Shape.TURTLE),
    ]
    other_tiles = [
        Tile(Color.RED, Shape.FLOWER),
        Tile(Color.GREEN, Shape.BIRD),
        Tile(Color.TEAL, Shape.GECKO),
    ]
    game = Game(
        Board(),
        [
            make_player("Alice", rack=other_tiles),
            make_player("Bob", rack=rack_tiles),
        ],
        1,
    )
    screen.enter(game)
    layout = compute_layout(size)
    surface = pygame.Surface(size)

    screen.draw(surface, layout)

    slots = rack_slots(layout, theme.gap)
    cell = cell_rect(layout, 0, 0)
    assert slots[0].size == cell.size == (
        layout.rack_rect.height,
        layout.rack_rect.height,
    )
    for slot, tile in zip(slots, rack_tiles):
        assert slot.y == layout.rack_rect.y
        assert surface.get_at(slot.center)[:3] == scaled_center(
            assets.tile(tile), slot, theme.background
        )
        assert surface.get_at(slot.topleft)[:3] == theme.background
    for slot in slots[len(rack_tiles) :]:
        assert slot.y == layout.rack_rect.y
        assert surface.get_at(slot.center)[:3] == theme.background
        assert surface.get_at(slot.topleft)[:3] == theme.text
        assert surface.get_at((slot.x + 1, slot.y + 1))[:3] == theme.text
        assert surface.get_at(slot.midtop)[:3] == theme.text


PANEL_FONT_SIZES = (24, 22, 20, 18, 16, 14, 12, 10)
STATUS_LINE_COUNT = 2
BUTTON_HEIGHT = 40
BUTTON_ROWS = 3
BUTTON_STACK_HEIGHT = BUTTON_ROWS * BUTTON_HEIGHT + (BUTTON_ROWS - 1) * GAP
PLAYER_BLOCK_GAP = 8


def panel_inner_width(layout, theme):
    return layout.panel_rect.width - 2 * theme.gap


def panel_row_rects(layout, theme):
    inner_x = layout.panel_rect.x + theme.gap
    inner_width = panel_inner_width(layout, theme)
    stack_top = layout.panel_rect.bottom - BUTTON_STACK_HEIGHT
    return [
        pygame.Rect(
            inner_x,
            stack_top + index * (BUTTON_HEIGHT + theme.gap),
            inner_width,
            BUTTON_HEIGHT,
        )
        for index in range(BUTTON_ROWS)
    ]


def panel_row_col_rects(layout, theme, row_index):
    row = panel_row_rects(layout, theme)[row_index]
    left_width = (row.width - theme.gap) // 2
    right_width = row.width - left_width - theme.gap
    left = pygame.Rect(row.x, row.y, left_width, BUTTON_HEIGHT)
    right = pygame.Rect(
        row.x + left_width + theme.gap,
        row.y,
        right_width,
        BUTTON_HEIGHT,
    )
    return left, right


def panel_button_rects(layout, theme):
    rows = panel_row_rects(layout, theme)
    end_turn, undo = panel_row_col_rects(layout, theme, 0)
    buy_wind, resign = panel_row_col_rects(layout, theme, 2)
    return [end_turn, undo, rows[1], buy_wind, resign]


def pending_payment_rects(layout, theme):
    rows = panel_row_rects(layout, theme)
    cancel, _blank = panel_row_col_rects(layout, theme, 2)
    return [rows[0], rows[1], cancel]


def selected_panel_size(
    theme,
    layout,
    player_count,
    line_count=4,
    status_line_count=STATUS_LINE_COUNT,
    header_extra=0,
):
    for size in PANEL_FONT_SIZES:
        linesize = theme.get_font(size).get_linesize()
        area = (
            layout.panel_rect.height
            - BUTTON_STACK_HEIGHT
            - status_line_count * linesize
            - 2 * theme.gap
            - header_extra
        )
        required = (
            player_count * (line_count * linesize)
            + (player_count - 1) * PLAYER_BLOCK_GAP
        )
        if required <= area:
            return size
    return PANEL_FONT_SIZES[-1]


def player_block_rects(
    layout,
    theme,
    player_count,
    font_size,
    line_count=4,
    header_extra=0,
):
    linesize = theme.get_font(font_size).get_linesize()
    block_height = line_count * linesize
    inner_x = layout.panel_rect.x + theme.gap
    inner_width = panel_inner_width(layout, theme)
    return [
        pygame.Rect(
            inner_x,
            layout.panel_rect.y
            + header_extra
            + index * (block_height + PLAYER_BLOCK_GAP),
            inner_width,
            block_height,
        )
        for index in range(player_count)
    ]


def status_line_rects(
    layout,
    theme,
    player_count,
    line_count=4,
    status_line_count=STATUS_LINE_COUNT,
):
    font_size = selected_panel_size(
        theme,
        layout,
        player_count,
        line_count=line_count,
        status_line_count=status_line_count,
    )
    linesize = theme.get_font(font_size).get_linesize()
    stack_top = layout.panel_rect.bottom - BUTTON_STACK_HEIGHT
    status_bottom = stack_top - theme.gap
    top = status_bottom - status_line_count * linesize
    inner_x = layout.panel_rect.x + theme.gap
    inner_width = panel_inner_width(layout, theme)
    return [
        pygame.Rect(inner_x, top + index * linesize, inner_width, linesize)
        for index in range(status_line_count)
    ]


def fit_test_text(font, text, max_width):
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


def expected_button_font(theme, label_text, max_width):
    for size in PANEL_FONT_SIZES:
        font = theme.get_font(size)
        if font.size(label_text)[0] <= max_width:
            return font
    raise AssertionError(f"button label does not fit: {label_text!r}")


def expected_button_surface(label_text, theme, size, enabled=True):
    surface = pygame.Surface(size)
    surface.fill(theme.background)
    color = theme.text if enabled else theme.disabled
    pygame.draw.rect(surface, color, surface.get_rect(), width=2)
    font = expected_button_font(theme, label_text, size[0] - 8)
    if label_text:
        label = font.render(label_text, True, color)
        surface.blit(label, label.get_rect(center=surface.get_rect().center))
    return surface


def assert_panel_buttons_drawn(
    surface, theme, layout, controls, *, dimmed=False
):
    if len(controls) == 5:
        rects = panel_button_rects(layout, theme)
    elif len(controls) == 3:
        rects = pending_payment_rects(layout, theme)
    else:
        rects = panel_row_rects(layout, theme)
    for (label_text, enabled), button in zip(controls, rects):
        expected = expected_button_surface(
            label_text, theme, button.size, enabled=enabled
        )
        if dimmed:
            apply_scrim(expected)
        assert pygame.image.tobytes(
            surface.subsurface(button), "RGB"
        ) == pygame.image.tobytes(expected, "RGB")


SCRIM_RGBA = (0, 0, 0, 128)


def apply_scrim(surface):
    scrim = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    scrim.fill(SCRIM_RGBA)
    surface.blit(scrim, (0, 0))


def dimmed_color(color):
    surface = pygame.Surface((1, 1))
    surface.fill(color)
    overlay = pygame.Surface((1, 1), pygame.SRCALPHA)
    overlay.fill(SCRIM_RGBA)
    surface.blit(overlay, (0, 0))
    return surface.get_at((0, 0))[:3]


def expected_status_line_surface(
    text,
    theme,
    layout,
    player_count,
    width,
    height,
    line_count=4,
    status_line_count=STATUS_LINE_COUNT,
):
    surface = pygame.Surface((width, height))
    surface.fill(theme.background)
    if text:
        font_size = selected_panel_size(
            theme,
            layout,
            player_count,
            line_count=line_count,
            status_line_count=status_line_count,
        )
        font = theme.get_font(font_size)
        fitted = fit_test_text(font, text, width - 4)
        if fitted:
            rendered = font.render(fitted, True, theme.text)
            surface.blit(
                rendered,
                (4, height // 2 - rendered.get_height() // 2),
            )
    return surface


def assert_status_lines(
    surface,
    theme,
    layout,
    player_count,
    texts,
    line_count=4,
    status_line_count=STATUS_LINE_COUNT,
):
    for text, rect in zip(
        texts,
        status_line_rects(
            layout,
            theme,
            player_count,
            line_count=line_count,
            status_line_count=status_line_count,
        ),
    ):
        expected = expected_status_line_surface(
            text,
            theme,
            layout,
            player_count,
            rect.width,
            rect.height,
            line_count=line_count,
            status_line_count=status_line_count,
        )
        assert pygame.image.tobytes(
            surface.subsurface(rect), "RGB"
        ) == pygame.image.tobytes(expected, "RGB")


def assert_outline(surface, rect, theme, width, accent=True, color=None):
    # Every pixel of the width-wide border on all four edges is (non-)accent.
    color = theme.accent if color is None else color
    for inset in range(width):
        top = rect.y + inset
        bottom = rect.bottom - 1 - inset
        left = rect.x + inset
        right = rect.right - 1 - inset
        for x in range(rect.left, rect.right):
            assert (surface.get_at((x, top))[:3] == color) is accent
            assert (surface.get_at((x, bottom))[:3] == color) is accent
        for y in range(rect.top, rect.bottom):
            assert (surface.get_at((left, y))[:3] == color) is accent
            assert (surface.get_at((right, y))[:3] == color) is accent


def assert_interior_unchanged(surface, baseline, rect, inset):
    interior = pygame.Rect(
        rect.x + inset,
        rect.y + inset,
        rect.width - 2 * inset,
        rect.height - 2 * inset,
    )
    assert interior.width > 0 and interior.height > 0
    assert pygame.image.tobytes(
        surface.subsurface(interior), "RGB"
    ) == pygame.image.tobytes(baseline.subsurface(interior), "RGB")


def assert_accent_blocks(
    surface, blocks, theme, accent_index=None, *, dimmed=False
):
    color = dimmed_color(theme.accent) if dimmed else theme.accent
    for index, block in enumerate(blocks):
        # Player blocks use a width-2 accent outline when accented.
        assert_outline(
            surface,
            block,
            theme,
            width=2,
            accent=index == accent_index,
            color=color,
        )


def expected_player_block(
    player,
    font,
    theme,
    assets,
    width,
    height,
    *,
    clock_text=None,
    clock_color=None,
    wins_text=None,
    wins_line_index=4,
    dimmed=False,
):
    block = pygame.Surface((width, height))
    block.fill(theme.background)
    linesize = font.get_linesize()

    def draw_text(text, line_index, color=None):
        line_rect = pygame.Rect(0, line_index * linesize, width, linesize)
        fitted = fit_test_text(font, text, width - 4)
        if not fitted:
            return
        rendered = font.render(
            fitted, True, theme.text if color is None else color
        )
        previous = block.get_clip()
        block.set_clip(line_rect)
        block.blit(
            rendered,
            (4, line_rect.centery - rendered.get_height() // 2),
        )
        block.set_clip(previous)

    if getattr(player, "resigned", False):
        marker = " (out)"
        name_width = width - 4 - font.size(marker)[0]
        name = fit_test_text(font, player.name, name_width) + marker
    else:
        name = player.name
    draw_text(name, 0)
    draw_text(f"Pool: {len(player.pool)}", 1)
    draw_text(f"Rack: {len(player.rack)}", 2)
    line_rect = pygame.Rect(0, 3 * linesize, width, linesize)
    previous = block.get_clip()
    block.set_clip(line_rect)
    x = 4

    def draw_stone(image, count, x):
        icon_rect = pygame.Rect(x, line_rect.y, linesize, linesize)
        scaled = pygame.transform.smoothscale(image, (linesize, linesize))
        block.blit(scaled, icon_rect.topleft)
        x = icon_rect.right + 4
        rendered = font.render(str(count), True, theme.text)
        block.blit(
            rendered,
            (x, line_rect.centery - rendered.get_height() // 2),
        )
        return x + rendered.get_width()

    x = draw_stone(assets.sunstone(), player.sunstones, x)
    x += 8
    x = draw_stone(assets.halfstone(), player.halfstones, x)
    block.set_clip(previous)
    if clock_text:
        draw_text(clock_text, 4, color=clock_color)
    if wins_text:
        draw_text(wins_text, wins_line_index)
    if dimmed:
        apply_scrim(block)
    return block


def make_panel_game(player_count):
    names = ["Alice", "Bob", "Cara", "Dana"][:player_count]
    tiles = [
        Tile(Color.YELLOW, Shape.FEATHER),
        WIND_TILE,
        Tile(Color.NAVY, Shape.TURTLE),
        Tile(Color.RED, Shape.FLOWER),
        Tile(Color.GREEN, Shape.BIRD),
    ]
    pool_lengths = [5, 0, 2, 7]
    rack_lengths = [2, 5, 1, 3]
    sunstones = [0, 1, 2, 3]
    halfstones = [0, 0, 4, 2]
    players = [
        make_player(
            names[index],
            rack=tiles[: rack_lengths[index]],
            pool=[
                tiles[offset % len(tiles)]
                for offset in range(pool_lengths[index])
            ],
            sunstones=sunstones[index],
            halfstones=halfstones[index],
        )
        for index in range(player_count)
    ]
    return Game(Board(), players, 0)


def make_buyback_game(
    player_count=2,
    sunstones=5,
    rack_tiles=None,
    pool_tiles=None,
    discard=True,
):
    names = ["Alice", "Bob", "Cara", "Dana"][:player_count]
    if rack_tiles is None:
        rack_tiles = [
            WIND_TILE,
            Tile(Color.YELLOW, Shape.FEATHER),
        ]
    if pool_tiles is None:
        pool_tiles = [Tile(Color.RED, Shape.FLOWER)]
    alice = make_player(
        names[0], rack=rack_tiles, pool=pool_tiles, sunstones=sunstones
    )
    players = [alice] + [make_player(name) for name in names[1:]]
    board = Board()
    if discard:
        board.seed((4, 4), Tile(Color.NAVY, Shape.TURTLE))
    game = Game(board, players, 0)
    if discard:
        wind_index = next(
            index for index, tile in enumerate(rack_tiles) if tile.is_wind
        )
        game.play_wind_tile(wind_index, (4, 4), (4, 5))
    return game


def make_full_rack_buyback_game():
    board = Board()
    board.seed((4, 4), Tile(Color.RED, Shape.BIRD))
    alice = make_player(
        "Alice",
        rack=[
            Tile(Color.RED, Shape.FLOWER),
            Tile(Color.YELLOW, Shape.FEATHER),
            Tile(Color.NAVY, Shape.TURTLE),
            Tile(Color.GREEN, Shape.BIRD),
            Tile(Color.TEAL, Shape.GECKO),
        ],
        sunstones=5,
    )
    bob = make_player(
        "Bob",
        rack=[WIND_TILE],
        pool=[Tile(Color.PURPLE, Shape.BIRD)],
    )
    game = Game(board, [alice, bob], 1)
    game.play_wind_tile(0, (4, 4), (4, 5))
    game.end_turn()
    return game


@pytest.mark.parametrize("player_count", [2, 3, 4])
@pytest.mark.parametrize(
    "size", [(800, 600), (1200, 800), (1600, 1000)]
)
def test_game_screen_draws_panel_blocks_for_players(size, player_count):
    screen, theme, assets, _switches = make_render_screen()
    game = make_panel_game(player_count)
    screen.enter(game)
    layout = compute_layout(size)
    surface = pygame.Surface(size)

    screen.draw(surface, layout)

    panel = layout.panel_rect
    assert surface.get_at(panel.topleft)[:3] == theme.text
    assert surface.get_at((panel.right - 1, panel.bottom - 1))[:3] == (
        theme.text
    )
    font_size = selected_panel_size(theme, layout, player_count)
    if size == (1200, 800) and player_count == 4:
        assert font_size == 24
    if size == (800, 600) and player_count == 4:
        assert font_size == 18
    font = theme.get_font(font_size)
    blocks = player_block_rects(layout, theme, player_count, font_size)
    inner_width = panel_inner_width(layout, theme)
    for index, (player, block) in enumerate(zip(game.players, blocks)):
        expected = expected_player_block(
            player,
            font,
            theme,
            assets,
            inner_width,
            block.height,
        )
        inner = pygame.Rect(
            block.x + 2, block.y + 2, block.width - 4, block.height - 4
        )
        expected_inner = pygame.Rect(
            2, 2, block.width - 4, block.height - 4
        )
        assert pygame.image.tobytes(
            surface.subsurface(inner), "RGB"
        ) == pygame.image.tobytes(
            expected.subsurface(expected_inner), "RGB"
        )
    assert_accent_blocks(surface, blocks, theme, accent_index=0)
    status_lines = status_line_rects(layout, theme, player_count)
    buttons = panel_button_rects(layout, theme)
    assert blocks[-1].bottom <= status_lines[0].top - theme.gap
    assert status_lines[-1].bottom <= buttons[0].top - theme.gap
    assert panel.contains(blocks[-1])
    assert panel.contains(status_lines[0])
    assert panel.contains(status_lines[-1])
    for button in buttons:
        assert button.bottom <= panel.bottom
        assert button.left >= panel.left
        assert button.right <= panel.right
    assert_status_lines(
        surface, theme, layout, player_count, ["Next move: Free", ""]
    )


@pytest.mark.parametrize("theme_cls", [Theme, AbyssalTheme])
@pytest.mark.parametrize("player_count", [3, 4])
def test_game_screen_three_and_four_player_panels_fit_800x600(
    theme_cls, player_count
):
    screen, theme, _assets, _switches = make_render_screen(theme_cls)
    game = make_panel_game(player_count)
    screen.enter(game)
    layout = compute_layout((800, 600))
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    panel = layout.panel_rect
    controls = screen._panel_controls(layout)
    assert min(control.rect.y for control in controls) == (
        panel.bottom - BUTTON_STACK_HEIGHT
    )
    by_action = {control.action: control.rect for control in controls}
    buy_wind = by_action[PanelAction.BUY_WIND]
    resign = by_action[PanelAction.RESIGN]
    assert resign.y == buy_wind.y
    assert resign.left >= buy_wind.right

    header_extra = 54 if theme.decorated else 0
    font_size = selected_panel_size(
        theme, layout, player_count, header_extra=header_extra
    )
    linesize = theme.get_font(font_size).get_linesize()
    blocks = player_block_rects(
        layout,
        theme,
        player_count,
        font_size,
        header_extra=header_extra,
    )
    stack_top = panel.bottom - BUTTON_STACK_HEIGHT
    if theme.decorated:
        status_top = max(
            stack_top - theme.gap - STATUS_LINE_COUNT * linesize - 4,
            stack_top - theme.gap - 52,
        )
    else:
        status_top = stack_top - theme.gap - STATUS_LINE_COUNT * linesize
    assert blocks[-1].bottom <= status_top
    for block in blocks:
        assert panel.contains(block)
        for line_index in range(4):
            line_rect = pygame.Rect(
                block.x + 2,
                block.y + line_index * linesize,
                block.width - 4,
                linesize,
            )
            assert any(
                sum(
                    abs(surface.get_at((x, y))[channel] - theme.text[channel])
                    for channel in range(3)
                )
                < 100
                for x in range(line_rect.left, line_rect.right)
                for y in range(line_rect.top, line_rect.bottom)
            )


def test_game_screen_accent_block_outline_leaves_interior_unchanged():
    screen, theme, _assets, _switches = make_render_screen()
    game = make_panel_game(2)
    screen.enter(game)
    layout = compute_layout((1200, 800))
    font_size = selected_panel_size(theme, layout, 2)
    blocks = player_block_rects(layout, theme, 2, font_size)

    accented = pygame.Surface((1200, 800))
    screen.draw(accented, layout)
    assert_accent_blocks(accented, blocks, theme, accent_index=0)

    # Move the accent to the other player; block 0's contents must be
    # pixel-identical inside its (now unaccented) width-2 outline.
    other_turn = Game(Board(), game.players, 1)
    screen.enter(other_turn)
    plain = pygame.Surface((1200, 800))
    screen.draw(plain, layout)
    assert_accent_blocks(plain, blocks, theme, accent_index=1)
    assert_interior_unchanged(accented, plain, blocks[0], inset=2)


def test_game_screen_selects_panel_font_24_and_18_for_four_players():
    screen, theme, assets, _switches = make_render_screen()
    game = make_panel_game(4)
    screen.enter(game)
    for size, expected_size in [
        ((1200, 800), 24),
        ((800, 600), 18),
    ]:
        layout = compute_layout(size)
        assert selected_panel_size(theme, layout, 4) == expected_size
        surface = pygame.Surface(size)
        screen.draw(surface, layout)
        font = theme.get_font(expected_size)
        blocks = player_block_rects(layout, theme, 4, expected_size)
        inner_width = panel_inner_width(layout, theme)
        expected = expected_player_block(
            game.players[0],
            font,
            theme,
            assets,
            inner_width,
            blocks[0].height,
        )
        inner = pygame.Rect(
            blocks[0].x + 2,
            blocks[0].y + 2,
            blocks[0].width - 4,
            blocks[0].height - 4,
        )
        expected_inner = pygame.Rect(
            2, 2, blocks[0].width - 4, blocks[0].height - 4
        )
        assert pygame.image.tobytes(
            surface.subsurface(inner), "RGB"
        ) == pygame.image.tobytes(
            expected.subsurface(expected_inner), "RGB"
        )


@pytest.mark.parametrize(
    "size", [(800, 600), (1200, 800), (1600, 1000)]
)
def test_game_screen_draws_enabled_normal_buttons_in_fixed_area(size):
    screen, theme, _assets, _switches = make_render_screen()
    game = make_panel_game(2)
    screen.enter(game)
    layout = compute_layout(size)
    surface = pygame.Surface(size)

    screen.draw(surface, layout)

    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", True),
            ("Undo", False),
            ("Exchange", True),
            ("Buy Wind (3)", False),
            ("Resign", True),
        ],
    )


@pytest.mark.parametrize("player_count", [2, 3, 4])
@pytest.mark.parametrize(
    "size", [(800, 600), (1200, 800), (1600, 1000)]
)
def test_game_screen_buy_wind_label_matches_player_count_and_size(
    size, player_count
):
    screen, theme, _assets, _switches = make_render_screen()
    game = make_buyback_game(player_count=player_count, sunstones=5)
    assert game.can_buy_back_wind() is True
    screen.enter(game)
    layout = compute_layout(size)
    surface = pygame.Surface(size)

    screen.draw(surface, layout)

    cost = game.wind_buyback_cost
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", True),
            ("Undo", game.can_undo),
            ("Exchange", True),
            (f"Buy Wind ({cost})", True),
            ("Resign", True),
        ],
    )


@pytest.mark.parametrize(
    "case", ["empty-discard", "full-rack", "insufficient", "game-over"]
)
def test_game_screen_buy_wind_disabled_reasons_draw_disabled_and_ignore_click(
    case,
):
    if case == "empty-discard":
        game = make_buyback_game(discard=False, sunstones=5)
    elif case == "full-rack":
        game = make_full_rack_buyback_game()
    elif case == "insufficient":
        game = make_buyback_game(sunstones=2)
    else:
        game = make_buyback_game(
            rack_tiles=[WIND_TILE], pool_tiles=[], sunstones=5
        )
    assert game.can_buy_back_wind() is False
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    before = snapshot_game(game)
    buttons = panel_button_rects(layout, theme)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    active = not game.game_over
    exchange_enabled = active and bool(game.current_player.pool)
    expected_status = "Alice wins" if game.game_over else "Alice's turn"

    controls = [
        ("End Turn", active),
        ("Undo", active and game.can_undo),
        ("Exchange", exchange_enabled),
        (f"Buy Wind ({game.wind_buyback_cost})", False),
        ("Resign", active),
    ]
    if game.game_over:
        assert_panel_buttons_drawn(surface, theme, layout, controls, dimmed=True)
    else:
        assert_panel_buttons_drawn(surface, theme, layout, controls)

    click_center(screen, buttons[3])

    assert snapshot_game(game) == before
    assert screen._feedback_text == ""
    assert screen.pending_action is None
    assert screen.selected_index is None
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    if game.game_over:
        assert_status_text(surface, theme, layout, expected_status, dimmed=True)
    else:
        assert_status_text(surface, theme, layout, expected_status)


class OutcomeNoneGame:
    def __init__(self, players):
        self.board = Board()
        self.players = list(players)
        self.current_player = self.players[0]
        self.game_over = True
        self.outcome = None
        self.is_next_move_free = False
        self.free_moves_remaining = 0
        self.wind_buyback_cost = 3
        self.can_undo = False

    def place_tile(self, index, pos, payment=None):
        return None

    def end_turn(self):
        return None

    def exchange_tiles(self, indices, payment=None):
        return None

    def available_payments(self):
        return ()

    def play_wind_tile(self, index, source, dest, payment=None):
        return None

    def buy_back_wind(self):
        return None

    def can_buy_back_wind(self):
        return False

    def undo(self):
        return False

    def resign(self):
        return None


def test_game_screen_game_over_without_winner_draws_game_over_status_and_no_accent():
    screen, theme, _assets, _switches = make_render_screen()
    game = make_panel_game(3)
    game._outcome = Outcome(None, EndReason.FORCED_PASS)
    screen.enter(game)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface((1200, 800))

    screen.draw(surface, layout)

    assert_status_text(surface, theme, layout, "Game over", dimmed=True)
    blocks = player_block_rects(layout, theme, 3, 24)
    assert_accent_blocks(surface, blocks, theme, dimmed=True)
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", False),
            ("Undo", False),
            ("Exchange", False),
            ("Buy Wind (3)", False),
            ("Resign", False),
        ],
        dimmed=True,
    )


def test_game_screen_game_over_with_missing_outcome_draws_game_over_status():
    screen, theme, _assets, _switches = make_render_screen()
    players = [make_player("Alice"), make_player("Bob")]
    game = OutcomeNoneGame(players)
    screen.enter(game)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface((1200, 800))

    screen.draw(surface, layout)

    assert_status_text(surface, theme, layout, "Game over")
    blocks = player_block_rects(layout, theme, 2, 24)
    assert_accent_blocks(surface, blocks, theme)


def test_game_screen_game_over_winner_status_accent_and_rack_and_buttons():
    screen, theme, assets, _switches = make_render_screen()
    board = Board()
    board.seed((0, 0), Tile(Color.RED, Shape.FLOWER))
    players = [
        make_player(
            "Alice", rack=[Tile(Color.YELLOW, Shape.FEATHER)]
        ),
        make_player(
            "Bob", rack=[Tile(Color.NAVY, Shape.TURTLE)]
        ),
        make_player("Cara", rack=[WIND_TILE]),
    ]
    game = Game(board, players, 0)
    game._outcome = Outcome(players[1], EndReason.IMMEDIATE_WIN)
    screen.enter(game)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface((1200, 800))

    screen.draw(surface, layout)

    assert_status_text(surface, theme, layout, "Bob wins", dimmed=True)
    blocks = player_block_rects(layout, theme, 3, 24)
    assert_accent_blocks(surface, blocks, theme, accent_index=1, dimmed=True)
    slots = rack_slots(layout, theme.gap)
    assert surface.get_at(slots[0].center)[:3] == dimmed_color(
        scaled_center(
            assets.tile(players[0].rack[0]), slots[0], theme.background
        )
    )
    cell = cell_rect(layout, 0, 0)
    assert surface.get_at(cell.center)[:3] == dimmed_color(
        scaled_center(
            assets.tile(Tile(Color.RED, Shape.FLOWER)), cell, theme.background
        )
    )
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", False),
            ("Undo", False),
            ("Exchange", False),
            ("Buy Wind (3)", False),
            ("Resign", False),
        ],
        dimmed=True,
    )


def test_game_screen_game_over_winner_not_in_players_has_no_accent():
    screen, theme, _assets, _switches = make_render_screen()
    players = [make_player("Alice"), make_player("Bob")]
    game = Game(Board(), players, 0)
    game._outcome = Outcome(
        make_player("Zoe"), EndReason.IMMEDIATE_WIN
    )
    screen.enter(game)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface((1200, 800))

    screen.draw(surface, layout)

    assert_status_text(surface, theme, layout, "Zoe wins", dimmed=True)
    blocks = player_block_rects(layout, theme, 2, 24)
    assert_accent_blocks(surface, blocks, theme, dimmed=True)


@pytest.mark.parametrize(
    "size", [(800, 600), (1200, 800), (1600, 1000)]
)
def test_game_screen_draws_no_game_state(size):
    screen, theme, assets, switches = make_render_screen()
    screen.enter(None)
    layout = compute_layout(size)
    surface = pygame.Surface(size)

    screen.draw(surface, layout)

    assert switches == []
    expected_title = _expected_title_screen(theme, layout, "Game", "")
    title = layout.title_rect
    assert pygame.image.tobytes(
        surface.subsurface(title), "RGB"
    ) == pygame.image.tobytes(expected_title.subsurface(title), "RGB")
    for row in range(9):
        for col in range(9):
            rect = cell_rect(layout, row, col)
            center = surface.get_at(rect.center)[:3]
            if (row, col) == (4, 4):
                assert center == scaled_center(
                    assets.moon_square(), rect, theme.background
                )
            elif (row, col) in SUN_SQUARES:
                assert center == scaled_center(
                    assets.sun_square(), rect, theme.background
                )
            else:
                assert center == theme.background
    for slot in rack_slots(layout, theme.gap):
        assert surface.get_at(slot.center)[:3] == theme.background
        assert surface.get_at(slot.topleft)[:3] == theme.text
    panel = layout.panel_rect
    assert surface.get_at(panel.topleft)[:3] == theme.text
    assert surface.get_at((panel.right - 1, panel.bottom - 1))[:3] == (
        theme.text
    )
    buttons = panel_button_rects(layout, theme)
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", False),
            ("Undo", False),
            ("Exchange", False),
            ("Buy Wind", False),
            ("Resign", False),
        ],
    )
    blank = pygame.Rect(
        panel.x + theme.gap,
        panel.y + 2,
        panel.width - 2 * theme.gap,
        buttons[0].top - (panel.y + 2),
    )
    assert pygame.image.tobytes(
        surface.subsurface(blank), "RGB"
    ) == bytes(theme.background) * (blank.width * blank.height)


def test_game_screen_long_name_clips_and_moves_no_other_line():
    screen, theme, assets, switches = make_render_screen()
    short_game = make_panel_game(4)
    long_game = make_panel_game(4)
    long_game.players[0].name = "X" * 120
    size = (800, 600)
    layout = compute_layout(size)
    short_surface = pygame.Surface(size)
    screen.enter(short_game)
    screen.draw(short_surface, layout)
    long_surface = pygame.Surface(size)
    screen.enter(long_game)
    screen.draw(long_surface, layout)

    assert switches == []
    font_size = selected_panel_size(theme, layout, 4)
    font = theme.get_font(font_size)
    linesize = font.get_linesize()
    blocks = player_block_rects(layout, theme, 4, font_size)
    block = blocks[0]
    inner_width = panel_inner_width(layout, theme)
    expected_block = expected_player_block(
        long_game.players[0],
        font,
        theme,
        assets,
        inner_width,
        block.height,
    )
    inner = pygame.Rect(
        block.x + 2, block.y + 2, block.width - 4, block.height - 4
    )
    expected_inner = pygame.Rect(2, 2, block.width - 4, block.height - 4)
    assert pygame.image.tobytes(
        long_surface.subsurface(inner), "RGB"
    ) == pygame.image.tobytes(
        expected_block.subsurface(expected_inner), "RGB"
    )
    panel = layout.panel_rect
    strip = pygame.Rect(
        block.right,
        block.y + 2,
        panel.right - 2 - block.right,
        linesize - 2,
    )
    if strip.width > 0:
        assert pygame.image.tobytes(
            long_surface.subsurface(strip), "RGB"
        ) == bytes(theme.background) * (strip.width * strip.height)
    lower_actual = pygame.Rect(
        block.x, block.y + linesize, block.width, block.height - linesize
    )
    assert pygame.image.tobytes(
        long_surface.subsurface(lower_actual), "RGB"
    ) == pygame.image.tobytes(
        short_surface.subsurface(lower_actual), "RGB"
    )


def test_game_screen_resigned_long_name_keeps_out_marker_visible():
    screen, theme, assets, switches = make_render_screen()
    game = make_panel_game(4)
    game.players[0].resigned = True
    game.players[0].name = "W" * 40
    screen.enter(game)
    size = (800, 600)
    layout = compute_layout(size)
    surface = pygame.Surface(size)
    screen.draw(surface, layout)

    assert switches == []
    font_size = selected_panel_size(theme, layout, 4)
    font = theme.get_font(font_size)
    blocks = player_block_rects(layout, theme, 4, font_size)
    block = blocks[0]
    inner_width = panel_inner_width(layout, theme)
    expected = expected_player_block(
        game.players[0],
        font,
        theme,
        assets,
        inner_width,
        block.height,
    )
    inner = pygame.Rect(
        block.x + 2, block.y + 2, block.width - 4, block.height - 4
    )
    expected_inner = pygame.Rect(2, 2, block.width - 4, block.height - 4)
    assert pygame.image.tobytes(
        surface.subsurface(inner), "RGB"
    ) == pygame.image.tobytes(
        expected.subsurface(expected_inner), "RGB"
    )


def snapshot_game(game):
    board_tiles = tuple(
        game.board.tile_at((row, col))
        for row in range(9)
        for col in range(9)
    )
    players = tuple(
        (
            player.name,
            tuple(player.pool),
            tuple(player.rack),
            player.sunstones,
            player.halfstones,
            getattr(player, "resigned", False),
        )
        for player in game.players
    )
    return (
        board_tiles,
        players,
        game.current_player.name,
        game.game_over,
        game.outcome,
        getattr(game, "free_moves_remaining", None),
        getattr(game, "_turn_placements", None),
        tuple(getattr(game, "wind_discard_pile", ())),
    )


def test_game_screen_draw_and_input_leave_game_state_unchanged():
    screen, _theme, _assets, switches = make_render_screen()
    game = make_panel_game(3)
    game.board.seed((8, 0), Tile(Color.NAVY, Shape.TURTLE))
    game.board.seed((0, 8), WIND_TILE)
    screen.enter(game)
    before = snapshot_game(game)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface((1200, 800))

    assert screen.update(0.25) is None
    screen.handle_event(keydown(pygame.K_RETURN))
    screen.handle_event(keydown(pygame.K_SPACE))
    screen.handle_event(
        pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(10, 10))
    )
    screen.draw(surface, layout)

    assert switches == []
    assert snapshot_game(game) == before


def mouse_up(pos, button=1):
    return pygame.event.Event(
        pygame.MOUSEBUTTONUP, button=button, pos=pos
    )


def mouse_motion(pos):
    return pygame.event.Event(
        pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)
    )


def release(screen, pos, button=1):
    screen.handle_event(mouse_up(pos, button=button))


def motion(screen, pos):
    screen.handle_event(mouse_motion(pos))


def make_placement_game(rack_tiles=None, board=None, pool_tiles=None):
    if rack_tiles is None:
        rack_tiles = [Tile(Color.YELLOW, Shape.FEATHER)]
    if pool_tiles is None:
        pool_tiles = [Tile(Color.RED, Shape.FLOWER)]
    players = [
        make_player("Alice", rack=rack_tiles, pool=pool_tiles),
        make_player("Bob"),
    ]
    return Game(Board() if board is None else board, players, 0)


def enter_and_draw(screen, game, size=(1200, 800)):
    screen.enter(game)
    return draw_screen(screen, size)


def test_game_screen_click_select_then_board_press_places_color_tile():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    place_calls = spy_place_tile(game)
    screen, theme, _assets, switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    cell = cell_rect(layout, 4, 4)

    click(screen, slot.center)
    assert screen.selected_index == 0
    assert screen.dragging is True
    release(screen, slot.center)
    assert screen.dragging is False
    assert screen.selected_index == 0

    click(screen, cell.center)

    assert place_calls == [(0, (4, 4), None)]
    assert game.board.tile_at((4, 4)) == tile
    assert game.current_player.rack == []
    assert screen.selected_index is None
    assert screen.dragging is False
    assert switches == []


def click_slot(screen, slot):
    click(screen, slot.center)
    release(screen, slot.center)


def spy_place_tile(game):
    calls = []
    original = game.place_tile

    def place_tile(index, pos, payment=None):
        calls.append((index, pos, payment))
        return original(index, pos, payment)

    game.place_tile = place_tile
    return calls


def spy_can_place(board):
    calls = []
    original = board.can_place

    def can_place(tile, pos):
        calls.append(pos)
        return original(tile, pos)

    board.can_place = can_place
    return calls


def blocked_board():
    board = Board()
    board.seed((4, 4), WIND_TILE)
    return board


def test_game_screen_pressing_a_different_rack_tile_switches_selection():
    tiles = [
        Tile(Color.YELLOW, Shape.FEATHER),
        Tile(Color.NAVY, Shape.TURTLE),
    ]
    game = make_placement_game(rack_tiles=tiles)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)

    click_slot(screen, slots[0])
    assert screen.selected_index == 0

    click(screen, slots[1].center)
    assert screen.selected_index == 1
    assert screen.dragging is True
    release(screen, slots[1].center)
    assert screen.selected_index == 1
    assert screen.dragging is False


def test_game_screen_drag_press_motion_release_places_on_legal_cell():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    place_calls = spy_place_tile(game)
    screen, theme, _assets, switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    cell = cell_rect(layout, 4, 4)

    click(screen, slot.center)
    motion(screen, (slot.centerx + 1, slot.centery))
    assert screen.selected_index == 0
    assert screen.dragging is True
    assert game.current_player.rack[0] == tile
    motion(screen, cell.center)
    release(screen, cell.center)

    assert place_calls == [(0, (4, 4), None)]
    assert game.board.tile_at((4, 4)) == tile
    assert game.current_player.rack == []
    assert screen.selected_index is None
    assert screen.dragging is False
    assert switches == []


def test_game_screen_same_slot_release_keeps_new_selection():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]

    click_slot(screen, slot)

    assert screen.selected_index == 0
    assert screen.dragging is False


def test_game_screen_same_slot_release_deselects_tile_selected_before_press():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]

    click_slot(screen, slot)
    assert screen.selected_index == 0

    click(screen, slot.center)
    assert screen.dragging is True
    assert screen.selected_index == 0
    release(screen, slot.center)

    assert screen.selected_index is None
    assert screen.dragging is False


def test_game_screen_release_on_different_slot_keeps_pressed_tile_selected():
    tiles = [
        Tile(Color.YELLOW, Shape.FEATHER),
        Tile(Color.NAVY, Shape.TURTLE),
    ]
    game = make_placement_game(rack_tiles=tiles)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)

    click_slot(screen, slots[0])
    click(screen, slots[0].center)
    release(screen, slots[1].center)
    assert screen.selected_index == 0
    assert screen.dragging is False

    click(screen, slots[1].center)
    assert screen.selected_index == 1
    release(screen, slots[0].center)
    assert screen.selected_index == 1
    assert screen.dragging is False
    assert game.board.empty_squares() == [
        (row, col) for row in range(9) for col in range(9)
    ]


def test_game_screen_release_outside_board_and_rack_keeps_selection():
    tiles = [
        Tile(Color.YELLOW, Shape.FEATHER),
        Tile(Color.NAVY, Shape.TURTLE),
    ]
    game = make_placement_game(rack_tiles=tiles)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)
    places = [
        layout.panel_rect.center,
        layout.title_rect.center,
        (0, 0),
        ((slots[0].right + slots[1].left) // 2, slots[0].centery),
        slots[2].center,
    ]

    click_slot(screen, slots[0])
    for place in places:
        click(screen, slots[0].center)
        release(screen, place)
        assert screen.selected_index == 0
        assert screen.dragging is False
    assert game.board.empty_squares() == [
        (row, col) for row in range(9) for col in range(9)
    ]


@pytest.mark.parametrize("size", [(800, 600), (1200, 800), (1600, 1000)])
def test_game_screen_board_hit_testing_centres_corners_edges_and_outside(size):
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile], board=blocked_board())
    attempts = spy_can_place(game.board)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game, size)
    slot = rack_slots(layout, theme.gap)[0]
    click_slot(screen, slot)

    for row in range(9):
        for col in range(9):
            rect = cell_rect(layout, row, col)
            for point in (
                rect.center,
                rect.topleft,
                (rect.right - 1, rect.bottom - 1),
            ):
                attempts.clear()
                click(screen, point)
                assert attempts == [(row, col)]

    board = layout.board_rect
    for point in (
        (board.right, board.centery),
        (board.centerx, board.bottom),
        (board.right, board.bottom),
        (board.x - 1, board.centery),
        (board.centerx, board.y - 1),
        layout.panel_rect.center,
        layout.title_rect.center,
    ):
        attempts.clear()
        click(screen, point)
        assert attempts == []


@pytest.mark.parametrize("size", [(800, 600), (1200, 800), (1600, 1000)])
def test_game_screen_rack_hit_testing_slots_gaps_and_empty_slots(size):
    tiles = [
        Tile(Color.YELLOW, Shape.FEATHER),
        Tile(Color.NAVY, Shape.TURTLE),
    ]
    game = make_placement_game(rack_tiles=tiles)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game, size)
    slots = rack_slots(layout, theme.gap)

    for index in range(2):
        click(screen, slots[index].center)
        assert screen.selected_index == index
        assert screen.dragging is True
        release(screen, slots[index].center)
        assert screen.selected_index == index
        assert screen.dragging is False

    click_slot(screen, slots[0])
    for index in range(4):
        gap_point = (
            (slots[index].right + slots[index + 1].left) // 2,
            slots[index].centery,
        )
        assert not any(rect.collidepoint(gap_point) for rect in slots)
        click(screen, gap_point)
        assert screen.selected_index == 0
        assert screen.dragging is False
    for slot in slots[2:]:
        click(screen, slot.center)
        assert screen.selected_index == 0
        assert screen.dragging is False

    click(screen, slots[0].center)
    release(screen, slots[0].center)
    assert screen.selected_index is None
    click(screen, slots[3].center)
    assert screen.selected_index is None
    assert screen.dragging is False


def test_game_screen_hit_testing_follows_resize_through_app_step():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    place_calls = spy_place_tile(game)
    app = App(starter=lambda _config: game)
    app.manager.switch_to(ScreenId.GAME, game)
    screen = app.manager.current_screen

    assert app.step(events=[]) is True
    resize = pygame.event.Event(
        pygame.VIDEORESIZE,
        {"size": (1600, 1000), "w": 1600, "h": 1000},
    )
    assert app.step(events=[resize]) is True

    layout = compute_layout((1600, 1000))
    slot = rack_slots(layout, app.theme.gap)[0]
    cell = cell_rect(layout, 4, 4)
    click(screen, slot.center)
    release(screen, slot.center)
    assert screen.selected_index == 0
    click(screen, cell.center)
    assert place_calls == [(0, (4, 4), None)]
    assert game.board.tile_at((4, 4)) == tile
    assert game.current_player.rack == []


@pytest.mark.parametrize("mode", ["click", "drag"])
@pytest.mark.parametrize("cancel_key", ["escape", "right"])
def test_game_screen_cancel_then_release_on_board_cell_places_nothing(mode, cancel_key):
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    place_calls = spy_place_tile(game)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    cell = cell_rect(layout, 4, 4)
    before = snapshot_game(game)

    if mode == "click":
        click_slot(screen, slot)
    else:
        click(screen, slot.center)
        assert screen.dragging is True
    if cancel_key == "escape":
        screen.handle_event(keydown(pygame.K_ESCAPE))
    else:
        click(screen, slot.center, button=3)

    assert screen.selected_index is None
    assert screen.dragging is False
    release(screen, cell.center)

    assert place_calls == []
    assert snapshot_game(game) == before
    assert screen.selected_index is None


def test_game_screen_return_space_other_keys_and_buttons_do_nothing():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    place_calls = spy_place_tile(game)
    screen, theme, _assets, switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    before = snapshot_game(game)

    screen.handle_event(keydown(pygame.K_RETURN))
    screen.handle_event(keydown(pygame.K_SPACE))
    screen.handle_event(keydown(pygame.K_a))
    click(screen, slot.center, button=2)
    release(screen, slot.center, button=2)
    click(screen, slot.center, button=4)
    release(screen, slot.center, button=4)

    assert screen.selected_index is None
    assert screen.dragging is False
    assert place_calls == []
    assert snapshot_game(game) == before
    assert switches == []


def test_game_screen_color_tile_with_no_legal_square_selects_silently():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile], board=blocked_board())
    place_calls = spy_place_tile(game)
    screen, theme, _assets, _switches = make_render_screen()
    surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    before = snapshot_game(game)

    click(screen, slot.center)
    release(screen, slot.center)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert screen.selected_index == 0
    assert screen.dragging is False
    assert place_calls == []
    assert snapshot_game(game) == before
    assert_status_text(surface, theme, layout, "Alice's turn")


def test_game_screen_illegal_click_keeps_selection_and_unchanged_state():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile], board=blocked_board())
    place_calls = spy_place_tile(game)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    illegal_cell = cell_rect(layout, 0, 0)
    click_slot(screen, slot)
    before = snapshot_game(game)

    click(screen, illegal_cell.center)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert screen.selected_index == 0
    assert screen.dragging is False
    assert place_calls == []
    assert snapshot_game(game) == before
    assert_status_text(surface, theme, layout, "Illegal placement.")


def test_game_screen_illegal_drop_keeps_selection_ends_drag_and_unchanged_state():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile], board=blocked_board())
    place_calls = spy_place_tile(game)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    illegal_cell = cell_rect(layout, 0, 0)
    before = snapshot_game(game)

    click(screen, slot.center)
    motion(screen, illegal_cell.center)
    release(screen, illegal_cell.center)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert screen.selected_index == 0
    assert screen.dragging is False
    assert place_calls == []
    assert snapshot_game(game) == before
    assert_status_text(surface, theme, layout, "Illegal placement.")


def test_game_screen_board_press_with_nothing_selected_is_silent():
    game = make_placement_game()
    place_calls = spy_place_tile(game)
    screen, theme, _assets, _switches = make_render_screen()
    surface, layout = enter_and_draw(screen, game)
    before = snapshot_game(game)

    click(screen, cell_rect(layout, 4, 4).center)
    screen.draw(surface, layout)

    assert screen.selected_index is None
    assert screen.dragging is False
    assert place_calls == []
    assert snapshot_game(game) == before
    assert_status_text(surface, theme, layout, "Alice's turn")


def test_game_screen_paid_move_on_board_legal_cell_holds_pending_payment():
    first = Tile(Color.YELLOW, Shape.FEATHER)
    second = Tile(Color.YELLOW, Shape.TURTLE)
    game = make_placement_game(
        rack_tiles=[first, second],
        pool_tiles=[Tile(Color.RED, Shape.FLOWER)],
    )
    game.place_tile(0, (4, 4))
    assert game.board.can_place(second, (4, 5))
    assert game.is_next_move_free is False
    place_calls = spy_place_tile(game)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    click_slot(screen, slot)
    before = snapshot_game(game)

    click(screen, cell_rect(layout, 4, 5).center)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert screen.pending_action == PendingPlacement(0, (4, 5))
    assert screen.selected_index == 0
    assert screen.dragging is False
    assert place_calls == []
    assert snapshot_game(game) == before
    assert_status_text(surface, theme, layout, "Alice's turn")
    player = game.current_player
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            (f"1 Sunstone (have {player.sunstones})", False),
            (f"2 Halfstones (have {player.halfstones})", False),
            ("Cancel", True),
        ],
    )


class RaisingPlacementGame:
    def __init__(self, rack, message):
        self.board = Board()
        self.current_player = make_player("Alice", rack=rack)
        self.players = [self.current_player, make_player("Bob")]
        self.game_over = False
        self.outcome = None
        self.is_next_move_free = True
        self.free_moves_remaining = 0
        self.wind_buyback_cost = 3
        self.can_undo = False
        self.message = message
        self.calls = []

    def place_tile(self, index, pos, payment=None):
        self.calls.append((index, pos, payment))
        raise ValueError(self.message)

    def end_turn(self):
        return None

    def exchange_tiles(self, indices, payment=None):
        return None

    def available_payments(self):
        return ()

    def play_wind_tile(self, index, source, dest, payment=None):
        return None

    def buy_back_wind(self):
        return None

    def can_buy_back_wind(self):
        return False

    def undo(self):
        return False

    def resign(self):
        return None


@pytest.mark.parametrize(
    ("message", "expected"), [("boom", "boom"), ("", "Illegal placement.")]
)
def test_game_screen_place_tile_value_error_shows_message_keeps_selection_and_ends_drag(
    message, expected
):
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = RaisingPlacementGame([tile], message)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    cell = cell_rect(layout, 4, 4)

    click(screen, slot.center)
    motion(screen, cell.center)
    release(screen, cell.center)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert screen.selected_index == 0
    assert screen.dragging is False
    assert game.calls == [(0, (4, 4), None)]
    assert_status_text(surface, theme, layout, expected)


def test_game_screen_feedback_expires_after_two_seconds():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile], board=blocked_board())
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    click_slot(screen, slot)
    click(screen, cell_rect(layout, 0, 0).center)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Illegal placement.")

    screen.update(1.0)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Illegal placement.")

    screen.update(1.0)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Alice's turn")


def test_game_screen_new_rejection_resets_feedback_timer():
    tiles = [
        Tile(Color.YELLOW, Shape.FEATHER),
        WIND_TILE,
    ]
    game = make_placement_game(rack_tiles=tiles, board=blocked_board())
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)
    click_slot(screen, slots[0])
    click(screen, slots[1].center)
    screen.update(1.5)
    click(screen, cell_rect(layout, 0, 0).center)
    screen.update(1.0)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Illegal placement.")

    screen.update(1.0)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Alice's turn")


def test_game_screen_successful_placement_clears_feedback():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    place_calls = spy_place_tile(game)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    click_slot(screen, slot)
    click(screen, cell_rect(layout, 0, 0).center)
    assert screen.selected_index == 0

    click(screen, cell_rect(layout, 4, 4).center)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert place_calls == [(0, (4, 4), None)]
    assert game.board.tile_at((4, 4)) == tile
    assert game.current_player.rack == []
    assert screen.selected_index is None
    assert_status_text(surface, theme, layout, "Alice's turn")


def test_game_screen_cancel_clears_feedback():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile], board=blocked_board())
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    click_slot(screen, slot)
    click(screen, cell_rect(layout, 0, 0).center)

    screen.handle_event(keydown(pygame.K_ESCAPE))
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert screen.selected_index is None
    assert_status_text(surface, theme, layout, "Alice's turn")


def test_game_screen_deselect_clears_feedback():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile], board=blocked_board())
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    click_slot(screen, slot)
    click(screen, cell_rect(layout, 0, 0).center)

    click(screen, slot.center)
    release(screen, slot.center)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert screen.selected_index is None
    assert_status_text(surface, theme, layout, "Alice's turn")


def test_game_screen_selection_switch_clears_feedback():
    tiles = [
        Tile(Color.YELLOW, Shape.FEATHER),
        Tile(Color.NAVY, Shape.TURTLE),
    ]
    game = make_placement_game(rack_tiles=tiles, board=blocked_board())
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)
    click_slot(screen, slots[0])
    click(screen, cell_rect(layout, 0, 0).center)

    click(screen, slots[1].center)
    release(screen, slots[1].center)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert screen.selected_index == 1
    assert_status_text(surface, theme, layout, "Alice's turn")


def test_game_screen_no_game_ignores_mouse_motion_press_release_and_escape():
    screen, theme, _assets, switches = make_render_screen()
    screen.enter(None)
    surface, layout = draw_screen(screen)
    slot = rack_slots(layout, theme.gap)[0]
    cell = cell_rect(layout, 4, 4)

    click(screen, slot.center)
    motion(screen, cell.center)
    release(screen, cell.center)
    click(screen, cell.center)
    screen.handle_event(keydown(pygame.K_ESCAPE))
    screen.draw(surface, layout)

    assert screen.selected_index is None
    assert screen.dragging is False
    assert switches == []
    assert_status_text(surface, theme, layout, "")


def test_game_screen_game_over_ignores_mouse_motion_press_release_and_escape():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    game._outcome = Outcome(game.players[0], EndReason.IMMEDIATE_WIN)
    place_calls = spy_place_tile(game)
    screen, theme, _assets, switches = make_render_screen()
    surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    cell = cell_rect(layout, 4, 4)
    before = snapshot_game(game)

    click(screen, slot.center)
    motion(screen, cell.center)
    release(screen, cell.center)
    click(screen, cell.center)
    screen.handle_event(keydown(pygame.K_RETURN))
    screen.handle_event(keydown(pygame.K_SPACE))
    screen.handle_event(keydown(pygame.K_ESCAPE))
    screen.draw(surface, layout)

    assert screen.selected_index is None
    assert screen.dragging is False
    assert screen.pending_action is None
    assert screen.wind_index is None
    assert screen.wind_source is None
    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()
    assert screen._feedback_text == ""
    assert place_calls == []
    assert snapshot_game(game) == before
    assert switches == []
    assert screen._overlay_visible() is True
    assert_status_text(surface, theme, layout, "Alice wins", dimmed=True)
    assert surface.get_at(
        screen._overlay_card_rect(layout).center
    )[:3] == theme.background


def test_game_screen_window_focus_lost_cancels_drag_and_clears_selection():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    place_calls = spy_place_tile(game)
    screen, theme, _assets, switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    cell = cell_rect(layout, 4, 4)
    before = snapshot_game(game)

    click(screen, slot.center)
    assert screen.selected_index == 0
    assert screen.dragging is True
    screen.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))
    assert screen.selected_index is None
    assert screen.dragging is False
    release(screen, cell.center)

    assert place_calls == []
    assert snapshot_game(game) == before
    assert switches == []


def test_game_screen_window_focus_lost_clears_state_before_game_over_return():
    game = make_placement_game()
    game._outcome = Outcome(game.players[0], EndReason.IMMEDIATE_WIN)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(game)
    screen.selected_index = 0
    screen.dragging = True
    screen._pressed_was_selected = True

    screen.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))

    assert screen.selected_index is None
    assert screen.dragging is False
    assert screen._pressed_was_selected is False


def test_game_screen_caches_scaled_tile_surfaces_across_frames(monkeypatch):
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    board = Board()
    board.seed((0, 0), Tile(Color.NAVY, Shape.TURTLE))
    game = make_placement_game(rack_tiles=[tile], board=board)
    screen, theme, _assets, _switches = make_render_screen()
    layout = compute_layout((1600, 1000))
    screen.enter(game)
    screen.layout_changed(layout)
    slot = rack_slots(layout, theme.gap)[0]
    cell = cell_rect(layout, 4, 4)
    click_slot(screen, slot)
    motion(screen, cell.center)
    original = pygame.transform.smoothscale
    calls = []

    def counting_smoothscale(image, size):
        calls.append((image, tuple(size)))
        return original(image, size)

    monkeypatch.setattr(
        pygame.transform, "smoothscale", counting_smoothscale
    )
    surface = pygame.Surface((1600, 1000))
    screen.draw(surface, layout)
    first_count = len(calls)
    assert first_count > 0

    screen.draw(surface, layout)
    assert len(calls) == first_count

    new_layout = compute_layout((1200, 800))
    screen.draw(pygame.Surface((1200, 800)), new_layout)
    assert len(calls) > first_count


@pytest.mark.parametrize("size", [(800, 600), (1200, 800), (1600, 1000)])
def test_game_screen_opening_board_highlights_only_moon_square(size):
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game, size)
    slot = rack_slots(layout, theme.gap)[0]
    click_slot(screen, slot)
    surface = pygame.Surface(size)
    screen.draw(surface, layout)

    for row in range(9):
        for col in range(9):
            rect = cell_rect(layout, row, col)
            highlighted = surface.get_at(rect.topleft)[:3] == theme.accent
            assert highlighted is ((row, col) == (4, 4))


def test_game_screen_legal_highlights_match_board_can_place_and_exclude_occupied():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    board = Board()
    board.seed((4, 4), Tile(Color.YELLOW, Shape.TURTLE))
    board.seed((4, 5), Tile(Color.RED, Shape.FLOWER))
    board.seed((0, 0), Tile(Color.NAVY, Shape.TURTLE))
    game = make_placement_game(rack_tiles=[tile], board=board)
    expected = {
        (row, col)
        for row in range(9)
        for col in range(9)
        if board.tile_at((row, col)) is None and board.can_place(tile, (row, col))
    }
    assert expected
    screen, theme, _assets, _switches = make_render_screen()
    baseline, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    click_slot(screen, slot)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    for row in range(9):
        for col in range(9):
            pos = (row, col)
            rect = cell_rect(layout, row, col)
            if pos in expected:
                assert_outline(surface, rect, theme, width=3)
                assert_interior_unchanged(surface, baseline, rect, inset=3)
            else:
                assert surface.get_at(rect.topleft)[:3] != theme.accent
            if board.tile_at(pos) is not None:
                assert pos not in expected
                assert surface.get_at(rect.topleft)[:3] != theme.accent


def test_game_screen_selected_rack_slot_outline_width_four():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    screen, theme, _assets, _switches = make_render_screen()
    unselected_surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]

    click_slot(screen, slot)
    selected_surface = pygame.Surface(layout.window_size)
    screen.draw(selected_surface, layout)

    assert_outline(selected_surface, slot, theme, width=4)
    assert_interior_unchanged(
        selected_surface, unselected_surface, slot, inset=4
    )


def test_game_screen_blocked_color_tile_selects_with_zero_highlights():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile], board=blocked_board())
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]

    click_slot(screen, slot)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert screen.selected_index == 0
    for row in range(9):
        for col in range(9):
            rect = cell_rect(layout, row, col)
            assert surface.get_at(rect.topleft)[:3] != theme.accent


@pytest.mark.parametrize("mode", ["drag", "click"])
@pytest.mark.parametrize("size", [(800, 600), (1200, 800), (1600, 1000)])
def test_game_screen_hover_preview_on_legal_cell_in_drag_and_click_modes(mode, size):
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    screen, theme, assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game, size)
    slot = rack_slots(layout, theme.gap)[0]
    cell = cell_rect(layout, 4, 4)

    if mode == "drag":
        click(screen, slot.center)
        assert screen.dragging is True
    else:
        click_slot(screen, slot)
        assert screen.dragging is False
    motion(screen, cell.center)
    surface = pygame.Surface(size)
    screen.draw(surface, layout)

    assert surface.get_at(cell.center)[:3] == scaled_center(
        assets.tile(tile), cell, theme.background
    )
    assert surface.get_at(cell.topleft)[:3] == theme.accent
    assert surface.get_at(slot.center)[:3] == scaled_center(
        assets.tile(tile), slot, theme.background
    )


@pytest.mark.parametrize("mode", ["drag", "click"])
def test_game_screen_hover_illegal_cell_draws_no_preview(mode):
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    screen, theme, assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    illegal_cell = cell_rect(layout, 0, 0)

    if mode == "drag":
        click(screen, slot.center)
    else:
        click_slot(screen, slot)
    motion(screen, illegal_cell.center)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert surface.get_at(illegal_cell.center)[:3] == scaled_center(
        assets.sun_square(), illegal_cell, theme.background
    )
    assert surface.get_at(illegal_cell.center)[:3] != scaled_center(
        assets.tile(tile), illegal_cell, theme.background
    )


@pytest.mark.parametrize("mode", ["drag", "click"])
def test_game_screen_hover_occupied_cell_draws_no_preview(mode):
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    occupied = Tile(Color.NAVY, Shape.TURTLE)
    board = Board()
    board.seed((0, 0), occupied)
    game = make_placement_game(rack_tiles=[tile], board=board)
    screen, theme, assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    cell = cell_rect(layout, 0, 0)

    if mode == "drag":
        click(screen, slot.center)
    else:
        click_slot(screen, slot)
    motion(screen, cell.center)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert surface.get_at(cell.center)[:3] == scaled_center(
        assets.tile(occupied), cell, theme.background
    )
    assert surface.get_at(cell.center)[:3] != scaled_center(
        assets.tile(tile), cell, theme.background
    )


def test_game_screen_hover_off_board_draws_no_preview():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile])
    screen, theme, assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    legal_cell = cell_rect(layout, 4, 4)

    click_slot(screen, slot)
    motion(screen, layout.panel_rect.center)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert surface.get_at(legal_cell.center)[:3] == scaled_center(
        assets.moon_square(), legal_cell, theme.background
    )
    assert surface.get_at(legal_cell.topleft)[:3] == theme.accent


def test_game_screen_enter_resets_input_state_and_keeps_cached_layout():
    tiles = [
        Tile(Color.YELLOW, Shape.FEATHER),
        WIND_TILE,
    ]
    game = make_placement_game(rack_tiles=tiles, board=blocked_board())
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game, (800, 600))
    slots = rack_slots(layout, theme.gap)
    click_slot(screen, slots[0])
    click(screen, cell_rect(layout, 0, 0).center)
    assert screen.selected_index == 0

    screen.enter(game)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert screen.selected_index is None
    assert screen.dragging is False
    assert_status_text(surface, theme, layout, "Alice's turn")
    click(screen, slots[0].center)
    assert screen.selected_index == 0


def test_game_screen_left_press_during_drag_and_outside_keeps_state():
    tiles = [
        Tile(Color.YELLOW, Shape.FEATHER),
        Tile(Color.NAVY, Shape.TURTLE),
    ]
    game = make_placement_game(rack_tiles=tiles)
    place_calls = spy_place_tile(game)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)
    cell = cell_rect(layout, 4, 4)
    before = snapshot_game(game)

    click(screen, slots[0].center)
    click(screen, slots[1].center)
    click(screen, cell.center)
    click(screen, layout.panel_rect.center)
    assert screen.selected_index == 0
    assert screen.dragging is True
    release(screen, slots[0].center)
    assert screen.selected_index == 0
    assert screen.dragging is False
    release(screen, cell.center)

    assert place_calls == []
    assert snapshot_game(game) == before
    assert screen.selected_index == 0


def make_fresh_exchange_game(rack_tiles=None, pool_tiles=None):
    if rack_tiles is None:
        rack_tiles = [
            Tile(Color.YELLOW, Shape.FEATHER),
            Tile(Color.NAVY, Shape.TURTLE),
            WIND_TILE,
        ]
    if pool_tiles is None:
        pool_tiles = [
            Tile(Color.RED, Shape.FLOWER),
            Tile(Color.GREEN, Shape.BIRD),
            Tile(Color.TEAL, Shape.GECKO),
            Tile(Color.PURPLE, Shape.BIRD),
        ]
    players = [
        make_player("Alice", rack=rack_tiles, pool=pool_tiles),
        make_player("Bob"),
    ]
    return Game(Board(), players, 0)


def make_second_placement_game(sunstones=0, halfstones=0):
    first = Tile(Color.YELLOW, Shape.FEATHER)
    second = Tile(Color.YELLOW, Shape.TURTLE)
    game = make_placement_game(
        rack_tiles=[first, second],
        pool_tiles=[Tile(Color.RED, Shape.FLOWER)],
    )
    game.place_tile(0, (4, 4))
    player = game.current_player
    player.sunstones = sunstones
    player.halfstones = halfstones
    return game


def make_second_exchange_game(sunstones=0, halfstones=0):
    tiles = [
        Tile(Color.YELLOW, Shape.FEATHER),
        Tile(Color.NAVY, Shape.TURTLE),
        Tile(Color.RED, Shape.BIRD),
    ]
    pool_tiles = [
        Tile(Color.RED, Shape.FLOWER),
        Tile(Color.GREEN, Shape.BIRD),
        Tile(Color.TEAL, Shape.GECKO),
        Tile(Color.PURPLE, Shape.BIRD),
    ]
    player = make_player(
        "Alice",
        rack=tiles,
        pool=pool_tiles,
        sunstones=sunstones,
        halfstones=halfstones,
    )
    game = Game(
        Board(), [player, make_player("Bob")], 0, rng=random.Random(7)
    )
    game.exchange_tiles([0])
    player.sunstones = sunstones
    player.halfstones = halfstones
    return game


def spy_exchange_tiles(game):
    calls = []
    original = game.exchange_tiles

    def exchange_tiles(indices, payment=None):
        calls.append((indices, payment))
        return original(indices, payment)

    game.exchange_tiles = exchange_tiles
    return calls


def spy_buy_back_wind(game):
    calls = []
    original = game.buy_back_wind

    def buy_back_wind():
        calls.append(())
        return original()

    game.buy_back_wind = buy_back_wind
    return calls


def spy_play_wind_tile(game):
    calls = []
    original = game.play_wind_tile

    def play_wind_tile(index, source, dest, payment=None):
        calls.append((index, source, dest, payment))
        return original(index, source, dest, payment)

    game.play_wind_tile = play_wind_tile
    return calls


def test_game_screen_buy_back_wind_calls_engine_and_preserves_selection():
    game = make_buyback_game(sunstones=5)
    buy_calls = spy_buy_back_wind(game)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    buttons = panel_button_rects(layout, theme)
    slot = rack_slots(layout, theme.gap)[0]
    click_slot(screen, slot)
    assert screen.selected_index == 0
    assert game.current_player.rack[0] == Tile(Color.YELLOW, Shape.FEATHER)
    before_sunstones = game.current_player.sunstones
    before_discard = list(game.wind_discard_pile)

    click_center(screen, buttons[3])

    assert buy_calls == [()]
    assert game.current_player.rack[-1] == WIND_TILE
    assert len(game.current_player.rack) == 2
    assert game.current_player.sunstones == before_sunstones - 3
    assert len(game.wind_discard_pile) == len(before_discard) - 1
    assert screen.selected_index == 0
    assert screen.dragging is False
    assert screen._feedback_text == ""
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_status_lines(
        surface, theme, layout, 2, ["Next move: Free", "Free moves: 1"]
    )

    bought_slot = rack_slots(layout, theme.gap)[1]
    click(screen, bought_slot.center)

    assert screen.wind_index == 1
    assert screen.selected_index == 1
    assert screen.dragging is False


def test_game_screen_buy_back_wind_repeated_buys():
    board = Board()
    board.seed((4, 4), Tile(Color.NAVY, Shape.TURTLE))
    alice = make_player(
        "Alice",
        rack=[WIND_TILE, WIND_TILE],
        pool=[Tile(Color.RED, Shape.FLOWER)],
        sunstones=6,
    )
    game = Game(board, [alice, make_player("Bob")], 0)
    game.play_wind_tile(0, (4, 4), (4, 5))
    game.play_wind_tile(0, (4, 5), (4, 6))
    assert len(game.wind_discard_pile) == 2
    buy_calls = spy_buy_back_wind(game)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    button = panel_button_rects(layout, theme)[3]

    click_center(screen, button)
    assert buy_calls == [()]
    assert len(game.current_player.rack) == 1
    assert len(game.wind_discard_pile) == 1
    assert game.current_player.sunstones == 3
    assert game.can_buy_back_wind() is True

    click_center(screen, button)
    assert buy_calls == [(), ()]
    assert game.current_player.rack == [WIND_TILE, WIND_TILE]
    assert game.wind_discard_pile == []
    assert game.current_player.sunstones == 0
    assert game.can_buy_back_wind() is False


def make_wind_game(rack_tiles=None, board=None, pool_tiles=None):
    if board is None:
        board = Board()
        board.seed((4, 4), Tile(Color.NAVY, Shape.TURTLE))
    if rack_tiles is None:
        rack_tiles = [WIND_TILE, Tile(Color.YELLOW, Shape.FEATHER)]
    if pool_tiles is None:
        pool_tiles = [Tile(Color.RED, Shape.FLOWER)]
    alice = make_player("Alice", rack=rack_tiles, pool=pool_tiles)
    return Game(board, [alice, make_player("Bob")], 0)


def make_paid_wind_game(sunstones=2, halfstones=2):
    board = Board()
    board.seed((4, 4), Tile(Color.RED, Shape.BIRD))
    alice = make_player(
        "Alice",
        rack=[Tile(Color.RED, Shape.FLOWER), WIND_TILE],
        pool=[Tile(Color.NAVY, Shape.TURTLE)],
    )
    game = Game(board, [alice, make_player("Bob")], 0)
    game.place_tile(0, (4, 5))
    alice.sunstones = sunstones
    alice.halfstones = halfstones
    return game


def expected_candidate_sources(board):
    sources = set()
    for row in range(9):
        for col in range(9):
            pos = (row, col)
            tile = board.tile_at(pos)
            if tile is None or tile.is_wind:
                continue
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                dest = (row + dr, col + dc)
                if (
                    0 <= dest[0] < 9
                    and 0 <= dest[1] < 9
                    and board.can_shift(pos, dest)
                ):
                    sources.add(pos)
                    break
    return sources


def expected_wind_destinations(board, source):
    row, col = source
    destinations = set()
    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        dest = (row + dr, col + dc)
        if (
            0 <= dest[0] < 9
            and 0 <= dest[1] < 9
            and board.can_shift(source, dest)
        ):
            destinations.add(dest)
    return destinations


def assert_board_wind_outlines(surface, baseline, layout, theme, expected):
    for row in range(9):
        for col in range(9):
            pos = (row, col)
            rect = cell_rect(layout, row, col)
            if pos in expected:
                assert_outline(surface, rect, theme, width=3)
                assert_interior_unchanged(surface, baseline, rect, inset=3)
            else:
                assert surface.get_at(rect.topleft)[:3] != theme.accent


def assert_blank_button(surface, theme, button):
    assert surface.get_at(button.topleft)[:3] == theme.background


def test_game_screen_wind_entry_selects_rack_tile_and_shows_cancel_panel():
    game = make_wind_game()
    screen, theme, _assets, _switches = make_render_screen()
    baseline, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)
    before = snapshot_game(game)

    click(screen, slots[0].center)

    assert screen.selected_index == 0
    assert screen.dragging is False
    assert screen._feedback_text == ""
    assert snapshot_game(game) == before
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_outline(surface, slots[0], theme, width=4)
    buttons = panel_row_rects(layout, theme)
    assert_panel_buttons_drawn(
        surface, theme, layout, [("Cancel", True)]
    )
    assert_blank_button(surface, theme, buttons[1])
    assert_blank_button(surface, theme, buttons[2])
    sources = expected_candidate_sources(game.board)
    assert sources == {(4, 4)}
    assert_board_wind_outlines(surface, baseline, layout, theme, sources)


@pytest.mark.parametrize(
    "case", ["empty-board", "no-legal-shift", "unaffordable-paid"]
)
def test_game_screen_wind_entry_refused_keeps_selection_state_and_feedback(
    case,
):
    if case == "empty-board":
        board = Board()
        rack_tiles = [Tile(Color.YELLOW, Shape.FEATHER), WIND_TILE]
        game = make_wind_game(rack_tiles=rack_tiles, board=board)
    elif case == "no-legal-shift":
        board = Board()
        board.seed((4, 4), WIND_TILE)
        rack_tiles = [Tile(Color.YELLOW, Shape.FEATHER), WIND_TILE]
        game = make_wind_game(rack_tiles=rack_tiles, board=board)
    else:
        board = Board()
        board.seed((4, 4), Tile(Color.RED, Shape.BIRD))
        alice = make_player(
            "Alice",
            rack=[
                Tile(Color.RED, Shape.FLOWER),
                Tile(Color.YELLOW, Shape.FEATHER),
                WIND_TILE,
            ],
            pool=[Tile(Color.NAVY, Shape.TURTLE)],
        )
        game = Game(board, [alice, make_player("Bob")], 0)
        game.place_tile(0, (4, 5))
        alice.sunstones = 0
        alice.halfstones = 0
    assert game.is_next_move_free is (case != "unaffordable-paid")
    if case == "unaffordable-paid":
        assert game.available_payments() == ()
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)
    click_slot(screen, slots[0])
    assert screen.selected_index == 0
    before = snapshot_game(game)

    click(screen, slots[1].center)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert screen.selected_index == 0
    assert screen.dragging is False
    assert screen._feedback_text == "No legal wind shift."
    assert snapshot_game(game) == before
    assert_status_text(surface, theme, layout, "No legal wind shift.")
    exchange_enabled = case != "unaffordable-paid"
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", True),
            ("Undo", game.can_undo),
            ("Exchange", exchange_enabled),
            ("Buy Wind (3)", False),
            ("Resign", True),
        ],
    )

    screen.update(1.0)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "No legal wind shift.")
    screen.update(1.0)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Alice's turn")


@pytest.mark.parametrize(
    "size", [(800, 600), (1200, 800), (1600, 1000)]
)
def test_game_screen_wind_highlights_sources_then_source_and_destinations(
    size,
):
    board = Board()
    source_a = (4, 4)
    source_c = (7, 7)
    tile = Tile(Color.NAVY, Shape.TURTLE)
    board.seed(source_a, tile)
    board.seed(source_c, Tile(Color.RED, Shape.FLOWER))
    board.seed((0, 0), tile)
    board.seed((0, 1), tile)
    board.seed((1, 0), tile)
    board.seed((6, 6), WIND_TILE)
    game = make_wind_game(rack_tiles=[WIND_TILE], board=board)
    screen, theme, _assets, _switches = make_render_screen()
    baseline, layout = enter_and_draw(screen, game, size)
    slots = rack_slots(layout, theme.gap)

    click(screen, slots[0].center)
    surface = pygame.Surface(size)
    screen.draw(surface, layout)
    sources = expected_candidate_sources(board)
    assert source_a in sources and source_c in sources
    assert (6, 6) not in sources
    assert_board_wind_outlines(surface, baseline, layout, theme, sources)
    assert surface.get_at(cell_rect(layout, 6, 6).topleft)[:3] != theme.accent

    click(screen, cell_rect(layout, *source_a).center)
    surface = pygame.Surface(size)
    screen.draw(surface, layout)
    destinations = expected_wind_destinations(board, source_a)
    assert destinations == {(3, 4), (5, 4), (4, 3), (4, 5)}
    expected_after_pick = {source_a} | destinations
    assert_board_wind_outlines(
        surface, baseline, layout, theme, expected_after_pick
    )
    assert surface.get_at(cell_rect(layout, *source_c).topleft)[:3] != (
        theme.accent
    )


@pytest.mark.parametrize(
    "size", [(800, 600), (1200, 800), (1600, 1000)]
)
def test_game_screen_wind_hover_previews_source_on_legal_destination_only(
    size,
):
    board = Board()
    source_tile = Tile(Color.NAVY, Shape.TURTLE)
    board.seed((4, 4), source_tile)
    game = make_wind_game(rack_tiles=[WIND_TILE], board=board)
    screen, theme, assets, _switches = make_render_screen()
    baseline, layout = enter_and_draw(screen, game, size)
    slots = rack_slots(layout, theme.gap)
    click(screen, slots[0].center)
    click(screen, cell_rect(layout, 4, 4).center)

    legal = cell_rect(layout, 4, 5)
    motion(screen, legal.center)
    surface = pygame.Surface(size)
    screen.draw(surface, layout)
    assert surface.get_at(legal.center)[:3] == scaled_center(
        assets.tile(source_tile), legal, theme.background
    )

    illegal = cell_rect(layout, 0, 0)
    motion(screen, illegal.center)
    surface = pygame.Surface(size)
    screen.draw(surface, layout)
    assert surface.get_at(illegal.center)[:3] == scaled_center(
        assets.sun_square(), illegal, theme.background
    )
    assert surface.get_at(illegal.center)[:3] != scaled_center(
        assets.tile(source_tile), illegal, theme.background
    )

    occupied = cell_rect(layout, 4, 4)
    motion(screen, occupied.center)
    surface = pygame.Surface(size)
    screen.draw(surface, layout)
    assert surface.get_at(occupied.center)[:3] == scaled_center(
        assets.tile(source_tile), occupied, theme.background
    )
    assert_interior_unchanged(surface, baseline, occupied, inset=3)


@pytest.mark.parametrize(
    ("message", "expected"),
    [("boom", "boom"), ("", "Cannot buy back wind.")],
)
def test_game_screen_buy_back_wind_value_error_shows_feedback_and_keeps_state(
    message, expected
):
    game = make_buyback_game(sunstones=5)

    def raising_buy_back_wind():
        raise ValueError(message)

    game.buy_back_wind = raising_buy_back_wind
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    button = panel_button_rects(layout, theme)[3]
    before = snapshot_game(game)

    click_center(screen, button)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert snapshot_game(game) == before
    assert screen._feedback_text == expected
    assert_status_text(surface, theme, layout, expected)


def test_game_screen_end_turn_button_rotates_refills_rack_and_clears_selection():
    board = Board()
    board.seed((4, 4), Tile(Color.RED, Shape.BIRD))
    alice_tile = Tile(Color.YELLOW, Shape.FEATHER)
    pool_tiles = [
        Tile(Color.RED, Shape.FLOWER),
        Tile(Color.NAVY, Shape.TURTLE),
        Tile(Color.GREEN, Shape.BIRD),
        Tile(Color.TEAL, Shape.GECKO),
    ]
    bob_tile = Tile(Color.NAVY, Shape.BIRD)
    alice = make_player(
        "Alice",
        rack=[alice_tile],
        pool=pool_tiles,
        sunstones=5,
        halfstones=5,
    )
    bob = make_player("Bob", rack=[bob_tile])
    game = Game(board, [alice, bob], 0)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    occupied_cell = cell_rect(layout, 4, 4)
    end_turn_button = panel_button_rects(layout, theme)[0]
    old_pool = list(alice.pool)

    click_slot(screen, slot)
    click(screen, occupied_cell.center)
    assert screen.selected_index == 0
    assert screen._feedback_text == "Illegal placement."

    click_center(screen, end_turn_button)

    assert game.current_player is bob
    assert alice.pool == []
    assert alice.rack == [alice_tile] + list(reversed(old_pool))
    assert alice.sunstones == 3
    assert alice.halfstones == 5
    assert screen.selected_index is None
    assert screen.dragging is False
    assert screen._feedback_text == ""
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Bob's turn")
    assert_status_lines(
        surface, theme, layout, 2, ["Next move: Free", ""]
    )


def test_game_screen_exchange_mode_toggles_selects_wind_and_confirms():
    game = make_fresh_exchange_game()
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)
    rows = panel_row_rects(layout, theme)

    click_slot(screen, slots[0])
    assert screen.selected_index == 0
    click_center(screen, rows[1])
    assert screen.exchange_mode is True
    assert screen.exchange_selection == set()
    assert screen.selected_index is None
    assert screen.dragging is False

    click(screen, slots[0].center)
    assert screen.exchange_selection == {0}
    click(screen, slots[0].center)
    assert screen.exchange_selection == set()

    before = snapshot_game(game)
    click(screen, cell_rect(layout, 4, 4).center)
    assert screen.exchange_selection == set()
    assert snapshot_game(game) == before

    for index in (0, 1, 2):
        click(screen, slots[index].center)
    assert screen.exchange_selection == {0, 1, 2}
    assert screen.selected_index is None
    assert screen.dragging is False

    old_rack = list(game.current_player.rack)
    old_pool = list(game.current_player.pool)
    exchange_calls = spy_exchange_tiles(game)
    click_center(screen, rows[0])

    assert exchange_calls == [((0, 1, 2), None)]
    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()
    assert game.current_player.rack == list(reversed(old_pool[-3:]))
    assert Counter(game.current_player.pool) == Counter(
        old_pool[:-3] + old_rack
    )


@pytest.mark.parametrize("cancel_method", ["button", "escape", "right"])
def test_game_screen_exchange_cancel_exits_and_clears_selection(cancel_method):
    game = make_fresh_exchange_game()
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)
    rows = panel_row_rects(layout, theme)
    click_center(screen, rows[1])
    click(screen, slots[0].center)
    click(screen, slots[1].center)
    assert screen.exchange_selection == {0, 1}
    before = snapshot_game(game)

    if cancel_method == "button":
        click_center(screen, rows[1])
    elif cancel_method == "escape":
        screen.handle_event(keydown(pygame.K_ESCAPE))
    else:
        click(screen, slots[0].center, button=3)

    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()
    assert screen.selected_index is None
    assert screen.dragging is False
    assert snapshot_game(game) == before


def test_game_screen_exchange_selection_capped_at_pool_size():
    rack_tiles = [
        Tile(Color.YELLOW, Shape.FEATHER),
        Tile(Color.NAVY, Shape.TURTLE),
        WIND_TILE,
        Tile(Color.RED, Shape.BIRD),
    ]
    pool_tiles = [
        Tile(Color.GREEN, Shape.BIRD),
        Tile(Color.TEAL, Shape.GECKO),
    ]
    game = make_fresh_exchange_game(
        rack_tiles=rack_tiles, pool_tiles=pool_tiles
    )
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)
    rows = panel_row_rects(layout, theme)
    click_center(screen, rows[1])

    for index in range(4):
        click(screen, slots[index].center)
    assert screen.exchange_selection == {0, 1}
    assert screen._feedback_text == "Not enough tiles in pool."
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Not enough tiles in pool.")
    screen.update(2.0)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Alice's turn")

    click(screen, slots[0].center)
    assert screen.exchange_selection == {1}
    click(screen, slots[2].center)
    assert screen.exchange_selection == {1, 2}


@pytest.mark.parametrize(
    "case", ["empty-rack", "empty-pool", "unaffordable-paid"]
)
def test_game_screen_exchange_button_disabled(case):
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    if case == "empty-rack":
        players = [
            make_player("Alice", rack=[], pool=[tile]),
            make_player("Bob"),
        ]
        game = Game(Board(), players, 0)
    elif case == "empty-pool":
        players = [
            make_player("Alice", rack=[tile], pool=[]),
            make_player("Bob"),
        ]
        game = Game(Board(), players, 0)
    else:
        game = make_second_placement_game(0, 0)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    rows = panel_row_rects(layout, theme)
    before = snapshot_game(game)

    click_center(screen, rows[1])

    assert screen.exchange_mode is False
    assert snapshot_game(game) == before
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", True),
            ("Undo", game.can_undo),
            ("Exchange", False),
            ("Buy Wind (3)", False),
            ("Resign", True),
        ],
    )


def test_game_screen_confirm_disabled_without_exchange_selection():
    game = make_fresh_exchange_game()
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    rows = panel_row_rects(layout, theme)
    click_center(screen, rows[1])
    before = snapshot_game(game)

    click_center(screen, rows[0])

    assert screen.exchange_mode is True
    assert screen.exchange_selection == set()
    assert snapshot_game(game) == before
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_panel_buttons_drawn(
        surface, theme, layout, [("Confirm", False), ("Cancel", True)]
    )


@pytest.mark.parametrize(
    ("payment_name", "expected_payment", "sunstones", "halfstones"),
    [
        ("sunstone", Payment.SUNSTONE, 1, 0),
        ("halfstone", Payment.HALFSTONES, 0, 2),
    ],
)
@pytest.mark.parametrize("mode", ["click", "drag"])
def test_game_screen_paid_placement_with_each_payment(
    payment_name, expected_payment, sunstones, halfstones, mode
):
    game = make_second_placement_game(sunstones, halfstones)
    expected_game = make_second_placement_game(sunstones, halfstones)
    place_calls = spy_place_tile(game)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    cell = cell_rect(layout, 4, 5)
    rows = panel_row_rects(layout, theme)

    if mode == "click":
        click_slot(screen, slot)
        click(screen, cell.center)
    else:
        click(screen, slot.center)
        motion(screen, cell.center)
        release(screen, cell.center)
    assert screen.pending_action == PendingPlacement(0, (4, 5))
    assert screen.dragging is False
    assert place_calls == []

    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    player = game.current_player
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            (f"1 Sunstone (have {player.sunstones})", sunstones >= 1),
            (f"2 Halfstones (have {player.halfstones})", halfstones >= 2),
            ("Cancel", True),
        ],
    )

    payment_row = 0 if payment_name == "sunstone" else 1
    click_center(screen, rows[payment_row])
    expected_game.place_tile(0, (4, 5), payment=expected_payment)

    assert place_calls == [(0, (4, 5), expected_payment)]
    assert screen.pending_action is None
    assert screen.selected_index is None
    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()
    assert snapshot_game(game) == snapshot_game(expected_game)


@pytest.mark.parametrize(
    ("payment_name", "expected_payment", "sunstones", "halfstones"),
    [
        ("sunstone", Payment.SUNSTONE, 1, 0),
        ("halfstone", Payment.HALFSTONES, 0, 2),
    ],
)
def test_game_screen_paid_exchange_with_each_payment(
    payment_name, expected_payment, sunstones, halfstones
):
    game = make_second_exchange_game(sunstones, halfstones)
    expected_game = make_second_exchange_game(sunstones, halfstones)
    exchange_calls = spy_exchange_tiles(game)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    rows = panel_row_rects(layout, theme)
    slots = rack_slots(layout, theme.gap)

    click_center(screen, rows[1])
    click(screen, slots[0].center)
    click(screen, slots[1].center)
    assert screen.exchange_selection == {0, 1}
    click_center(screen, rows[0])

    assert screen.pending_action == PendingExchange((0, 1))
    assert screen.exchange_selection == {0, 1}
    assert exchange_calls == []

    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    player = game.current_player
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            (f"1 Sunstone (have {player.sunstones})", sunstones >= 1),
            (f"2 Halfstones (have {player.halfstones})", halfstones >= 2),
            ("Cancel", True),
        ],
    )

    payment_row = 0 if payment_name == "sunstone" else 1
    click_center(screen, rows[payment_row])
    expected_game.exchange_tiles((0, 1), payment=expected_payment)

    assert exchange_calls == [((0, 1), expected_payment)]
    assert screen.pending_action is None
    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()
    assert screen.selected_index is None
    assert snapshot_game(game) == snapshot_game(expected_game)


@pytest.mark.parametrize("cancel_method", ["button", "escape", "right"])
def test_game_screen_payment_cancel_clears_placement_selection(cancel_method):
    game = make_second_placement_game(1, 2)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    click_slot(screen, slot)
    click(screen, cell_rect(layout, 4, 5).center)
    assert screen.pending_action == PendingPlacement(0, (4, 5))
    before = snapshot_game(game)

    if cancel_method == "button":
        click_center(screen, pending_payment_rects(layout, theme)[2])
    elif cancel_method == "escape":
        screen.handle_event(keydown(pygame.K_ESCAPE))
    else:
        click(screen, cell_rect(layout, 4, 4).center, button=3)

    assert screen.pending_action is None
    assert screen.selected_index is None
    assert screen.dragging is False
    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()
    assert snapshot_game(game) == before
    assert game.current_player.sunstones == 1
    assert game.current_player.halfstones == 2


@pytest.mark.parametrize("cancel_method", ["button", "escape", "right"])
def test_game_screen_payment_cancel_clears_exchange_selection(cancel_method):
    game = make_second_exchange_game(1, 2)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    rows = panel_row_rects(layout, theme)
    slots = rack_slots(layout, theme.gap)
    click_center(screen, rows[1])
    click(screen, slots[0].center)
    click(screen, slots[1].center)
    click_center(screen, rows[0])
    assert screen.pending_action == PendingExchange((0, 1))
    before = snapshot_game(game)

    if cancel_method == "button":
        click_center(screen, pending_payment_rects(layout, theme)[2])
    elif cancel_method == "escape":
        screen.handle_event(keydown(pygame.K_ESCAPE))
    else:
        click(screen, cell_rect(layout, 4, 4).center, button=3)

    assert screen.pending_action is None
    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()
    assert screen.selected_index is None
    assert snapshot_game(game) == before
    assert game.current_player.sunstones == 1
    assert game.current_player.halfstones == 2


def test_game_screen_unaffordable_pending_payment_disables_choices():
    game = make_second_placement_game(0, 1)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    rows = panel_row_rects(layout, theme)
    click_slot(screen, slot)
    click(screen, cell_rect(layout, 4, 5).center)
    assert screen.pending_action == PendingPlacement(0, (4, 5))

    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("1 Sunstone (have 0)", False),
            ("2 Halfstones (have 1)", False),
            ("Cancel", True),
        ],
    )
    before = snapshot_game(game)
    click_center(screen, rows[0])
    click_center(screen, rows[1])
    assert screen.pending_action == PendingPlacement(0, (4, 5))
    assert snapshot_game(game) == before
    click(screen, slot.center)
    release(screen, slot.center)
    click(screen, cell_rect(layout, 4, 4).center)
    assert screen.pending_action == PendingPlacement(0, (4, 5))
    assert screen.selected_index == 0
    assert screen.dragging is False
    assert snapshot_game(game) == before

    click_center(screen, pending_payment_rects(layout, theme)[2])
    assert screen.pending_action is None
    assert screen.selected_index is None
    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()
    assert snapshot_game(game) == before


def test_game_screen_payment_buttons_show_full_labels_at_minimum_size():
    game = make_second_placement_game(0, 0)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game, (800, 600))
    slot = rack_slots(layout, theme.gap)[0]
    click_slot(screen, slot)
    click(screen, cell_rect(layout, 4, 5).center)
    assert screen.pending_action == PendingPlacement(0, (4, 5))

    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    labels = [
        ("1 Sunstone (have 0)", False),
        ("2 Halfstones (have 0)", False),
        ("Cancel", True),
    ]
    for (label_text, _enabled), button in zip(
        labels, pending_payment_rects(layout, theme)
    ):
        assert any(
            theme.get_font(size).size(label_text)[0] <= button.width - 8
            for size in PANEL_FONT_SIZES
        )
    assert_panel_buttons_drawn(surface, theme, layout, labels)


def test_game_screen_status_lines_show_paid_and_free_moves():
    free_game = make_panel_game(2)
    free_game.grant_free_move()
    free_game.grant_free_move()
    screen, theme, _assets, _switches = make_render_screen()
    screen.enter(free_game)
    for size in [(800, 600), (1200, 800), (1600, 1000)]:
        layout = compute_layout(size)
        surface = pygame.Surface(size)
        screen.draw(surface, layout)
        assert_status_lines(
            surface,
            theme,
            layout,
            2,
            ["Next move: Free", "Free moves: 2"],
        )

    paid_game = make_second_placement_game(0, 0)
    screen.enter(paid_game)
    for size in [(800, 600), (1200, 800), (1600, 1000)]:
        layout = compute_layout(size)
        surface = pygame.Surface(size)
        screen.draw(surface, layout)
        assert_status_lines(
            surface, theme, layout, 2, ["Next move: Paid", ""]
        )


@pytest.mark.parametrize("finished", [False, True])
def test_game_screen_inactive_panel_buttons_disabled_and_ignore_clicks(
    finished,
):
    screen, theme, _assets, switches = make_render_screen()
    game = None
    if finished:
        game = make_panel_game(2)
        game._outcome = Outcome(game.players[0], EndReason.IMMEDIATE_WIN)
        screen.enter(game)
    else:
        screen.enter(None)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface((1200, 800))
    screen.draw(surface, layout)
    expected_buy_label = "Buy Wind" if game is None else "Buy Wind (3)"
    controls = [
        ("End Turn", False),
        ("Undo", False),
        ("Exchange", False),
        (expected_buy_label, False),
        ("Resign", False),
    ]
    if finished:
        assert_panel_buttons_drawn(surface, theme, layout, controls, dimmed=True)
    else:
        assert_panel_buttons_drawn(surface, theme, layout, controls)
    before = snapshot_game(game) if game is not None else None
    buttons = panel_button_rects(layout, theme)

    click_center(screen, buttons[0])
    click_center(screen, buttons[1])
    click_center(screen, buttons[2])
    click_center(screen, buttons[3])

    assert screen.pending_action is None
    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()
    if game is not None:
        assert snapshot_game(game) == before
    assert switches == []


def test_game_screen_player_blocks_do_not_move_when_payment_is_pending():
    game = make_second_placement_game(1, 0)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game, (800, 600))
    baseline = pygame.Surface(layout.window_size)
    screen.draw(baseline, layout)
    slot = rack_slots(layout, theme.gap)[0]
    click_slot(screen, slot)
    click(screen, cell_rect(layout, 4, 5).center)
    assert screen.pending_action is not None
    pending = pygame.Surface(layout.window_size)
    screen.draw(pending, layout)
    font_size = selected_panel_size(theme, layout, 2)
    blocks = player_block_rects(layout, theme, 2, font_size)
    for block in blocks:
        assert pygame.image.tobytes(
            baseline.subsurface(block), "RGB"
        ) == pygame.image.tobytes(pending.subsurface(block), "RGB")


class RaisingPaidPlacementGame:
    def __init__(self):
        self.board = Board()
        tile = Tile(Color.YELLOW, Shape.FEATHER)
        self.current_player = make_player("Alice", rack=[tile], sunstones=1)
        self.players = [self.current_player, make_player("Bob")]
        self.game_over = False
        self.outcome = None
        self.is_next_move_free = False
        self.free_moves_remaining = 0
        self.wind_buyback_cost = 3
        self.can_undo = False
        self.calls = []

    def place_tile(self, index, pos, payment=None):
        self.calls.append((index, pos, payment))
        raise ValueError("insufficient sunstones")

    def end_turn(self):
        return None

    def exchange_tiles(self, indices, payment=None):
        return None

    def available_payments(self):
        return (Payment.SUNSTONE,)

    def play_wind_tile(self, index, source, dest, payment=None):
        return None

    def buy_back_wind(self):
        return None

    def can_buy_back_wind(self):
        return False

    def undo(self):
        return False

    def resign(self):
        return None


def test_game_screen_rejected_payment_keeps_pending_state_and_feedback():
    game = RaisingPaidPlacementGame()
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    rows = panel_row_rects(layout, theme)
    click_slot(screen, slot)
    click(screen, cell_rect(layout, 4, 4).center)
    assert screen.pending_action == PendingPlacement(0, (4, 4))
    before = snapshot_game(game)

    click_center(screen, rows[0])

    assert game.calls == [(0, (4, 4), Payment.SUNSTONE)]
    assert screen.pending_action == PendingPlacement(0, (4, 4))
    assert screen.selected_index == 0
    assert screen.exchange_selection == set()
    assert snapshot_game(game) == before
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "insufficient sunstones")
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("1 Sunstone (have 1)", True),
            ("2 Halfstones (have 0)", False),
            ("Cancel", True),
        ],
    )

    click_center(screen, pending_payment_rects(layout, theme)[2])
    assert screen.pending_action is None
    assert screen.selected_index is None
    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()
    assert snapshot_game(game) == before


def test_game_screen_wind_repick_switches_clears_source_and_rejects_illegal():
    board = Board()
    source_a = (4, 4)
    source_c = (7, 7)
    board.seed(source_a, Tile(Color.NAVY, Shape.TURTLE))
    board.seed(source_c, Tile(Color.RED, Shape.FLOWER))
    game = make_wind_game(rack_tiles=[WIND_TILE], board=board)
    screen, theme, _assets, _switches = make_render_screen()
    baseline, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)
    before = snapshot_game(game)

    click(screen, slots[0].center)
    click(screen, cell_rect(layout, *source_a).center)
    assert screen.wind_source == source_a
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_board_wind_outlines(
        surface,
        baseline,
        layout,
        theme,
        {source_a} | expected_wind_destinations(board, source_a),
    )

    click(screen, cell_rect(layout, *source_c).center)
    assert screen.wind_source == source_c
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_board_wind_outlines(
        surface,
        baseline,
        layout,
        theme,
        {source_c} | expected_wind_destinations(board, source_c),
    )
    assert surface.get_at(cell_rect(layout, *source_a).topleft)[:3] != (
        theme.accent
    )

    click(screen, cell_rect(layout, *source_c).center)
    assert screen.wind_source is None
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_board_wind_outlines(
        surface,
        baseline,
        layout,
        theme,
        expected_candidate_sources(board),
    )

    click(screen, cell_rect(layout, *source_a).center)
    illegal_cell = cell_rect(layout, 0, 8)
    click(screen, illegal_cell.center)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert screen.wind_source == source_a
    assert screen.wind_index == 0
    assert screen.selected_index == 0
    assert screen.dragging is False
    assert screen.pending_action is None
    assert screen._feedback_text == "Illegal shift."
    assert snapshot_game(game) == before
    assert_status_text(surface, theme, layout, "Illegal shift.")
    assert_board_wind_outlines(
        surface,
        baseline,
        layout,
        theme,
        {source_a} | expected_wind_destinations(board, source_a),
    )
    assert_panel_buttons_drawn(
        surface, theme, layout, [("Cancel", True)]
    )


def test_game_screen_wind_ignores_drag_gestures_for_entry_source_and_dest():
    board = Board()
    board.seed((4, 4), Tile(Color.NAVY, Shape.TURTLE))
    game = make_wind_game(rack_tiles=[WIND_TILE], board=board)
    play_calls = spy_play_wind_tile(game)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    source = cell_rect(layout, 4, 4)
    dest = cell_rect(layout, 4, 5)

    click(screen, slot.center)
    motion(screen, source.center)
    release(screen, source.center)
    assert screen.wind_source is None
    assert screen.pending_action is None

    click(screen, source.center)
    assert screen.wind_source == (4, 4)
    motion(screen, dest.center)
    release(screen, dest.center)

    assert screen.wind_source == (4, 4)
    assert screen.pending_action is None
    assert screen.wind_index == 0
    assert play_calls == []


def test_game_screen_wind_rack_click_active_cancels_and_other_wind_switches():
    board = Board()
    board.seed((4, 4), Tile(Color.NAVY, Shape.TURTLE))
    game = make_wind_game(rack_tiles=[WIND_TILE, WIND_TILE], board=board)
    screen, theme, _assets, _switches = make_render_screen()
    baseline, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)
    before = snapshot_game(game)

    click(screen, slots[0].center)
    click(screen, cell_rect(layout, 4, 4).center)
    assert screen.wind_source == (4, 4)
    click(screen, slots[1].center)

    assert screen.wind_index == 1
    assert screen.selected_index == 1
    assert screen.wind_source is None
    assert screen.dragging is False
    assert screen._feedback_text == ""
    assert snapshot_game(game) == before
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_outline(surface, slots[1], theme, width=4)
    assert surface.get_at(slots[0].topleft)[:3] != theme.accent
    assert_board_wind_outlines(
        surface,
        baseline,
        layout,
        theme,
        expected_candidate_sources(board),
    )

    click(screen, slots[1].center)

    assert screen.wind_index is None
    assert screen.wind_source is None
    assert screen.selected_index is None
    assert screen.dragging is False
    assert snapshot_game(game) == before
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", True),
            ("Undo", game.can_undo),
            ("Exchange", True),
            ("Buy Wind (3)", False),
            ("Resign", True),
        ],
    )
    assert_board_wind_outlines(surface, baseline, layout, theme, set())
    assert surface.get_at(slots[1].topleft)[:3] != theme.accent


def test_game_screen_wind_colour_tile_click_exits_to_placement_selection():
    board = Board()
    board.seed((4, 4), Tile(Color.YELLOW, Shape.TURTLE))
    colour = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_wind_game(
        rack_tiles=[WIND_TILE, colour], board=board
    )
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)
    before = snapshot_game(game)

    click(screen, slots[0].center)
    click(screen, cell_rect(layout, 4, 4).center)
    assert screen.wind_index == 0
    assert screen.wind_source == (4, 4)
    click_slot(screen, slots[1])

    assert screen.wind_index is None
    assert screen.wind_source is None
    assert screen.selected_index == 1
    assert screen.dragging is False
    assert screen.pending_action is None
    assert snapshot_game(game) == before
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_outline(surface, slots[1], theme, width=4)
    assert surface.get_at(slots[0].topleft)[:3] != theme.accent
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", True),
            ("Undo", game.can_undo),
            ("Exchange", True),
            ("Buy Wind (3)", False),
            ("Resign", True),
        ],
    )
    for pos in ((3, 4), (5, 4), (4, 3), (4, 5)):
        assert_outline(
            surface, cell_rect(layout, *pos), theme, width=3
        )


def test_game_screen_wind_entry_closed_during_pending_payment():
    board = Board()
    board.seed((4, 4), Tile(Color.RED, Shape.BIRD))
    alice = make_player(
        "Alice",
        rack=[
            Tile(Color.RED, Shape.TURTLE),
            Tile(Color.RED, Shape.FLOWER),
            WIND_TILE,
        ],
        pool=[Tile(Color.NAVY, Shape.TURTLE)],
    )
    game = Game(board, [alice, make_player("Bob")], 0)
    game.place_tile(0, (4, 5))
    alice.sunstones = 1
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)
    click_slot(screen, slots[0])
    click(screen, cell_rect(layout, 4, 6).center)
    assert screen.pending_action == PendingPlacement(0, (4, 6))
    before = snapshot_game(game)

    click(screen, slots[1].center)

    assert screen.pending_action == PendingPlacement(0, (4, 6))
    assert screen.wind_index is None
    assert screen.selected_index == 0
    assert snapshot_game(game) == before


def test_game_screen_mouse_only_wind_play_moves_tile_and_clears_mode():
    board = Board()
    tile = Tile(Color.NAVY, Shape.TURTLE)
    board.seed((4, 4), tile)
    game = make_wind_game(rack_tiles=[WIND_TILE], board=board)
    play_calls = spy_play_wind_tile(game)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]

    click(screen, slot.center)
    click(screen, cell_rect(layout, 4, 4).center)
    click(screen, cell_rect(layout, 4, 5).center)

    assert play_calls == [(0, (4, 4), (4, 5), None)]
    assert game.board.tile_at((4, 5)) is tile
    assert game.board.tile_at((4, 4)) is None
    assert game.current_player.rack == []
    assert game.wind_discard_pile == [WIND_TILE]
    assert screen.selected_index is None
    assert screen.dragging is False
    assert screen.wind_index is None
    assert screen.wind_source is None
    assert screen.pending_action is None
    assert screen._feedback_text == ""
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Alice's turn")
    assert_status_lines(
        surface, theme, layout, 2, ["Next move: Free", "Free moves: 1"]
    )
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", True),
            ("Undo", game.can_undo),
            ("Exchange", False),
            ("Buy Wind (3)", False),
            ("Resign", True),
        ],
    )


def test_game_screen_wind_play_spending_granted_free_move_keeps_count():
    board = Board()
    board.seed((4, 4), Tile(Color.RED, Shape.BIRD))
    alice = make_player(
        "Alice",
        rack=[Tile(Color.RED, Shape.FLOWER), WIND_TILE],
        pool=[Tile(Color.NAVY, Shape.TURTLE)],
    )
    game = Game(board, [alice, make_player("Bob")], 0)
    game.place_tile(0, (4, 5))
    game.grant_free_move()
    game.grant_free_move()
    assert game.free_moves_remaining == 2
    play_calls = spy_play_wind_tile(game)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]

    click(screen, slot.center)
    click(screen, cell_rect(layout, 4, 4).center)
    click(screen, cell_rect(layout, 3, 4).center)

    assert play_calls == [(0, (4, 4), (3, 4), None)]
    assert game.free_moves_remaining == 2
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_status_lines(
        surface, theme, layout, 2, ["Next move: Free", "Free moves: 2"]
    )


@pytest.mark.parametrize(
    ("payment_name", "expected_payment", "sunstones", "halfstones"),
    [
        ("sunstone", Payment.SUNSTONE, 2, 3),
        ("halfstone", Payment.HALFSTONES, 3, 2),
    ],
)
def test_game_screen_paid_wind_waits_for_payment_and_applies_it(
    payment_name, expected_payment, sunstones, halfstones
):
    game = make_paid_wind_game(sunstones, halfstones)
    play_calls = spy_play_wind_tile(game)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    rows = panel_row_rects(layout, theme)
    source_rect = cell_rect(layout, 4, 4)
    dest_rect = cell_rect(layout, 3, 4)
    before = snapshot_game(game)

    click(screen, slot.center)
    click(screen, source_rect.center)
    click(screen, dest_rect.center)

    assert screen.pending_action == PendingWindAction(0, (4, 4), (3, 4))
    assert screen.wind_index == 0
    assert screen.wind_source == (4, 4)
    assert play_calls == []
    assert snapshot_game(game) == before
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    player = game.current_player
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            (f"1 Sunstone (have {player.sunstones})", sunstones >= 1),
            (f"2 Halfstones (have {player.halfstones})", halfstones >= 2),
            ("Cancel", True),
        ],
    )
    assert_outline(surface, source_rect, theme, width=3)
    assert_outline(surface, dest_rect, theme, width=3)

    payment_row = 0 if payment_name == "sunstone" else 1
    click_center(screen, rows[payment_row])

    assert play_calls == [(0, (4, 4), (3, 4), expected_payment)]
    assert screen.pending_action is None
    assert screen.wind_index is None
    assert screen.wind_source is None
    assert screen.selected_index is None
    assert screen.dragging is False
    assert screen._feedback_text == ""
    assert game.board.tile_at((3, 4)) == Tile(Color.RED, Shape.BIRD)
    assert game.board.tile_at((4, 4)) is None
    assert game.wind_discard_pile == [WIND_TILE]
    if expected_payment is Payment.SUNSTONE:
        assert player.sunstones == sunstones - 1
        assert player.halfstones == halfstones
    else:
        assert player.sunstones == sunstones
        assert player.halfstones == halfstones - 2
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Alice's turn")
    assert_status_lines(
        surface, theme, layout, 2, ["Next move: Free", "Free moves: 1"]
    )
    buy_enabled = player.sunstones >= game.wind_buyback_cost
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", True),
            ("Undo", game.can_undo),
            ("Exchange", False),
            ("Buy Wind (3)", buy_enabled),
            ("Resign", True),
        ],
    )


@pytest.mark.parametrize(
    ("message", "expected"), [("boom", "boom"), ("", "Illegal shift.")]
)
def test_game_screen_rejected_paid_wind_keeps_pending_action_and_feedback(
    message, expected
):
    game = make_paid_wind_game(2, 2)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    rows = panel_row_rects(layout, theme)
    click(screen, slot.center)
    click(screen, cell_rect(layout, 4, 4).center)
    click(screen, cell_rect(layout, 3, 4).center)
    pending = PendingWindAction(0, (4, 4), (3, 4))
    assert screen.pending_action == pending
    calls = []

    def raising_play_wind_tile(index, source, dest, payment=None):
        calls.append((index, source, dest, payment))
        raise ValueError(message)

    game.play_wind_tile = raising_play_wind_tile
    before = snapshot_game(game)

    click_center(screen, rows[0])
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert calls == [(0, (4, 4), (3, 4), Payment.SUNSTONE)]
    assert_pending_wind_state(screen, pending)
    assert snapshot_game(game) == before
    assert screen._feedback_text == expected
    assert_status_text(surface, theme, layout, expected)
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("1 Sunstone (have 2)", True),
            ("2 Halfstones (have 2)", True),
            ("Cancel", True),
        ],
    )


def assert_pending_wind_state(screen, pending):
    assert screen.pending_action == pending
    assert screen.wind_index == 0
    assert screen.wind_source == (4, 4)
    assert screen.selected_index == 0


@pytest.mark.parametrize(
    ("message", "expected"), [("boom", "boom"), ("", "Illegal shift.")]
)
def test_game_screen_rejected_free_wind_keeps_mode_and_source(
    message, expected
):
    board = Board()
    board.seed((4, 4), Tile(Color.NAVY, Shape.TURTLE))
    game = make_wind_game(rack_tiles=[WIND_TILE], board=board)
    calls = []

    def raising_play_wind_tile(index, source, dest, payment=None):
        calls.append((index, source, dest, payment))
        raise ValueError(message)

    game.play_wind_tile = raising_play_wind_tile
    screen, theme, _assets, _switches = make_render_screen()
    baseline, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    before = snapshot_game(game)

    click(screen, slot.center)
    click(screen, cell_rect(layout, 4, 4).center)
    click(screen, cell_rect(layout, 4, 5).center)
    motion(screen, layout.panel_rect.center)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert calls == [(0, (4, 4), (4, 5), None)]
    assert screen.pending_action is None
    assert screen.wind_index == 0
    assert screen.wind_source == (4, 4)
    assert screen.selected_index == 0
    assert screen.dragging is False
    assert snapshot_game(game) == before
    assert screen._feedback_text == expected
    assert_status_text(surface, theme, layout, expected)
    assert_panel_buttons_drawn(
        surface, theme, layout, [("Cancel", True)]
    )
    assert_outline(surface, slot, theme, width=4)
    assert_board_wind_outlines(
        surface,
        baseline,
        layout,
        theme,
        {(4, 4)} | expected_wind_destinations(board, (4, 4)),
    )


def test_game_screen_winning_wind_play_ends_game_and_disables_panel():
    board = Board()
    tile = Tile(Color.RED, Shape.BIRD)
    board.seed((4, 4), tile)
    alice = make_player("Alice", rack=[WIND_TILE], pool=[])
    game = Game(board, [alice, make_player("Bob")], 0)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]

    click(screen, slot.center)
    click(screen, cell_rect(layout, 4, 4).center)
    click(screen, cell_rect(layout, 4, 5).center)

    assert game.game_over is True
    assert game.outcome.winner is alice
    assert game.wind_discard_pile == [WIND_TILE]
    assert screen.wind_index is None
    assert screen.wind_source is None
    assert screen.selected_index is None
    assert screen.dragging is False
    assert screen.pending_action is None
    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Alice wins", dimmed=True)
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", False),
            ("Undo", False),
            ("Exchange", False),
            ("Buy Wind (3)", False),
            ("Resign", False),
        ],
        dimmed=True,
    )
    card = screen._overlay_card_rect(layout)
    assert surface.get_at(card.center)[:3] == theme.background
    assert surface.get_at((0, 0))[:3] == dimmed_color(theme.background)
    cell = cell_rect(layout, 0, 0)
    assert surface.get_at(cell.topleft)[:3] == dimmed_color(theme.text)


@pytest.mark.parametrize(
    "cancel_method", ["button", "escape", "right", "focus"]
)
@pytest.mark.parametrize(
    "stage", ["no-source", "source-picked", "payment-pending"]
)
def test_game_screen_wind_cancel_paths_at_each_stage(
    cancel_method, stage
):
    if stage == "payment-pending":
        game = make_paid_wind_game(2, 2)
    else:
        board = Board()
        board.seed((4, 4), Tile(Color.NAVY, Shape.TURTLE))
        game = make_wind_game(rack_tiles=[WIND_TILE], board=board)
    screen, theme, _assets, _switches = make_render_screen()
    baseline, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)
    rows = panel_row_rects(layout, theme)
    before = snapshot_game(game)

    click(screen, slots[0].center)
    if stage in ("source-picked", "payment-pending"):
        click(screen, cell_rect(layout, 4, 4).center)
    if stage == "payment-pending":
        click(screen, cell_rect(layout, 3, 4).center)
        assert screen.pending_action == PendingWindAction(
            0, (4, 4), (3, 4)
        )
    else:
        assert screen.pending_action is None
    assert screen.wind_index == 0

    if cancel_method == "button":
        cancel_button = (
            pending_payment_rects(layout, theme)[2]
            if stage == "payment-pending"
            else rows[0]
        )
        click_center(screen, cancel_button)
    elif cancel_method == "escape":
        screen.handle_event(keydown(pygame.K_ESCAPE))
    elif cancel_method == "right":
        click(screen, cell_rect(layout, 4, 4).center, button=3)
    else:
        screen.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))

    assert screen.pending_action is None
    assert screen.wind_index is None
    assert screen.wind_source is None
    assert screen.selected_index is None
    assert screen.dragging is False
    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()
    assert screen._feedback_text == ""
    assert snapshot_game(game) == before
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Alice's turn")
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", True),
            ("Undo", game.can_undo),
            ("Exchange", True),
            ("Buy Wind (3)", False),
            ("Resign", True),
        ],
    )
    assert_board_wind_outlines(surface, baseline, layout, theme, set())
    assert surface.get_at(slots[0].topleft)[:3] != theme.accent


def make_finished_game(players, winner, reason):
    game = Game(Board(), players, 0)
    game._outcome = Outcome(winner, reason)
    return game


def make_series_stub(game, **overrides):
    values = {
        "current_game": game,
        "wins": {player.name: 0 for player in game.players},
        "wins_needed": 2,
        "current_game_number": 1,
        "advance": lambda: None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def settle_game(game, winner_name=None, reason=EndReason.FORCED_PASS):
    winner = None
    if winner_name is not None:
        winner = next(
            player for player in game.players if player.name == winner_name
        )
    game._outcome = Outcome(winner, reason)
    return game


def make_invalid_series(game, case):
    series = make_series_stub(game)
    if case == "missing-wins":
        del series.wins
    elif case == "wins-not-dict":
        series.wins = []
    elif case == "wins-missing-player":
        series.wins = {"Alice": 0}
    elif case == "wins-extra-player":
        series.wins = {"Alice": 0, "Bob": 0, "Cara": 0}
    elif case == "wins-negative":
        series.wins = {"Alice": -1, "Bob": 0}
    elif case == "wins-bool":
        series.wins = {"Alice": True, "Bob": 0}
    elif case == "wins-str":
        series.wins = {"Alice": "0", "Bob": 0}
    elif case == "missing-wins-needed":
        del series.wins_needed
    elif case == "wins-needed-zero":
        series.wins_needed = 0
    elif case == "wins-needed-negative":
        series.wins_needed = -1
    elif case == "wins-needed-bool":
        series.wins_needed = True
    elif case == "wins-needed-str":
        series.wins_needed = "2"
    elif case == "missing-current-game-number":
        del series.current_game_number
    elif case == "game-number-zero":
        series.current_game_number = 0
    elif case == "game-number-negative":
        series.current_game_number = -1
    elif case == "game-number-bool":
        series.current_game_number = True
    elif case == "missing-advance":
        del series.advance
    elif case == "advance-not-callable":
        series.advance = 5
    else:
        raise AssertionError(case)
    return series


@pytest.mark.parametrize(
    "case",
    [
        "missing-wins",
        "wins-not-dict",
        "wins-missing-player",
        "wins-extra-player",
        "wins-negative",
        "wins-bool",
        "wins-str",
        "missing-wins-needed",
        "wins-needed-zero",
        "wins-needed-negative",
        "wins-needed-bool",
        "wins-needed-str",
        "missing-current-game-number",
        "game-number-zero",
        "game-number-negative",
        "game-number-bool",
        "missing-advance",
        "advance-not-callable",
    ],
)
def test_game_screen_enter_rejects_invalid_series_and_keeps_state(case):
    old_players = [make_player("Alice"), make_player("Bob")]
    old_game = make_finished_game(
        old_players, old_players[0], EndReason.FORCED_PASS
    )
    old_series = make_series_stub(old_game)

    def old_starter(_config):
        return old_game

    old_config = default_config(names=("Alice", "Bob"), seed=7)
    old_snapshot = SetupSnapshot(("Alice", "Bob"), 0, old_config)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(GameStartPayload(old_game, old_starter, old_snapshot, old_series))

    new_players = [make_player("Alice"), make_player("Bob")]
    new_game = make_finished_game(
        new_players, new_players[0], EndReason.FORCED_PASS
    )
    new_series = make_invalid_series(new_game, case)

    def new_starter(_config):
        return new_game

    new_config = default_config(names=("Alice", "Bob"), seed=8)
    new_snapshot = SetupSnapshot(("Alice", "Bob"), 0, new_config)

    with pytest.raises(TypeError):
        screen.enter(
            GameStartPayload(new_game, new_starter, new_snapshot, new_series)
        )

    assert screen.game is old_game
    assert screen._starter is old_starter
    assert screen._setup_snapshot is old_snapshot
    assert screen._series is old_series


def test_game_screen_enter_rejects_series_when_game_is_missing():
    players = [make_player("Alice"), make_player("Bob")]
    game = make_finished_game(players, players[0], EndReason.FORCED_PASS)
    series = make_series_stub(game)
    config = default_config(names=("Alice", "Bob"))
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)
    screen, _theme, _assets, _switches = make_render_screen()

    with pytest.raises(TypeError):
        screen.enter(GameStartPayload(None, lambda _config: game, snapshot, series))

    assert screen.game is None
    assert screen._series is None


def feather_tile():
    return Tile(Color.YELLOW, Shape.FEATHER)


def test_game_screen_overlay_immediate_win_content():
    players = [
        make_player("Alice", pool=[], rack=[]),
        make_player("Bob", pool=[feather_tile(), feather_tile()], rack=[feather_tile()]),
        make_player("Cara", pool=[], rack=[feather_tile()]),
    ]
    game = make_finished_game(players, players[0], EndReason.IMMEDIATE_WIN)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(game)

    assert screen._overlay_visible() is True
    assert screen._overlay_heading() == "Alice wins"
    assert screen._overlay_reason() == "Alice ran out of tiles."
    assert screen._overlay_count_lines() == [
        "Alice — 0 tiles left",
        "Bob — 3 tiles left",
        "Cara — 1 tile left",
    ]


def test_game_screen_overlay_forced_pass_win_content():
    players = [
        make_player("Alice", pool=[feather_tile()], rack=[feather_tile()]),
        make_player(
            "Bob",
            pool=[feather_tile()],
            rack=[feather_tile(), feather_tile(), feather_tile()],
        ),
        make_player(
            "Cara",
            pool=[feather_tile(), feather_tile()],
            rack=[feather_tile(), feather_tile(), feather_tile()],
        ),
    ]
    game = make_finished_game(players, players[0], EndReason.FORCED_PASS)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(game)

    assert screen._overlay_visible() is True
    assert screen._overlay_heading() == "Alice wins"
    assert screen._overlay_reason() == (
        "No moves remain. Alice has the fewest tiles left."
    )
    assert screen._overlay_count_lines() == [
        "Alice — 2 tiles left",
        "Bob — 4 tiles left",
        "Cara — 5 tiles left",
    ]


@pytest.mark.parametrize(
    ("player_count", "heading", "reason"),
    [
        (
            3,
            "Alice and Bob tie",
            "No moves remain. Alice and Bob have the fewest tiles left.",
        ),
        (
            4,
            "Alice, Bob, and Cara tie",
            "No moves remain. Alice, Bob, and Cara have the fewest tiles left.",
        ),
    ],
)
def test_game_screen_overlay_forced_pass_tie_content(
    player_count, heading, reason
):
    players = [
        make_player(
            name,
            pool=[] if index < player_count - 1 else [feather_tile()] * 4,
            rack=[feather_tile()] if index < player_count - 1 else [],
        )
        for index, name in enumerate(
            ["Alice", "Bob", "Cara", "Dana"][:player_count]
        )
    ]
    game = make_finished_game(players, None, EndReason.FORCED_PASS)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(game)

    assert screen._overlay_visible() is True
    assert screen._overlay_heading() == heading
    assert screen._overlay_reason() == reason
    assert screen._overlay_count_lines()[:2] == [
        "Alice — 1 tile left",
        "Bob — 1 tile left",
    ]
    assert len(screen._overlay_count_lines()) == player_count


def test_game_screen_overlay_heading_uses_outcome_winner_outside_players():
    players = [
        make_player("Alice", pool=[], rack=[feather_tile()]),
        make_player("Bob", pool=[], rack=[feather_tile(), feather_tile()]),
    ]
    game = make_finished_game(
        players, make_player("Zoe"), EndReason.IMMEDIATE_WIN
    )
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(game)

    assert screen._overlay_heading() == "Zoe wins"
    assert screen._overlay_reason() == "Zoe ran out of tiles."
    assert screen._overlay_count_lines() == [
        "Alice — 1 tile left",
        "Bob — 2 tiles left",
    ]


def test_game_screen_no_overlay_unless_game_over_and_outcome_both_set():
    screen, theme, _assets, _switches = make_render_screen()
    outcome_only = GameStub()
    outcome_only.game_over = False
    outcome_only.outcome = Outcome(make_player("Alice"), EndReason.FORCED_PASS)
    screen.enter(outcome_only)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface((1200, 800))
    screen.draw(surface, layout)

    assert screen._overlay_visible() is False
    assert surface.get_at((0, 0))[:3] == theme.background

    game_over_only = GameStub()
    game_over_only.game_over = True
    game_over_only.outcome = None
    screen.enter(game_over_only)
    surface = pygame.Surface((1200, 800))
    screen.draw(surface, layout)

    assert screen._overlay_visible() is False
    assert surface.get_at((0, 0))[:3] == theme.background


def test_game_screen_overlay_entered_finished_is_drawn_once_and_stays_put():
    players = [
        make_player("Alice", pool=[], rack=[]),
        make_player("Bob", pool=[], rack=[feather_tile()]),
    ]
    game = make_finished_game(players, players[0], EndReason.FORCED_PASS)
    screen, theme, _assets, switches = make_render_screen()
    screen.enter(game)
    layout = compute_layout((1200, 800))
    first = pygame.Surface((1200, 800))
    screen.draw(first, layout)
    screen.update(0.25)
    screen.update(0.25)
    second = pygame.Surface((1200, 800))
    screen.draw(second, layout)

    assert switches == []
    assert screen.game is game
    assert screen._overlay_visible() is True
    assert first.get_at((0, 0))[:3] == dimmed_color(theme.background)
    assert pygame.image.tobytes(first, "RGB") == pygame.image.tobytes(
        second, "RGB"
    )
    screen.draw(second, layout)
    assert switches == []


def test_game_screen_overlay_card_geometry_and_fit_at_800_by_600():
    players = [
        make_player(
            name,
            pool=[feather_tile()] * index,
            rack=[feather_tile()] if index != 2 else [],
        )
        for index, name in enumerate(["Alice", "Bob", "Cara", "Dana"])
    ]
    game = make_finished_game(players, players[0], EndReason.FORCED_PASS)
    screen, theme, _assets, _switches = make_render_screen()
    screen.enter(game)

    for size in [(800, 600), (1200, 800), (1600, 1000)]:
        layout = compute_layout(size)
        card = screen._overlay_card_rect(layout)
        buttons = screen._overlay_buttons(layout)
        assert card.center == layout.content_rect.center
        assert layout.content_rect.contains(card)
        assert len(buttons) == 2
        assert [button.label for button in buttons] == [
            "New Game",
            "Return to Setup",
        ]
        first, second = buttons[0].rect, buttons[1].rect
        assert first.left == card.left + 24
        assert second.right == card.right - 24
        assert first.right < second.left
        assert not first.colliderect(second)
        assert first.bottom == card.bottom - 24
        assert second.bottom == card.bottom - 24
        assert card.contains(first) and card.contains(second)
        assert layout.content_rect.contains(first)
        assert layout.content_rect.contains(second)
        assert len(screen._overlay_count_lines()) == 4

        surface = pygame.Surface(size)
        screen.draw(surface, layout)
        assert surface.get_at(card.center)[:3] == theme.background
        assert surface.get_at((0, 0))[:3] == dimmed_color(theme.background)


def test_game_screen_overlay_blocks_input_outside_buttons():
    tile_a = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(rack_tiles=[tile_a])
    game._outcome = Outcome(game.players[0], EndReason.IMMEDIATE_WIN)
    place_calls = spy_place_tile(game)
    screen, theme, _assets, switches = make_render_screen()
    surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    cell = cell_rect(layout, 4, 4)
    card = screen._overlay_card_rect(layout)
    buttons = screen._overlay_buttons(layout)
    panel_buttons = panel_button_rects(layout, theme)
    before = snapshot_game(game)

    click(screen, slot.center)
    release(screen, slot.center)
    motion(screen, cell.center)
    click(screen, cell.center)
    release(screen, cell.center)
    click(screen, cell.center, button=3)
    for panel_button in panel_buttons:
        click_center(screen, panel_button)
    click(screen, (5, 5))
    click_center(screen, card)
    for button in buttons:
        click_center(screen, button.rect, button=2)
        click_center(screen, button.rect, button=3)
        release(screen, button.rect.center)
    for key in (
        pygame.K_RETURN,
        pygame.K_SPACE,
        pygame.K_TAB,
        pygame.K_ESCAPE,
        pygame.K_a,
    ):
        screen.handle_event(keydown(key))
    screen.draw(surface, layout)

    assert screen.selected_index is None
    assert screen.dragging is False
    assert screen.pending_action is None
    assert screen.wind_index is None
    assert screen.wind_source is None
    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()
    assert screen._feedback_text == ""
    assert place_calls == []
    assert snapshot_game(game) == before
    assert switches == []
    assert len(buttons) == 2


def test_game_screen_winning_place_action_leaves_no_residual_input_state():
    tile_a = Tile(Color.YELLOW, Shape.FEATHER)
    alice = make_player("Alice", rack=[tile_a], pool=[])
    bob = make_player("Bob", rack=[feather_tile()], pool=[feather_tile()])
    game = Game(Board(), [alice, bob], 0)
    screen, theme, _assets, switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]

    click(screen, slot.center)
    assert screen.selected_index == 0
    assert screen.dragging is True
    motion(screen, cell_rect(layout, 4, 4).center)
    release(screen, cell_rect(layout, 4, 4).center)

    assert game.game_over is True
    assert game.outcome.winner is alice
    assert screen.selected_index is None
    assert screen.dragging is False
    assert screen.pending_action is None
    assert screen.wind_index is None
    assert screen.wind_source is None
    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()
    assert screen._feedback_text == ""
    assert switches == []


def test_game_screen_return_to_setup_button_switches_without_payload():
    players = [make_player("Alice", rack=[feather_tile()]), make_player("Bob")]
    game = make_finished_game(players, players[0], EndReason.FORCED_PASS)
    screen, _theme, _assets, switches = make_render_screen()
    screen.enter(game)
    layout = compute_layout((1200, 800))
    return_button = screen._overlay_buttons(layout)[1]

    click_center(screen, return_button.rect)

    assert switches == [(ScreenId.SETUP, None)]


def test_game_screen_new_game_disabled_without_context_and_return_still_works():
    players = [make_player("Alice", rack=[feather_tile()]), make_player("Bob")]
    game = make_finished_game(players, players[0], EndReason.FORCED_PASS)
    screen, theme, _assets, switches = make_render_screen()
    screen.enter(game)
    surface, layout = draw_screen(screen)
    new_button, return_button = screen._overlay_buttons(layout)
    before = snapshot_game(game)

    assert new_button.enabled is False
    assert return_button.enabled is True
    assert surface.get_at(new_button.rect.topleft)[:3] == theme.disabled

    click_center(screen, new_button.rect)
    assert screen.game is game
    assert snapshot_game(game) == before
    assert switches == []
    assert screen._overlay_visible() is True

    click_center(screen, return_button.rect)
    assert switches == [(ScreenId.SETUP, None)]


def test_game_screen_new_game_replaces_finished_game_and_resets_input_state():
    players = [make_player("Alice", rack=[feather_tile()]), make_player("Bob")]
    old_game = make_finished_game(players, players[0], EndReason.FORCED_PASS)
    new_game = Game(Board(), [make_player("Alice"), make_player("Bob")], 0)
    calls = []

    def starter(config):
        calls.append(config)
        return new_game

    config = default_config(names=("Alice", "Bob"), starting_player_index=1)
    snapshot = SetupSnapshot(("Alice", "Bob"), 1, config)
    screen, _theme, _assets, switches = make_render_screen()
    screen.enter(GameStartPayload(old_game, starter, snapshot, None))
    screen.selected_index = 1
    screen.dragging = True
    screen._pressed_was_selected = True
    screen._hover_pos = (10, 10)
    screen._feedback_text = "old"
    screen._feedback_time = 2.0
    screen.exchange_mode = True
    screen.exchange_selection = {1}
    screen.pending_action = PendingPlacement(0, (4, 4))
    screen.wind_index = 0
    screen.wind_source = (4, 4)
    layout = compute_layout((1200, 800))
    new_button = screen._overlay_buttons(layout)[0]

    assert new_button.enabled is True
    click_center(screen, new_button.rect)

    assert calls == [config]
    assert isinstance(calls[0].names, tuple)
    assert screen.game is new_game
    assert screen._overlay_visible() is False
    assert screen.selected_index is None
    assert screen.dragging is False
    assert screen._pressed_was_selected is False
    assert screen._hover_pos is None
    assert screen._feedback_text == ""
    assert screen._feedback_time == 0.0
    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()
    assert screen.pending_action is None
    assert screen.wind_index is None
    assert screen.wind_source is None
    assert screen._starter is starter
    assert screen._setup_snapshot == snapshot
    assert screen._series is None
    assert switches == []


@pytest.mark.parametrize(
    "failure", ["raises", "key-error", "invalid-object", "none"]
)
def test_game_screen_new_game_failure_keeps_state_and_retries(failure):
    players = [make_player("Alice", rack=[feather_tile()]), make_player("Bob")]
    old_game = make_finished_game(players, players[0], EndReason.FORCED_PASS)
    new_game = Game(Board(), [make_player("Alice"), make_player("Bob")], 0)
    calls = []

    def starter(config):
        calls.append(config)
        if len(calls) == 1:
            if failure == "raises":
                raise RuntimeError("boom")
            if failure == "key-error":
                raise KeyError("boom")
            if failure == "none":
                return None
            return object()
        return new_game

    config = default_config(names=("Alice", "Bob"), seed=42)
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)
    screen, theme, _assets, switches = make_render_screen()
    screen.enter(GameStartPayload(old_game, starter, snapshot, None))
    layout = compute_layout((1200, 800))
    new_button = screen._overlay_buttons(layout)[0]
    before = snapshot_game(old_game)

    click_center(screen, new_button.rect)

    assert len(calls) == 1
    assert calls[0] == dataclasses.replace(config, seed=None)
    assert screen.game is old_game
    assert screen._overlay_visible() is True
    assert snapshot_game(old_game) == before
    assert screen.selected_index is None
    assert screen.pending_action is None
    assert switches == []
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert surface.get_at((0, 0))[:3] == dimmed_color(theme.background)
    card = screen._overlay_card_rect(layout)
    assert surface.get_at(card.center)[:3] == theme.background

    click_center(screen, new_button.rect)

    assert len(calls) == 2
    assert calls[1] == dataclasses.replace(config, seed=None)
    assert screen.game is new_game
    assert screen._overlay_visible() is False


def test_game_screen_failed_enter_keeps_existing_game_and_context():
    players = [make_player("Alice", rack=[feather_tile()]), make_player("Bob")]
    old_game = make_finished_game(players, players[0], EndReason.FORCED_PASS)
    new_game = Game(Board(), [make_player("Alice"), make_player("Bob")], 0)
    config = default_config(names=("Alice", "Bob"))
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)

    def starter(_config):
        return new_game

    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(GameStartPayload(old_game, starter, snapshot, None))

    with pytest.raises(TypeError):
        screen.enter(object())

    assert screen.game is old_game
    assert screen._overlay_visible() is True
    assert screen._starter is starter
    assert screen._setup_snapshot == snapshot
    assert screen._series is None
    new_button = screen._overlay_buttons(compute_layout((1200, 800)))[0]
    assert new_button.enabled is True


def test_game_screen_plain_game_enter_clears_starter_and_snapshot():
    players = [make_player("Alice", rack=[feather_tile()]), make_player("Bob")]
    finished_game = make_finished_game(
        players, players[0], EndReason.FORCED_PASS
    )
    new_game = Game(Board(), [make_player("Alice"), make_player("Bob")], 0)
    config = default_config(names=("Alice", "Bob"))
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)

    def starter(_config):
        return new_game

    series = make_series_stub(finished_game)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(GameStartPayload(finished_game, starter, snapshot, series))

    screen.enter(new_game)

    assert screen.game is new_game
    assert screen._starter is None
    assert screen._setup_snapshot is None
    assert screen._series is None
    assert (
        screen._overlay_buttons(compute_layout((1200, 800)))[0].enabled
        is False
    )


def test_game_screen_overlay_buttons_follow_resize():
    players = [make_player("Alice", rack=[feather_tile()]), make_player("Bob")]
    game = make_finished_game(players, players[0], EndReason.FORCED_PASS)
    screen, _theme, _assets, switches = make_render_screen()
    screen.enter(game)
    draw_screen(screen, (1200, 800))
    old_layout = compute_layout((1200, 800))
    old_return = screen._overlay_buttons(old_layout)[1].rect
    new_layout = compute_layout((800, 600))

    screen.layout_changed(new_layout)
    new_return = screen._overlay_buttons(new_layout)[1].rect
    assert new_return != old_return
    assert screen._overlay_card_rect(new_layout).center == (
        new_layout.content_rect.center
    )

    click_center(screen, old_return)
    assert switches == []

    surface = pygame.Surface((800, 600))
    screen.draw(surface, new_layout)
    assert surface.get_at(
        screen._overlay_card_rect(new_layout).center
    )[:3] == screen.theme.background
    click_center(screen, new_return)
    assert switches == [(ScreenId.SETUP, None)]


def test_app_new_game_after_setup_uses_starter_snapshot_and_seed_none():
    first_players = [
        make_player("Alice", pool=[], rack=[feather_tile()]),
        make_player("Bob", pool=[], rack=[feather_tile(), feather_tile()]),
    ]
    first_game = make_finished_game(
        first_players, first_players[0], EndReason.FORCED_PASS
    )
    second_game = Game(
        Board(), [make_player("Alice"), make_player("Bob")], 0
    )
    calls = []

    def starter(config):
        calls.append(config)
        if len(calls) == 1:
            return first_game
        return second_game

    app = App(starter=starter, seed=42)
    setup = app.manager.current_screen
    setup.name_1 = " Alice "
    setup.name_2 = " Bob "
    setup.starting_player_index = 1
    setup.focused_control = "start"
    assert app.step(events=[keydown(pygame.K_RETURN)]) is True
    config = default_config(
        names=("Alice", "Bob"), starting_player_index=1, seed=42
    )
    assert calls == [config]
    assert app.manager.current_screen_id is ScreenId.GAME
    screen = app.manager.current_screen
    assert screen.game is first_game
    assert screen._overlay_visible() is True

    new_button = screen._overlay_buttons(app.layout)[0]
    screen.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=new_button.rect.center
        )
    )

    assert calls == [config, dataclasses.replace(config, seed=None)]
    assert screen.game is second_game
    assert screen._overlay_visible() is False


def test_app_return_to_setup_from_game_overlay_resets_setup_form():
    players = [make_player("Alice", rack=[feather_tile()]), make_player("Bob")]
    game = make_finished_game(players, players[0], EndReason.FORCED_PASS)
    app = App(starter=lambda _config: game)
    setup = app.manager.current_screen
    assert app.step(events=start_setup_events()) is True
    setup.player_count = 4
    setup.name_1 = "Other"
    setup.starting_player_index = 2
    setup.error_message = "old"
    screen = app.manager.current_screen
    assert screen._overlay_visible() is True
    return_button = screen._overlay_buttons(app.layout)[1]

    screen.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=return_button.rect.center
        )
    )

    assert app.manager.current_screen_id is ScreenId.SETUP
    setup = app.manager.current_screen
    assert setup.player_count == 2
    assert (setup.name_1, setup.name_2, setup.name_3, setup.name_4) == (
        "Player 1",
        "Player 2",
        "Player 3",
        "Player 4",
    )
    assert setup.starting_player_index == 0
    assert setup.error_message is None


def test_setup_enums_and_config_match_spec():
    assert [member.name for member in SetupBoard] == [
        "STANDARD",
        "TOURNAMENT",
        "KIDDIE",
        "FAST_START",
        "SPIKE",
        "ENDGAME",
    ]
    assert [member.name for member in SetupTimer] == [
        "NONE",
        "TURN_TIMER",
        "REGULATION",
        "BLITZ",
        "BULLET",
    ]
    assert [member.name for member in SetupMatch] == [
        "SINGLE",
        "NORMAL",
        "CHAMPIONSHIP",
    ]
    config = default_config()
    assert config.names == ("Player 1", "Player 2")
    with pytest.raises(FrozenInstanceError):
        config.seed = 1


MODE_CASES = [
    ("board", "_board_rects", tuple(SetupBoard), "board"),
    ("timed", "_timed_rects", tuple(SetupTimer), "timed"),
    ("match", "_match_rects", tuple(SetupMatch), "match"),
]


@pytest.mark.parametrize(("attribute", "rects_attr", "options", "focus"), MODE_CASES)
def test_setup_mode_click_selects_each_option_updates_hint_and_focuses(
    attribute, rects_attr, options, focus
):
    for target in options:
        screen, _ = make_setup_screen()
        if target is options[0]:
            setattr(screen, attribute, options[-1])
            screen.hint_message = screen._build_hint()
        screen.error_message = "bad"
        old_hint = screen.hint_message
        rects = getattr(screen, rects_attr)
        click_center(screen, rects[options.index(target)])

        assert getattr(screen, attribute) is target
        assert screen.focused_control == focus
        assert screen.error_message is None
        assert screen.hint_message == screen._build_hint()
        assert screen.hint_message != old_hint


@pytest.mark.parametrize(("attribute", "rects_attr", "options", "focus"), MODE_CASES)
def test_setup_mode_keyboard_cycles_each_option_with_wrap_and_clears_error(
    attribute, rects_attr, options, focus
):
    screen, _ = make_setup_screen()
    screen.focused_control = focus
    seen = []
    for _ in range(len(options) + 1):
        press(screen, pygame.K_RIGHT)
        seen.append(getattr(screen, attribute))
    assert seen == [*options[1:], options[0], options[1]]

    for key in (pygame.K_LEFT, pygame.K_UP):
        setattr(screen, attribute, options[0])
        screen.hint_message = screen._build_hint()
        screen.error_message = "bad"
        press(screen, key)
        assert getattr(screen, attribute) is options[-1]
        assert screen.error_message is None
        assert screen.hint_message == screen._build_hint()

    setattr(screen, attribute, options[0])
    screen.hint_message = screen._build_hint()
    press(screen, pygame.K_DOWN)
    assert getattr(screen, attribute) is options[1]
    press(screen, pygame.K_UP)
    assert getattr(screen, attribute) is options[0]
    press(screen, pygame.K_LEFT)
    assert getattr(screen, attribute) is options[-1]
    press(screen, pygame.K_RIGHT)
    assert getattr(screen, attribute) is options[0]


@pytest.mark.parametrize(
    ("control", "next_control"),
    [("board", "timed"), ("timed", "match"), ("match", "start")],
)
def test_setup_mode_group_return_and_space_advance_focus(
    control, next_control
):
    screen, _ = make_setup_screen()
    for key in (pygame.K_RETURN, pygame.K_SPACE):
        screen.focused_control = control
        press(screen, key)
        assert screen.focused_control == next_control


BOARD_HINT_TOKENS = {
    SetupBoard.STANDARD: ("Standard", "standard scoring"),
    SetupBoard.TOURNAMENT: ("Tournament-style", "dealt evenly"),
    SetupBoard.KIDDIE: ("one-move turns", "no wind tiles"),
    SetupBoard.FAST_START: ("9 pre-placed tiles", "1 sunstone"),
    SetupBoard.SPIKE: ("21 pre-placed tiles", "1 sunstone", "1 halfstone"),
    SetupBoard.ENDGAME: ("33 pre-placed tiles", "2 sunstones"),
}
MATCH_HINT_TOKENS = {
    SetupMatch.SINGLE: ("1 win",),
    SetupMatch.NORMAL: ("2 wins",),
    SetupMatch.CHAMPIONSHIP: ("3 wins",),
}


def timed_hint_tokens(timed):
    if timed is SetupTimer.NONE:
        return ("No timer",)
    if timed is SetupTimer.TURN_TIMER:
        return (f"{TurnTimer.duration_seconds} seconds",)
    preset = ChessPreset[timed.name]
    return (
        f"{preset.initial_seconds} seconds",
        f"{preset.increment_seconds}-second increment",
    )


@pytest.mark.parametrize("board", list(SetupBoard))
def test_setup_board_hint_names_selected_effect(board):
    screen, _ = make_setup_screen()

    click_center(screen, screen._board_rects[BOARD_OPTIONS.index(board)])

    assert screen.board is board
    for token in BOARD_HINT_TOKENS[board]:
        assert token in screen.hint_message


@pytest.mark.parametrize("timed", list(SetupTimer))
def test_setup_timed_hint_names_selected_effect(timed):
    screen, _ = make_setup_screen()

    click_center(screen, screen._timed_rects[TIMER_OPTIONS.index(timed)])

    assert screen.timed is timed
    for token in timed_hint_tokens(timed):
        assert token in screen.hint_message


@pytest.mark.parametrize("match", list(SetupMatch))
def test_setup_match_hint_names_selected_effect(match):
    screen, _ = make_setup_screen()

    click_center(screen, screen._match_rects[MATCH_OPTIONS.index(match)])

    assert screen.match is match
    for token in MATCH_HINT_TOKENS[match]:
        assert token in screen.hint_message


@pytest.mark.parametrize("size", [(800, 600), (1200, 800)])
def test_setup_hint_renders_in_full_and_names_each_selected_effect(size):
    pygame.font.init()
    theme = Theme()
    hint_font = theme.get_font(HINT_FONT_SIZE)
    for board in BOARD_OPTIONS:
        for timed in TIMER_OPTIONS:
            for match in MATCH_OPTIONS:
                screen, _ = make_setup_screen()
                screen.board = board
                screen.timed = timed
                screen.match = match
                screen.hint_message = screen._build_hint()
                surface, _layout = draw_screen(screen, size)
                rect = screen._hint_rect
                assert (
                    hint_font.size(screen.hint_message)[0] <= rect.width - 4
                )
                assert (
                    Screen._fit_text(
                        hint_font, screen.hint_message, rect.width - 4
                    )
                    == screen.hint_message
                )
                expected = pygame.Surface(rect.size)
                expected.fill(theme.background)
                rendered = hint_font.render(
                    screen.hint_message, True, theme.text
                )
                expected.blit(
                    rendered,
                    (4, rect.height // 2 - rendered.get_height() // 2),
                )
                assert pygame.image.tobytes(
                    surface.subsurface(rect), "RGB"
                ) == pygame.image.tobytes(expected, "RGB")
                tokens = (
                    *BOARD_HINT_TOKENS[board],
                    *timed_hint_tokens(timed),
                    *MATCH_HINT_TOKENS[match],
                )
                for token in tokens:
                    assert token in screen.hint_message


@pytest.mark.parametrize("option", list(SetupBoard))
def test_setup_each_board_option_starts_with_expected_config(option):
    game = GameStub()
    calls = []

    def starter(config):
        calls.append(config)
        return game

    screen, switches = make_setup_screen(starter=starter)
    click_center(screen, screen._board_rects[BOARD_OPTIONS.index(option)])
    click_center(screen, screen._start_rect)

    assert calls == [default_config(board=option)]
    assert switches[0][1].game is game


@pytest.mark.parametrize("option", list(SetupTimer))
def test_setup_each_timed_option_starts_with_expected_config(option):
    game = GameStub()
    calls = []

    def starter(config):
        calls.append(config)
        return game

    screen, switches = make_setup_screen(starter=starter)
    click_center(screen, screen._timed_rects[TIMER_OPTIONS.index(option)])
    click_center(screen, screen._start_rect)

    assert calls == [default_config(timed=option)]
    assert switches[0][1].game is game


@pytest.mark.parametrize("option", list(SetupMatch))
def test_setup_each_match_option_starts_with_expected_config(option):
    game = GameStub()
    series = SimpleNamespace(current_game=game)
    calls = []

    def starter(config):
        calls.append(config)
        return game if config.match is SetupMatch.SINGLE else series

    screen, switches = make_setup_screen(starter=starter)
    click_center(screen, screen._match_rects[MATCH_OPTIONS.index(option)])
    click_center(screen, screen._start_rect)

    assert calls == [default_config(match=option)]
    payload = switches[0][1]
    assert isinstance(payload, GameStartPayload)
    assert payload.game is game
    if option is SetupMatch.SINGLE:
        assert payload.series is None
    else:
        assert payload.series is series


@pytest.mark.parametrize("player_count", [3, 4])
@pytest.mark.parametrize(
    "timed", [SetupTimer.REGULATION, SetupTimer.BLITZ, SetupTimer.BULLET]
)
def test_setup_chess_clock_rejects_three_or_four_players_without_starting(
    player_count, timed
):
    calls = []

    def starter(config):
        calls.append(config)
        return object()

    screen, switches = make_setup_screen(starter=starter)
    click_center(screen, screen._count_button_rects[player_count - 2])
    click_center(screen, screen._timed_rects[TIMER_OPTIONS.index(timed)])
    screen.focused_control = "start"
    press(screen, pygame.K_RETURN)

    assert screen.error_message == "Chess clocks require exactly two players."
    assert calls == []
    assert switches == []

    click_center(screen, screen._timed_rects[TIMER_OPTIONS.index(SetupTimer.NONE)])
    assert screen.error_message is None


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_setup_turn_timer_starts_for_two_three_and_four_players(player_count):
    game = GameStub()
    calls = []

    def starter(config):
        calls.append(config)
        return game

    screen, switches = make_setup_screen(starter=starter)
    click_center(screen, screen._count_button_rects[player_count - 2])
    click_center(
        screen,
        screen._timed_rects[TIMER_OPTIONS.index(SetupTimer.TURN_TIMER)],
    )
    click_center(screen, screen._start_rect)

    names = tuple(f"Player {slot}" for slot in range(1, player_count + 1))
    assert calls == [
        default_config(names=names, timed=SetupTimer.TURN_TIMER)
    ]
    assert switches[0][0] is ScreenId.GAME


def test_setup_mode_validation_runs_after_name_and_starting_errors():
    calls = []

    def starter(config):
        calls.append(config)
        return object()

    screen, switches = make_setup_screen(starter=starter)
    click_center(screen, screen._count_button_rects[1])
    click_center(
        screen,
        screen._timed_rects[TIMER_OPTIONS.index(SetupTimer.REGULATION)],
    )
    screen.name_1 = ""
    screen.focused_control = "start"
    press(screen, pygame.K_RETURN)
    assert screen.error_message == "Player 1 name must not be empty."

    screen.name_1 = "Alice"
    screen.name_2 = "Bob"
    screen.name_3 = "Cara"
    screen.starting_player_index = 9
    press(screen, pygame.K_RETURN)
    assert screen.error_message == "Select a starting player."

    screen.starting_player_index = 0
    press(screen, pygame.K_RETURN)
    assert screen.error_message == "Chess clocks require exactly two players."
    assert calls == []
    assert switches == []


@pytest.mark.parametrize("size", [(800, 600), (1200, 800)])
def test_setup_four_player_form_fits_content_without_overlap(size):
    screen, _ = make_setup_screen()
    screen.player_count = 4

    _surface, layout = draw_screen(screen, size)

    rects = [
        *screen._count_button_rects,
        *screen._name_rects,
        *[rect for pair in screen._kind_rects for rect in pair],
        *screen._radio_rects,
        screen._difficulty_heading_rect,
        *screen._difficulty_rects,
        screen._board_heading_rect,
        *screen._board_rects,
        screen._timed_heading_rect,
        *screen._timed_rects,
        screen._match_heading_rect,
        *screen._match_rects,
        screen._hint_rect,
        screen._error_rect,
        screen._start_rect,
    ]
    for rect in rects:
        assert rect.width > 0
        assert rect.height > 0
        assert layout.content_rect.contains(rect), (size, rect)
    for index, left in enumerate(rects):
        for right in rects[index + 1 :]:
            assert not left.colliderect(right), (size, left, right)


def test_default_starter_single_game_has_no_series():
    result = app_module.default_starter(
        default_config(
            board=SetupBoard.FAST_START, timed=SetupTimer.TURN_TIMER
        )
    )

    assert isinstance(result, Game)
    assert not isinstance(result, MatchSeries)
    assert len(result.board.empty_squares()) == 81 - 9
    assert isinstance(result.clock, TurnTimer)


@pytest.mark.parametrize(
    ("match", "kind", "wins_needed"),
    [
        (SetupMatch.NORMAL, MatchKind.NORMAL, 2),
        (SetupMatch.CHAMPIONSHIP, MatchKind.CHAMPIONSHIP, 3),
    ],
)
def test_default_starter_match_builds_series_with_first_game(
    match, kind, wins_needed
):
    result = app_module.default_starter(default_config(match=match))

    assert isinstance(result, MatchSeries)
    assert result.kind is kind
    assert result.wins_needed == wins_needed
    assert isinstance(result.current_game, Game)
    assert [player.name for player in result.current_game.players] == [
        "Player 1",
        "Player 2",
    ]


@pytest.mark.parametrize(
    ("board", "preplaced", "sunstones", "halfstones"),
    [
        (SetupBoard.FAST_START, 9, 1, 0),
        (SetupBoard.SPIKE, 21, 1, 1),
        (SetupBoard.ENDGAME, 33, 2, 0),
    ],
)
def test_default_starter_preset_boards_are_preplaced_with_stones(
    board, preplaced, sunstones, halfstones
):
    game = app_module.default_starter(default_config(board=board))

    assert isinstance(game, Game)
    assert len(game.board.empty_squares()) == 81 - preplaced
    for player in game.players:
        assert player.sunstones == sunstones
        assert player.halfstones == halfstones


def test_default_starter_kiddie_board_sets_kiddie_scoring():
    game = app_module.default_starter(
        default_config(board=SetupBoard.KIDDIE)
    )

    assert isinstance(game, Game)
    assert game._mode is ScoringMode.KIDDIE


@pytest.mark.parametrize(
    ("timed", "clock_type", "preset"),
    [
        (SetupTimer.TURN_TIMER, TurnTimer, None),
        (SetupTimer.REGULATION, ChessClock, ChessPreset.REGULATION),
        (SetupTimer.BLITZ, ChessClock, ChessPreset.BLITZ),
        (SetupTimer.BULLET, ChessClock, ChessPreset.BULLET),
    ],
)
def test_default_starter_timed_modes_construct_expected_clock(
    timed, clock_type, preset
):
    game = app_module.default_starter(default_config(timed=timed))

    assert isinstance(game, Game)
    assert isinstance(game.clock, clock_type)
    if preset is None:
        assert game.clock.duration_seconds == 60
    else:
        assert game.clock.preset is preset
        assert game.clock.increment_seconds == preset.increment_seconds
        remaining = game.clock.remaining_seconds
        assert abs(remaining[0] - preset.initial_seconds) < 1
        assert remaining[1] == float(preset.initial_seconds)


@pytest.mark.parametrize(
    ("timed", "clock_type"),
    [(SetupTimer.TURN_TIMER, TurnTimer), (SetupTimer.BLITZ, ChessClock)],
)
def test_default_starter_series_advance_gives_fresh_clock(timed, clock_type):
    series = app_module.default_starter(
        default_config(match=SetupMatch.NORMAL, timed=timed)
    )
    first_game = series.current_game
    first_clock = first_game.clock
    first_game._outcome = Outcome(
        first_game.players[0], EndReason.FORCED_PASS
    )

    series.advance()

    second_game = series.current_game
    assert second_game is not first_game
    assert isinstance(first_clock, clock_type)
    assert isinstance(second_game.clock, clock_type)
    assert second_game.clock is not first_clock
    if timed is SetupTimer.BLITZ:
        assert second_game.clock.preset is first_clock.preset


def test_app_default_starter_single_and_match_payloads():
    app = App()
    setup = app.manager.current_screen
    setup.focused_control = "start"
    assert app.step(events=[keydown(pygame.K_RETURN)]) is True
    screen = app.manager.current_screen
    assert app.manager.current_screen_id is ScreenId.GAME
    assert isinstance(screen.game, Game)
    assert screen._series is None

    app.manager.switch_to(ScreenId.SETUP)
    setup = app.manager.current_screen
    click_center(
        screen=setup,
        rect=setup._match_rects[MATCH_OPTIONS.index(SetupMatch.NORMAL)],
    )
    click_center(setup, setup._start_rect)
    screen = app.manager.current_screen
    assert isinstance(screen._series, MatchSeries)
    assert screen._series.kind is MatchKind.NORMAL
    assert screen.game is screen._series.current_game


def test_game_screen_accepts_timeout_outcome_with_winner_payload():
    players = [make_player("Alice", rack=[]), make_player("Bob")]
    game = make_finished_game(players, players[0], EndReason.TIMEOUT)
    screen, _theme, _assets, _switches = make_render_screen()

    screen.enter(game)

    assert screen.game is game
    assert screen._overlay_visible() is True
    assert screen._overlay_heading() == "Alice wins"


def test_game_screen_new_game_replays_match_config_and_replaces_series():
    old_series = MatchSeries(("Alice", "Bob"), 0, MatchKind.NORMAL, seed=5)
    settle_game(old_series.current_game, "Alice")
    old_series.advance()
    old_game = old_series.current_game
    settle_game(old_game, "Alice")
    new_series = MatchSeries(("Alice", "Bob"), 0, MatchKind.NORMAL, seed=6)
    calls = []

    def starter(config):
        calls.append(config)
        return new_series

    config = default_config(
        names=("Alice", "Bob"),
        seed=42,
        board=SetupBoard.SPIKE,
        timed=SetupTimer.BLITZ,
        match=SetupMatch.NORMAL,
    )
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(GameStartPayload(old_game, starter, snapshot, old_series))
    new_button = screen._overlay_buttons(compute_layout((1200, 800)))[0]

    assert new_button.label == "New Game"
    click_center(screen, new_button.rect)

    assert calls == [dataclasses.replace(config, seed=None)]
    assert old_series.wins == {"Alice": 1, "Bob": 0}
    assert screen.game is new_series.current_game
    assert screen._series is new_series
    assert new_series.wins == {"Alice": 0, "Bob": 0}
    assert screen._setup_snapshot is snapshot


def test_game_screen_series_progress_shows_stored_wins_and_game_status():
    series = MatchSeries(("Alice", "Bob"), 0, MatchKind.NORMAL, seed=42)
    settle_game(series.current_game, "Alice")
    series.advance()
    game = series.current_game
    config = default_config(names=("Alice", "Bob"), match=SetupMatch.NORMAL)
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)
    screen, theme, assets, _switches = make_render_screen()
    screen.enter(GameStartPayload(game, lambda _config: series, snapshot, series))
    layout = compute_layout((1200, 800))
    surface = pygame.Surface(layout.window_size)

    screen.draw(surface, layout)

    font_size = selected_panel_size(
        theme, layout, 2, line_count=5, status_line_count=3
    )
    font = theme.get_font(font_size)
    blocks = player_block_rects(layout, theme, 2, font_size, line_count=5)
    inner_width = panel_inner_width(layout, theme)
    for player, block, wins_text in zip(
        game.players, blocks, ["Wins: 1", "Wins: 0"]
    ):
        expected = expected_player_block(
            player,
            font,
            theme,
            assets,
            inner_width,
            block.height,
            wins_text=wins_text,
            wins_line_index=4,
        )
        inner = pygame.Rect(
            block.x + 2, block.y + 2, block.width - 4, block.height - 4
        )
        expected_inner = pygame.Rect(
            2, 2, block.width - 4, block.height - 4
        )
        assert pygame.image.tobytes(
            surface.subsurface(inner), "RGB"
        ) == pygame.image.tobytes(expected.subsurface(expected_inner), "RGB")
    assert_status_lines(
        surface,
        theme,
        layout,
        2,
        ["Game 2. First to 2 wins.", "Next move: Free", ""],
        line_count=5,
        status_line_count=3,
    )


def test_game_screen_series_pending_wins_match_overlay_and_panel():
    series = MatchSeries(("Alice", "Bob"), 0, MatchKind.NORMAL, seed=42)
    settle_game(series.current_game, "Alice")
    game = series.current_game
    config = default_config(names=("Alice", "Bob"), match=SetupMatch.NORMAL)
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)
    screen, theme, assets, _switches = make_render_screen()
    screen.enter(GameStartPayload(game, lambda _config: series, snapshot, series))
    layout = compute_layout((1200, 800))
    surface = pygame.Surface(layout.window_size)

    screen.draw(surface, layout)

    assert series.wins == {"Alice": 0, "Bob": 0}
    assert screen._pending_wins() == {"Alice": 1, "Bob": 0}
    assert screen._overlay_heading() == "Alice wins game 1"
    assert screen._overlay_reason() == (
        "No moves remain. Alice has the fewest tiles left."
    )
    assert screen._overlay_count_lines() == [
        "Alice: 1 of 2 wins",
        "Bob: 0 of 2 wins",
    ]
    buttons = screen._overlay_buttons(layout)
    assert [button.label for button in buttons] == [
        "Next Game",
        "Return to Setup",
    ]
    assert buttons[0].enabled is True
    assert buttons[0].action is OverlayAction.NEXT_GAME
    assert buttons[1].enabled is True
    font_size = selected_panel_size(
        theme, layout, 2, line_count=5, status_line_count=3
    )
    font = theme.get_font(font_size)
    blocks = player_block_rects(layout, theme, 2, font_size, line_count=5)
    inner_width = panel_inner_width(layout, theme)
    for player, block, wins_text in zip(
        game.players, blocks, ["Wins: 1", "Wins: 0"]
    ):
        expected = expected_player_block(
            player,
            font,
            theme,
            assets,
            inner_width,
            block.height,
            wins_text=wins_text,
            wins_line_index=4,
            dimmed=True,
        )
        inner = pygame.Rect(
            block.x + 2, block.y + 2, block.width - 4, block.height - 4
        )
        expected_inner = pygame.Rect(
            2, 2, block.width - 4, block.height - 4
        )
        assert pygame.image.tobytes(
            surface.subsurface(inner), "RGB"
        ) == pygame.image.tobytes(expected.subsurface(expected_inner), "RGB")


def test_game_screen_series_next_game_click_advances_and_starts_fresh_game():
    series = MatchSeries(("Alice", "Bob"), 0, MatchKind.NORMAL, seed=42)
    settle_game(series.current_game, "Alice")
    game = series.current_game
    calls = []

    def starter(config):
        calls.append(config)
        return series

    config = default_config(names=("Alice", "Bob"), match=SetupMatch.NORMAL)
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)
    screen, _theme, _assets, switches = make_render_screen()
    screen.enter(GameStartPayload(game, starter, snapshot, series))
    set_all_pending_input_state(screen)
    screen._hover_pos = (10, 10)
    screen._feedback_text = "old"
    screen._feedback_time = 2.0
    layout = compute_layout((1200, 800))
    next_button = screen._overlay_buttons(layout)[0]

    assert next_button.label == "Next Game"
    assert next_button.enabled is True
    click_center(screen, next_button.rect)

    assert calls == []
    assert series.wins == {"Alice": 1, "Bob": 0}
    assert series.current_game_number == 2
    assert screen._series is series
    assert screen.game is series.current_game
    assert screen.game is not game
    assert screen.game.game_over is False
    assert screen._overlay_visible() is False
    assert_input_state_cleared(screen)
    assert screen._hover_pos is None
    assert screen._feedback_text == ""
    assert screen._feedback_time == 0.0
    assert switches == []
    assert screen._starter is starter
    assert screen._setup_snapshot is snapshot


def test_game_screen_series_next_game_advance_failure_keeps_state_and_retries():
    players = [make_player("Alice"), make_player("Bob")]
    first_game = make_finished_game(
        players, players[0], EndReason.FORCED_PASS
    )
    second_game = Game(Board(), [make_player("Alice"), make_player("Bob")], 0)

    class FailingOnceSeries:
        def __init__(self):
            self.wins = {"Alice": 0, "Bob": 0}
            self.wins_needed = 2
            self.current_game_number = 1
            self.current_game = first_game
            self.calls = 0

        def advance(self):
            self.calls += 1
            if self.calls == 1:
                raise ValueError("not ready")
            self.wins = {"Alice": 1, "Bob": 0}
            self.current_game_number = 2
            self.current_game = second_game

    series = FailingOnceSeries()
    calls = []

    def starter(config):
        calls.append(config)
        return series

    config = default_config(names=("Alice", "Bob"), match=SetupMatch.NORMAL)
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)
    screen, _theme, _assets, switches = make_render_screen()
    screen.enter(GameStartPayload(first_game, starter, snapshot, series))
    set_all_pending_input_state(screen)
    layout = compute_layout((1200, 800))
    next_button = screen._overlay_buttons(layout)[0]

    click_center(screen, next_button.rect)

    assert series.calls == 1
    assert series.wins == {"Alice": 0, "Bob": 0}
    assert series.current_game_number == 1
    assert series.current_game is first_game
    assert screen.game is first_game
    assert screen._overlay_visible() is True
    assert screen._overlay_buttons(layout)[0].label == "Next Game"
    assert screen.selected_index == 0
    assert screen.dragging is True
    assert screen.pending_action == PendingPlacement(0, (4, 5))
    assert screen.wind_index == 0
    assert screen.exchange_mode is True
    assert calls == []
    assert switches == []

    click_center(screen, next_button.rect)

    assert series.calls == 2
    assert series.wins == {"Alice": 1, "Bob": 0}
    assert series.current_game_number == 2
    assert screen.game is second_game
    assert screen._overlay_visible() is False
    assert_input_state_cleared(screen)
    assert calls == []
    assert switches == []


def test_game_screen_series_next_game_rejects_mismatched_player_series():
    players = [make_player("Alice"), make_player("Bob")]
    first_game = make_finished_game(
        players, players[0], EndReason.FORCED_PASS
    )
    swapped_game = Game(
        Board(), [make_player("Cara"), make_player("Dave")], 0
    )

    class SwappingSeries:
        def __init__(self):
            self.wins = {"Alice": 0, "Bob": 0}
            self.wins_needed = 2
            self.current_game_number = 1
            self.current_game = first_game

        def advance(self):
            self.wins = {"Alice": 1, "Bob": 0}
            self.current_game_number = 2
            self.current_game = swapped_game

    series = SwappingSeries()
    config = default_config(names=("Alice", "Bob"), match=SetupMatch.NORMAL)
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(GameStartPayload(first_game, lambda _config: series, snapshot, series))
    layout = compute_layout((1200, 800))
    next_button = screen._overlay_buttons(layout)[0]

    click_center(screen, next_button.rect)

    assert screen.game is first_game
    assert screen._series is series
    assert screen._overlay_visible() is True
    screen.draw(pygame.Surface(layout.window_size), layout)


def test_game_screen_series_tie_replay_shows_message_and_advances_game_number():
    series = MatchSeries(("Alice", "Bob"), 0, MatchKind.NORMAL, seed=42)
    game = series.current_game
    for player in game.players:
        player.pool.clear()
        player.rack.clear()
    settle_game(game, None)
    calls = []

    def starter(config):
        calls.append(config)
        return series

    config = default_config(names=("Alice", "Bob"), match=SetupMatch.NORMAL)
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)
    screen, _theme, _assets, switches = make_render_screen()
    screen.enter(GameStartPayload(game, starter, snapshot, series))
    layout = compute_layout((1200, 800))

    assert screen._overlay_heading() == "Alice and Bob tie"
    assert screen._overlay_reason() == (
        "No moves remain. Alice and Bob have the fewest tiles left. "
        "The game will be replayed. No score change."
    )
    assert screen._overlay_count_lines() == [
        "Alice: 0 of 2 wins",
        "Bob: 0 of 2 wins",
    ]
    next_button = screen._overlay_buttons(layout)[0]
    assert next_button.label == "Next Game"
    assert next_button.enabled is True

    click_center(screen, next_button.rect)

    assert series.wins == {"Alice": 0, "Bob": 0}
    assert series.current_game_number == 2
    assert screen.game is series.current_game
    assert screen.game is not game
    assert screen.game.game_over is False
    assert screen._overlay_visible() is False
    assert calls == []
    assert switches == []


def test_game_screen_series_completion_shows_winner_and_new_game_restarts():
    series = MatchSeries(("Alice", "Bob"), 0, MatchKind.NORMAL, seed=42)
    settle_game(series.current_game, "Alice")
    series.advance()
    game = series.current_game
    settle_game(game, "Alice")
    assert series.wins == {"Alice": 1, "Bob": 0}
    new_series = MatchSeries(("Alice", "Bob"), 0, MatchKind.NORMAL, seed=99)
    calls = []

    def starter(config):
        calls.append(config)
        return new_series

    config = default_config(
        names=("Alice", "Bob"),
        seed=42,
        board=SetupBoard.SPIKE,
        timed=SetupTimer.BLITZ,
        match=SetupMatch.NORMAL,
    )
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)
    screen, _theme, _assets, switches = make_render_screen()
    screen.enter(GameStartPayload(game, starter, snapshot, series))
    set_all_pending_input_state(screen)
    layout = compute_layout((1200, 800))

    assert screen._series_pending_finished() is True
    assert screen._overlay_heading() == "Alice wins the series"
    assert screen._overlay_count_lines() == [
        "Alice: 2 of 2 wins",
        "Bob: 0 of 2 wins",
    ]
    new_button, return_button = screen._overlay_buttons(layout)
    assert new_button.label == "New Game"
    assert new_button.enabled is True
    assert new_button.action is OverlayAction.NEW_GAME
    assert return_button.label == "Return to Setup"

    click_center(screen, new_button.rect)

    assert calls == [dataclasses.replace(config, seed=None)]
    assert series.wins == {"Alice": 1, "Bob": 0}
    assert screen.game is new_series.current_game
    assert screen._series is new_series
    assert new_series.wins == {"Alice": 0, "Bob": 0}
    assert new_series.current_game_number == 1
    assert screen._setup_snapshot is snapshot
    assert screen._starter is starter
    assert screen._overlay_visible() is False
    assert_input_state_cleared(screen)
    assert switches == []


def test_game_screen_series_new_game_rejects_invalid_starter_series():
    series = MatchSeries(("Alice", "Bob"), 0, MatchKind.NORMAL, seed=42)
    settle_game(series.current_game, "Alice")
    series.advance()
    game = series.current_game
    settle_game(game, "Alice")
    new_series = MatchSeries(("Alice", "Bob"), 0, MatchKind.NORMAL, seed=99)
    invalid_result = SimpleNamespace(current_game=new_series.current_game)
    calls = []

    def starter(config):
        calls.append(config)
        return invalid_result

    config = default_config(names=("Alice", "Bob"), match=SetupMatch.NORMAL)
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(GameStartPayload(game, starter, snapshot, series))
    layout = compute_layout((1200, 800))
    new_button = screen._overlay_buttons(layout)[0]

    click_center(screen, new_button.rect)

    assert len(calls) == 1
    assert screen.game is game
    assert screen._series is series
    assert screen._overlay_visible() is True
    screen.draw(pygame.Surface(layout.window_size), layout)


def test_game_screen_series_next_game_preserves_starting_player():
    series = MatchSeries(("Alice", "Bob"), 1, MatchKind.NORMAL, seed=42)
    game = series.current_game
    assert game.current_player.name == "Bob"
    settle_game(game, "Alice")
    config = default_config(names=("Alice", "Bob"), match=SetupMatch.NORMAL)
    snapshot = SetupSnapshot(("Alice", "Bob"), 1, config)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(GameStartPayload(game, lambda _config: series, snapshot, series))
    layout = compute_layout((1200, 800))
    next_button = screen._overlay_buttons(layout)[0]

    click_center(screen, next_button.rect)

    assert series.wins == {"Alice": 1, "Bob": 0}
    assert series.current_game_number == 2
    assert screen.game is series.current_game
    assert screen.game.current_player.name == "Bob"
    assert screen.game.current_player_index == 1
    assert series.current_game.current_player.name == "Bob"


def test_game_screen_series_return_to_setup_never_advances_series():
    series = MatchSeries(("Alice", "Bob"), 0, MatchKind.NORMAL, seed=42)
    settle_game(series.current_game, "Alice")
    series.advance()
    game = series.current_game
    settle_game(game, "Alice")
    config = default_config(names=("Alice", "Bob"), match=SetupMatch.NORMAL)
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)
    screen, _theme, _assets, switches = make_render_screen()
    screen.enter(GameStartPayload(game, lambda _config: series, snapshot, series))
    layout = compute_layout((1200, 800))
    return_button = screen._overlay_buttons(layout)[1]

    assert return_button.label == "Return to Setup"
    assert return_button.enabled is True
    click_center(screen, return_button.rect)

    assert switches == [(ScreenId.SETUP, None)]
    assert series.wins == {"Alice": 1, "Bob": 0}
    assert series.current_game_number == 2
    assert series.current_game is game
    assert screen.game is game


def test_game_screen_timed_series_shows_clock_then_wins_line():
    game = make_stub_game_with_clock(
        60.0, active_player_index=0, is_running=False
    )
    series = make_series_stub(
        game,
        wins={"Alice": 1, "Bob": 0},
        wins_needed=2,
        current_game_number=2,
    )
    config = default_config(names=("Alice", "Bob"), match=SetupMatch.NORMAL)
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)
    screen, theme, assets, _switches = make_render_screen()
    screen.enter(GameStartPayload(game, lambda _config: series, snapshot, series))
    layout = compute_layout((1200, 800))
    surface = pygame.Surface(layout.window_size)

    screen.draw(surface, layout)

    font_size = selected_panel_size(
        theme, layout, 2, line_count=6, status_line_count=3
    )
    font = theme.get_font(font_size)
    blocks = player_block_rects(layout, theme, 2, font_size, line_count=6)
    assert blocks[0].height == 6 * font.get_linesize()
    inner_width = panel_inner_width(layout, theme)
    for index, (player, block, wins_text) in enumerate(
        zip(game.players, blocks, ["Wins: 1", "Wins: 0"])
    ):
        expected = expected_player_block(
            player,
            font,
            theme,
            assets,
            inner_width,
            block.height,
            clock_text="Clock: 1:00" if index == 0 else None,
            wins_text=wins_text,
            wins_line_index=5,
        )
        inner = pygame.Rect(
            block.x + 2, block.y + 2, block.width - 4, block.height - 4
        )
        expected_inner = pygame.Rect(
            2, 2, block.width - 4, block.height - 4
        )
        assert pygame.image.tobytes(
            surface.subsurface(inner), "RGB"
        ) == pygame.image.tobytes(expected.subsurface(expected_inner), "RGB")
    assert_status_lines(
        surface,
        theme,
        layout,
        2,
        ["Game 2. First to 2 wins.", "Next move: Free", ""],
        line_count=6,
        status_line_count=3,
    )


def test_setup_enter_resets_mode_defaults_and_hint_after_mode_changes():
    screen, _ = make_setup_screen()
    click_center(
        screen, screen._board_rects[BOARD_OPTIONS.index(SetupBoard.SPIKE)]
    )
    click_center(
        screen,
        screen._timed_rects[TIMER_OPTIONS.index(SetupTimer.BULLET)],
    )
    click_center(
        screen,
        screen._match_rects[MATCH_OPTIONS.index(SetupMatch.CHAMPIONSHIP)],
    )
    screen.error_message = "bad"

    screen.enter()

    assert screen.board is SetupBoard.STANDARD
    assert screen.timed is SetupTimer.NONE
    assert screen.match is SetupMatch.SINGLE
    assert screen.hint_message == screen._build_hint()
    assert screen.error_message is None


class FakeTimeSource:
    def __init__(self, start=0.0):
        self.value = start

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


def make_stub_game_with_clock(
    remaining,
    *,
    players=("Alice", "Bob"),
    active_player_index=0,
    is_running=False,
    increment_seconds=None,
    expired_player=None,
):
    stub = GameStub()
    stub.players = [
        make_player(name, rack=[feather_tile()]) for name in players
    ]
    stub.current_player = stub.players[0]
    active_player = (
        None
        if active_player_index is None
        else stub.players[active_player_index]
    )
    stub.clock = SimpleNamespace(
        remaining_seconds=remaining,
        active_player_index=active_player_index,
        active_player=active_player,
        is_running=is_running,
        expired_player=expired_player,
        increment_seconds=increment_seconds,
    )
    stub.update_clock = lambda: False
    return stub


def make_turn_timer_game(
    player_count=2,
    *,
    first_player_index=0,
    board=None,
    alice_rack=None,
    alice_pool=None,
    bob_rack=None,
    names=None,
):
    names = names or ["Alice", "Bob", "Cara", "Dana"][:player_count]
    players = [make_player(name) for name in names]
    players[0].rack[:] = (
        [feather_tile()] if alice_rack is None else alice_rack
    )
    if alice_pool is not None:
        players[0].pool[:] = alice_pool
    if bob_rack is not None:
        players[1].rack[:] = bob_rack
    source = FakeTimeSource()
    clock = TurnTimer()
    game = Game(
        Board() if board is None else board,
        players,
        first_player_index,
        clock=clock,
        time_source=source,
    )
    return game, source


def spy_update_clock(game):
    calls = []
    original = game.update_clock

    def update_clock():
        result = original()
        calls.append(result)
        return result

    game.update_clock = update_clock
    return calls


def make_chess_game(preset=ChessPreset.REGULATION, *, first_player_index=0):
    board = Board()
    board.seed((4, 4), feather_tile())
    alice = make_player("Alice", rack=[feather_tile()])
    bob = make_player("Bob", rack=[feather_tile()])
    source = FakeTimeSource()
    clock = ChessClock(preset)
    game = Game(
        board,
        [alice, bob],
        first_player_index,
        clock=clock,
        time_source=source,
    )
    return game, source


def assert_panel_blocks(
    surface,
    theme,
    assets,
    game,
    layout,
    *,
    clock_lines=None,
    clock_colors=None,
    dimmed=False,
):
    clock = getattr(game, "clock", None)
    line_count = 5 if clock is not None else 4
    player_count = len(game.players)
    font_size = selected_panel_size(
        theme, layout, player_count, line_count=line_count
    )
    font = theme.get_font(font_size)
    blocks = player_block_rects(
        layout, theme, player_count, font_size, line_count=line_count
    )
    inner_width = panel_inner_width(layout, theme)
    for index, (player, block) in enumerate(zip(game.players, blocks)):
        clock_text = (
            None if clock_lines is None else clock_lines[index]
        )
        clock_color = (
            None if clock_colors is None else clock_colors[index]
        )
        expected = expected_player_block(
            player,
            font,
            theme,
            assets,
            inner_width,
            block.height,
            clock_text=clock_text,
            clock_color=clock_color,
            dimmed=dimmed,
        )
        inner = pygame.Rect(
            block.x + 2,
            block.y + 2,
            block.width - 4,
            block.height - 4,
        )
        expected_inner = pygame.Rect(
            2, 2, block.width - 4, block.height - 4
        )
        assert pygame.image.tobytes(
            surface.subsurface(inner), "RGB"
        ) == pygame.image.tobytes(
            expected.subsurface(expected_inner), "RGB"
        )
    return blocks


@pytest.mark.parametrize(
    ("remaining", "expected"),
    [
        (300.0, "5:00"),
        (299.2, "5:00"),
        (61.0, "1:01"),
        (7.0, "0:07"),
        (0, "0:00"),
        (-5, "0:00"),
        (4520, "75:20"),
    ],
)
def test_game_screen_turn_timer_formats_clock_line(remaining, expected):
    game = make_stub_game_with_clock(
        remaining, active_player_index=0, is_running=False
    )
    screen, theme, assets, _switches = make_render_screen()
    screen.enter(game)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface(layout.window_size)

    screen.draw(surface, layout)

    assert_panel_blocks(
        surface,
        theme,
        assets,
        game,
        layout,
        clock_lines=[f"Clock: {expected}", ""],
    )


@pytest.mark.parametrize("size", [(800, 600), (1200, 800)])
@pytest.mark.parametrize("player_count", [2, 4])
def test_game_screen_turn_timer_display_fits_panel(size, player_count):
    game, source = make_turn_timer_game(
        player_count=player_count, first_player_index=1
    )
    source.advance(15)
    screen, theme, assets, _switches = make_render_screen()
    screen.enter(game)
    layout = compute_layout(size)
    surface = pygame.Surface(size)

    screen.draw(surface, layout)

    clock_lines = ["", "Clock: 0:45", "", ""][:player_count]
    clock_colors = [None, theme.accent, None, None][:player_count]
    blocks = assert_panel_blocks(
        surface,
        theme,
        assets,
        game,
        layout,
        clock_lines=clock_lines,
        clock_colors=clock_colors,
    )
    assert len({block.height for block in blocks}) == 1
    font_size = selected_panel_size(
        theme, layout, player_count, line_count=5
    )
    assert blocks[0].height == 5 * theme.get_font(font_size).get_linesize()
    statuses = status_line_rects(
        layout, theme, player_count, line_count=5
    )
    buttons = panel_button_rects(layout, theme)
    assert blocks[-1].bottom <= statuses[0].top - theme.gap
    assert statuses[-1].bottom <= buttons[0].top - theme.gap
    assert layout.panel_rect.contains(blocks[-1])
    assert layout.panel_rect.contains(statuses[0])
    assert layout.panel_rect.contains(statuses[-1])
    for button in buttons:
        assert button.bottom <= layout.panel_rect.bottom
        assert button.left >= layout.panel_rect.left
        assert button.right <= layout.panel_rect.right
    assert_accent_blocks(surface, blocks, theme, accent_index=1)
    assert_status_lines(
        surface,
        theme,
        layout,
        player_count,
        ["Next move: Free", ""],
        line_count=5,
    )


def test_game_screen_turn_timer_without_active_index_shows_no_countdown():
    game = make_stub_game_with_clock(
        60.0, active_player_index=None, is_running=True
    )
    screen, theme, assets, _switches = make_render_screen()
    screen.enter(game)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface(layout.window_size)

    screen.draw(surface, layout)

    blocks = assert_panel_blocks(
        surface,
        theme,
        assets,
        game,
        layout,
        clock_lines=["", ""],
    )
    assert_accent_blocks(surface, blocks, theme, accent_index=0)


def test_game_screen_chess_display_shows_banks_increment_and_active_accent():
    game, source = make_chess_game(
        ChessPreset.REGULATION, first_player_index=0
    )
    source.advance(10)
    screen, theme, assets, _switches = make_render_screen()
    screen.enter(game)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface(layout.window_size)

    screen.draw(surface, layout)

    blocks = assert_panel_blocks(
        surface,
        theme,
        assets,
        game,
        layout,
        clock_lines=["Clock: 4:50 +6s", "Clock: 5:00 +6s"],
        clock_colors=[theme.accent, None],
    )
    assert_accent_blocks(surface, blocks, theme, accent_index=0)


def test_game_screen_chess_display_switches_after_timed_end_turn():
    game, source = make_chess_game(ChessPreset.REGULATION)
    source.advance(2)
    game.end_turn()
    screen, theme, assets, _switches = make_render_screen()
    screen.enter(game)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface(layout.window_size)

    screen.draw(surface, layout)

    blocks = assert_panel_blocks(
        surface,
        theme,
        assets,
        game,
        layout,
        clock_lines=["Clock: 5:04 +6s", "Clock: 5:00 +6s"],
        clock_colors=[None, theme.accent],
    )
    assert_accent_blocks(surface, blocks, theme, accent_index=1)


def set_all_pending_input_state(screen):
    screen.selected_index = 0
    screen.dragging = True
    screen._pressed_was_selected = True
    screen.pending_action = PendingPlacement(0, (4, 5))
    screen.wind_index = 0
    screen.wind_source = (4, 4)
    screen.exchange_mode = True
    screen.exchange_selection = {0}


def assert_input_state_cleared(screen):
    assert screen.selected_index is None
    assert screen.dragging is False
    assert screen._pressed_was_selected is False
    assert screen.pending_action is None
    assert screen.wind_index is None
    assert screen.wind_source is None
    assert screen.exchange_mode is False
    assert screen.exchange_selection == set()


def test_game_screen_update_polls_clock_once_and_draw_and_events_never_poll():
    game, _source = make_turn_timer_game()
    calls = spy_update_clock(game)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(game)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface(layout.window_size)

    screen.draw(surface, layout)
    screen.handle_event(keydown(pygame.K_a))
    screen.handle_event(keydown(pygame.K_ESCAPE))
    assert calls == []

    screen.update(0)
    assert calls == [False]
    screen.update(0.5)
    assert calls == [False, False]


def test_game_screen_update_does_not_poll_without_live_timed_game():
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(None)
    assert screen.update(0) is None

    finished, _source = make_turn_timer_game()
    finished._outcome = Outcome(
        finished.players[0], EndReason.IMMEDIATE_WIN
    )
    calls = spy_update_clock(finished)
    screen.enter(finished)
    screen.update(0)
    assert screen._overlay_visible() is True
    assert calls == []

    stub = make_stub_game_with_clock(60.0, is_running=True)
    stub.game_over = True
    stub.outcome = None
    stub_calls = []

    def update_clock():
        stub_calls.append(True)
        return False

    stub.update_clock = update_clock
    screen.enter(stub)
    screen.update(0)
    assert screen._overlay_visible() is False
    assert stub_calls == []


def test_game_screen_turn_timeout_rotates_refills_feedback_and_cancels_input():
    board = Board()
    board.seed((4, 4), Tile(Color.RED, Shape.BIRD))
    alice_rack = [Tile(Color.NAVY, Shape.BIRD)]
    alice_pool = [
        Tile(Color.RED, Shape.TURTLE),
        Tile(Color.NAVY, Shape.TURTLE),
        Tile(Color.RED, Shape.BIRD),
        Tile(Color.NAVY, Shape.BIRD),
    ]
    game, source = make_turn_timer_game(
        board=board,
        alice_rack=alice_rack,
        alice_pool=alice_pool,
        bob_rack=[Tile(Color.RED, Shape.TURTLE)],
    )
    calls = spy_update_clock(game)
    screen, theme, assets, _switches = make_render_screen()
    screen.enter(game)
    set_all_pending_input_state(screen)
    source.advance(60)

    screen.update(0)

    assert calls == [True]
    assert game.outcome is None
    assert game.current_player is game.players[1]
    assert len(game.players[0].rack) == 5
    assert game.players[0].pool == []
    assert game.clock.remaining_seconds == 60.0
    assert screen._feedback_text == "Alice's turn timed out. Rack refilled."
    assert screen._feedback_time == 2.0
    assert_input_state_cleared(screen)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    blocks = assert_panel_blocks(
        surface,
        theme,
        assets,
        game,
        layout,
        clock_lines=["", "Clock: 1:00"],
        clock_colors=[None, theme.accent],
    )
    assert_accent_blocks(surface, blocks, theme, accent_index=1)
    assert_status_text(
        surface,
        theme,
        layout,
        "Alice's turn timed out. Rack refilled.",
    )


def test_game_screen_turn_timeout_forced_pass_opens_overlay_without_feedback():
    board = Board()
    board.seed((4, 4), Tile(Color.RED, Shape.BIRD))
    game, source = make_turn_timer_game(
        board=board,
        alice_rack=[Tile(Color.NAVY, Shape.TURTLE)],
        bob_rack=[
            Tile(Color.NAVY, Shape.TURTLE),
            Tile(Color.NAVY, Shape.TURTLE),
        ],
    )
    calls = spy_update_clock(game)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(game)
    set_all_pending_input_state(screen)
    source.advance(60)

    screen.update(0)

    assert calls == [True]
    assert game.game_over is True
    assert screen._overlay_visible() is True
    assert screen._feedback_text == ""
    assert screen._feedback_time == 0.0
    assert_input_state_cleared(screen)


def test_game_screen_chess_timeout_sets_outcome_overlay_reason_and_frozen_bank():
    game, source = make_chess_game(ChessPreset.BULLET)
    calls = spy_update_clock(game)
    screen, theme, assets, _switches = make_render_screen()
    screen.enter(game)
    set_all_pending_input_state(screen)
    count_lines = screen._overlay_count_lines()
    source.advance(90)

    screen.update(0)

    assert calls == [True]
    assert game.outcome == Outcome(game.players[1], EndReason.TIMEOUT)
    assert screen._overlay_visible() is True
    assert screen._overlay_heading() == "Bob wins"
    assert screen._overlay_reason() == "Alice's time ran out."
    assert screen._overlay_count_lines() == count_lines == [
        "Alice — 1 tile left",
        "Bob — 1 tile left",
    ]
    assert screen._feedback_text == ""
    assert_input_state_cleared(screen)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    blocks = assert_panel_blocks(
        surface,
        theme,
        assets,
        game,
        layout,
        clock_lines=["Clock: 0:00 +4s", "Clock: 1:30 +4s"],
        dimmed=True,
    )
    assert_accent_blocks(
        surface, blocks, theme, accent_index=1, dimmed=True
    )


def test_game_screen_overlay_timeout_reason_falls_back_to_non_winner():
    players = [make_player("Alice"), make_player("Bob")]
    game = make_finished_game(players, players[0], EndReason.TIMEOUT)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(game)

    assert screen._overlay_reason() == "Bob's time ran out."

    outsider = make_finished_game(
        players, make_player("Zoe"), EndReason.TIMEOUT
    )
    screen.enter(outsider)
    assert screen._overlay_reason() == "Alice's time ran out."

    no_other = GameStub()
    no_other.game_over = True
    no_other.outcome = Outcome(players[0], EndReason.TIMEOUT)
    screen.enter(no_other)
    assert screen._overlay_reason() == "Time ran out."


def test_game_screen_chess_timeout_freeze_stops_polling_and_display():
    game, source = make_chess_game(ChessPreset.BULLET)
    calls = spy_update_clock(game)
    screen, theme, assets, _switches = make_render_screen()
    screen.enter(game)
    source.advance(90)
    screen.update(0)
    assert calls == [True]
    assert game.clock.remaining_seconds == (0.0, 90.0)
    layout = compute_layout((1200, 800))
    first = pygame.Surface(layout.window_size)
    screen.draw(first, layout)

    source.advance(1000)
    screen.update(0)
    second = pygame.Surface(layout.window_size)
    screen.draw(second, layout)

    assert calls == [True]
    assert game.clock.remaining_seconds == (0.0, 90.0)
    assert pygame.image.tobytes(first, "RGB") == pygame.image.tobytes(
        second, "RGB"
    )
    assert_panel_blocks(
        second,
        theme,
        assets,
        game,
        layout,
        clock_lines=["Clock: 0:00 +4s", "Clock: 1:30 +4s"],
        dimmed=True,
    )


def test_game_screen_immediate_win_freezes_turn_timer_and_stops_polling():
    game, source = make_turn_timer_game(
        alice_rack=[Tile(Color.YELLOW, Shape.FEATHER)],
        alice_pool=[],
    )
    source.advance(10)
    game.place_tile(0, (4, 4))
    calls = spy_update_clock(game)
    screen, theme, assets, _switches = make_render_screen()
    screen.enter(game)
    layout = compute_layout((1200, 800))
    first = pygame.Surface(layout.window_size)
    screen.draw(first, layout)
    assert game.clock.remaining_seconds == 50.0

    source.advance(100)
    screen.update(0)
    second = pygame.Surface(layout.window_size)
    screen.draw(second, layout)

    assert calls == []
    assert game.clock.remaining_seconds == 50.0
    assert pygame.image.tobytes(first, "RGB") == pygame.image.tobytes(
        second, "RGB"
    )
    assert_panel_blocks(
        second,
        theme,
        assets,
        game,
        layout,
        clock_lines=["Clock: 0:50", ""],
        dimmed=True,
    )


def test_game_screen_forced_pass_freezes_turn_timer_and_stops_polling():
    board = Board()
    board.seed((4, 4), Tile(Color.RED, Shape.BIRD))
    game, source = make_turn_timer_game(
        board=board,
        alice_rack=[Tile(Color.NAVY, Shape.TURTLE)],
        bob_rack=[
            Tile(Color.NAVY, Shape.TURTLE),
            Tile(Color.NAVY, Shape.TURTLE),
        ],
    )
    source.advance(15)
    game.end_turn()
    assert game.outcome == Outcome(game.players[0], EndReason.FORCED_PASS)
    calls = spy_update_clock(game)
    screen, theme, assets, _switches = make_render_screen()
    screen.enter(game)
    layout = compute_layout((1200, 800))
    first = pygame.Surface(layout.window_size)
    screen.draw(first, layout)
    assert game.clock.remaining_seconds == 45.0

    source.advance(100)
    screen.update(0)
    second = pygame.Surface(layout.window_size)
    screen.draw(second, layout)

    assert calls == []
    assert game.clock.remaining_seconds == 45.0
    assert pygame.image.tobytes(first, "RGB") == pygame.image.tobytes(
        second, "RGB"
    )
    assert_panel_blocks(
        second,
        theme,
        assets,
        game,
        layout,
        clock_lines=["Clock: 0:45", ""],
        dimmed=True,
    )


def test_game_screen_untimed_payloads_draw_four_line_blocks_and_never_poll():
    screen, theme, assets, _switches = make_render_screen()
    layout = compute_layout((1200, 800))

    fake = GameStub()
    fake.players = [
        make_player("Alice", rack=[feather_tile()]),
        make_player("Bob", rack=[feather_tile()]),
    ]
    fake.current_player = fake.players[0]
    screen.enter(fake)
    assert screen.update(0) is None
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    blocks = assert_panel_blocks(surface, theme, assets, fake, layout)
    assert len({block.height for block in blocks}) == 1
    font_size = selected_panel_size(theme, layout, 2)
    assert blocks[0].height == 4 * theme.get_font(font_size).get_linesize()

    game = Game(
        Board(),
        [make_player("Alice", rack=[feather_tile()]),
         make_player("Bob", rack=[feather_tile()])],
        0,
    )
    calls = spy_update_clock(game)
    screen.enter(game)
    screen.update(0)
    assert calls == []
    assert game.clock is None
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_panel_blocks(surface, theme, assets, game, layout)

    explicit_none = make_stub_game_with_clock(60.0)
    explicit_none.clock = None
    stub_calls = []

    def update_clock():
        stub_calls.append(True)
        return False

    explicit_none.update_clock = update_clock
    screen.enter(explicit_none)
    screen.update(0)
    assert stub_calls == []
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_panel_blocks(surface, theme, assets, explicit_none, layout)


def make_malformed_clock_payload(case):
    stub = make_stub_game_with_clock(60.0)
    clock = stub.clock
    if case == "string-remaining-seconds":
        clock.remaining_seconds = "60"
    elif case == "bool-remaining-seconds":
        clock.remaining_seconds = True
    elif case == "three-bank-tuple":
        clock.remaining_seconds = (60.0, 60.0, 60.0)
    elif case == "string-bank":
        clock.remaining_seconds = (60.0, "60")
    elif case == "bool-bank":
        clock.remaining_seconds = (60.0, True)
    elif case == "missing-remaining-seconds":
        del clock.remaining_seconds
    elif case == "bool-increment-seconds":
        clock.increment_seconds = True
    elif case == "string-increment-seconds":
        clock.increment_seconds = "6"
    elif case == "missing-increment-seconds":
        del clock.increment_seconds
    elif case == "bool-active-player-index":
        clock.active_player_index = True
    elif case == "string-active-player-index":
        clock.active_player_index = "0"
    elif case == "out-of-range-active-player-index":
        clock.active_player_index = 2
    elif case == "negative-active-player-index":
        clock.active_player_index = -1
    elif case == "missing-active-player-index":
        del clock.active_player_index
    elif case == "active-player-not-player":
        clock.active_player = object()
    elif case == "missing-active-player":
        del clock.active_player
    elif case == "expired-player-not-player":
        clock.expired_player = object()
    elif case == "missing-expired-player":
        del clock.expired_player
    elif case == "is-running-not-bool":
        clock.is_running = "yes"
    elif case == "missing-is-running":
        del clock.is_running
    elif case == "missing-update-clock":
        del stub.update_clock
    elif case == "non-callable-update-clock":
        stub.update_clock = 5
    else:
        raise AssertionError(case)
    return stub


@pytest.mark.parametrize(
    ("case", "field"),
    [
        ("string-remaining-seconds", "remaining_seconds"),
        ("bool-remaining-seconds", "remaining_seconds"),
        ("three-bank-tuple", "remaining_seconds"),
        ("string-bank", "remaining_seconds"),
        ("bool-bank", "remaining_seconds"),
        ("missing-remaining-seconds", "remaining_seconds"),
        ("bool-increment-seconds", "increment_seconds"),
        ("string-increment-seconds", "increment_seconds"),
        ("missing-increment-seconds", "increment_seconds"),
        ("bool-active-player-index", "active_player_index"),
        ("string-active-player-index", "active_player_index"),
        ("out-of-range-active-player-index", "active_player_index"),
        ("negative-active-player-index", "active_player_index"),
        ("missing-active-player-index", "active_player_index"),
        ("active-player-not-player", "active_player"),
        ("missing-active-player", "active_player"),
        ("expired-player-not-player", "expired_player"),
        ("missing-expired-player", "expired_player"),
        ("is-running-not-bool", "is_running"),
        ("missing-is-running", "is_running"),
        ("missing-update-clock", "update_clock"),
        ("non-callable-update-clock", "update_clock"),
    ],
)
def test_game_screen_enter_rejects_malformed_clock(case, field):
    screen, _theme, _assets, _switches = make_render_screen()
    invalid = make_malformed_clock_payload(case)

    with pytest.raises(TypeError, match=field):
        screen.enter(invalid)

    assert screen.game is None


def test_game_screen_rejected_clock_leaves_previous_game_in_place():
    screen, _theme, _assets, _switches = make_render_screen()
    valid = make_stub_game_with_clock(60.0)
    screen.enter(valid)
    invalid = make_malformed_clock_payload("string-remaining-seconds")

    with pytest.raises(TypeError, match="remaining_seconds"):
        screen.enter(invalid)

    assert screen.game is valid


def test_game_screen_accepts_clock_with_list_banks_and_optional_none_fields():
    game = make_stub_game_with_clock(
        [60.0, 30.0],
        active_player_index=None,
        increment_seconds=None,
    )
    game.clock.active_player = None
    game.clock.expired_player = None
    screen, theme, assets, _switches = make_render_screen()

    screen.enter(game)

    assert screen.game is game
    layout = compute_layout((1200, 800))
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_panel_blocks(
        surface,
        theme,
        assets,
        game,
        layout,
        clock_lines=["Clock: 1:00", "Clock: 0:30"],
    )


def test_setup_player_kind_and_difficulty_enums_and_config_defaults():
    assert [member.name for member in SetupPlayerKind] == [
        "HUMAN",
        "COMPUTER",
    ]
    assert [member.name for member in SetupDifficulty] == [
        "EASY",
        "NORMAL",
        "HARD",
    ]
    config = SetupConfig(
        ("Alice", "Bob"),
        0,
        None,
        SetupBoard.STANDARD,
        SetupTimer.NONE,
        SetupMatch.SINGLE,
    )
    assert config.kinds == (
        SetupPlayerKind.HUMAN,
        SetupPlayerKind.HUMAN,
    )
    assert config.difficulty is SetupDifficulty.NORMAL

    explicit = SetupConfig(
        ("Alice", "Bob"),
        0,
        None,
        SetupBoard.STANDARD,
        SetupTimer.NONE,
        SetupMatch.SINGLE,
        kinds=(SetupPlayerKind.COMPUTER, SetupPlayerKind.HUMAN),
        difficulty=SetupDifficulty.HARD,
    )
    assert explicit.kinds == (
        SetupPlayerKind.COMPUTER,
        SetupPlayerKind.HUMAN,
    )
    assert explicit.difficulty is SetupDifficulty.HARD


def test_setup_screen_defaults_and_reset_include_kinds_and_difficulty():
    screen, _ = make_setup_screen()
    assert [getattr(screen, f"kind_{slot}") for slot in range(1, 5)] == [
        SetupPlayerKind.HUMAN
    ] * 4
    assert screen.difficulty is SetupDifficulty.NORMAL

    click_center(screen, screen._kind_rects[1][1])
    click_center(screen, screen._difficulty_rects[2])
    screen.enter()

    assert [getattr(screen, f"kind_{slot}") for slot in range(1, 5)] == [
        SetupPlayerKind.HUMAN
    ] * 4
    assert screen.difficulty is SetupDifficulty.NORMAL
    assert (
        screen.name_1,
        screen.name_2,
        screen.name_3,
        screen.name_4,
    ) == ("Player 1", "Player 2", "Player 3", "Player 4")


def test_setup_kind_toggle_click_renumbers_and_restores_human_names():
    screen, _ = make_setup_screen()
    screen.name_1 = "Alice"
    screen.name_2 = "Bob"

    click_center(screen, screen._kind_rects[1][1])

    assert screen.focused_control == "kind_2"
    assert screen.kind_2 is SetupPlayerKind.COMPUTER
    assert screen.name_2 == "Computer 1"
    assert screen.kind_1 is SetupPlayerKind.HUMAN
    assert screen.name_1 == "Alice"

    click_center(screen, screen._kind_rects[0][1])

    assert screen.focused_control == "kind_1"
    assert screen.kind_1 is SetupPlayerKind.COMPUTER
    assert screen.kind_2 is SetupPlayerKind.COMPUTER
    assert screen.name_1 == "Computer 1"
    assert screen.name_2 == "Computer 2"

    click_center(screen, screen._kind_rects[1][0])

    assert screen.focused_control == "kind_2"
    assert screen.kind_2 is SetupPlayerKind.HUMAN
    assert screen.name_2 == "Bob"
    assert screen.name_1 == "Computer 1"

    click_center(screen, screen._kind_rects[0][0])

    assert screen.kind_1 is SetupPlayerKind.HUMAN
    assert screen.name_1 == "Alice"
    assert screen.name_2 == "Bob"


def test_setup_computer_name_field_is_disabled_and_click_does_nothing():
    screen, _ = make_setup_screen()
    click_center(screen, screen._kind_rects[1][1])
    screen.focused_control = "kind_2"

    click_center(screen, screen._name_rects[1])

    assert screen.focused_control == "kind_2"
    screen.focused_control = "name_2"
    type_text(screen, "ignored")
    assert screen.name_2 == "Computer 1"
    press(screen, pygame.K_BACKSPACE)
    assert screen.name_2 == "Computer 1"

    screen.focused_control = "name_1"
    click_center(screen, screen._name_rects[1])
    assert screen.focused_control == "name_1"


def test_setup_kind_and_difficulty_keyboard_controls_and_focus_advance():
    screen, _ = make_setup_screen()
    screen.focused_control = "name_1"
    press(screen, pygame.K_RIGHT)
    assert screen.focused_control == "kind_1"
    press(screen, pygame.K_RIGHT)
    assert screen.kind_1 is SetupPlayerKind.COMPUTER
    assert screen.name_1 == "Computer 1"
    press(screen, pygame.K_LEFT)
    assert screen.kind_1 is SetupPlayerKind.HUMAN
    assert screen.name_1 == "Player 1"
    press(screen, pygame.K_UP)
    assert screen.kind_1 is SetupPlayerKind.COMPUTER
    press(screen, pygame.K_DOWN)
    assert screen.kind_1 is SetupPlayerKind.HUMAN
    press(screen, pygame.K_SPACE)
    assert screen.focused_control == "name_2"

    screen.focused_control = "name_1"
    press(screen, pygame.K_RIGHT)
    click_center(screen, screen._kind_rects[0][1])
    assert screen.kind_1 is SetupPlayerKind.COMPUTER
    assert screen.focused_control == "kind_1"
    press(screen, pygame.K_RETURN)
    assert screen.focused_control == "name_2"

    screen.focused_control = "difficulty"
    seen = []
    for _ in range(4):
        press(screen, pygame.K_RIGHT)
        seen.append(screen.difficulty)
    assert seen == [
        SetupDifficulty.HARD,
        SetupDifficulty.EASY,
        SetupDifficulty.NORMAL,
        SetupDifficulty.HARD,
    ]
    press(screen, pygame.K_UP)
    assert screen.difficulty is SetupDifficulty.NORMAL
    press(screen, pygame.K_DOWN)
    assert screen.difficulty is SetupDifficulty.HARD
    press(screen, pygame.K_LEFT)
    assert screen.difficulty is SetupDifficulty.NORMAL
    press(screen, pygame.K_SPACE)
    assert screen.focused_control == "board"

    screen.focused_control = "difficulty"
    click_center(screen, screen._difficulty_rects[0])
    assert screen.difficulty is SetupDifficulty.EASY
    assert screen.focused_control == "difficulty"


def test_setup_count_reduction_hides_and_renumbers_computers_and_reset_on_grow():
    calls = []

    def starter(config):
        calls.append(config)
        return object()

    screen, _ = make_setup_screen(starter=starter)
    click_center(screen, screen._count_button_rects[2])
    click_center(screen, screen._kind_rects[1][1])
    click_center(screen, screen._kind_rects[3][1])
    assert screen.name_2 == "Computer 1"
    assert screen.name_4 == "Computer 2"

    click_center(screen, screen._count_button_rects[1])
    assert screen.name_2 == "Computer 1"

    click_center(screen, screen._count_button_rects[2])
    assert screen.kind_4 is SetupPlayerKind.HUMAN
    assert screen.name_4 == "Player 4"
    assert screen.name_2 == "Computer 1"
    assert screen.kind_2 is SetupPlayerKind.COMPUTER

    screen.focused_control = "start"
    press(screen, pygame.K_RETURN)
    assert calls[-1].kinds == (
        SetupPlayerKind.HUMAN,
        SetupPlayerKind.COMPUTER,
        SetupPlayerKind.HUMAN,
        SetupPlayerKind.HUMAN,
    )
    assert calls[-1].names == (
        "Player 1",
        "Computer 1",
        "Player 3",
        "Player 4",
    )


def test_setup_typed_human_duplicate_of_computer_name_fails_validation():
    calls = []

    def starter(config):
        calls.append(config)
        return object()

    screen, switches = make_setup_screen(starter=starter)
    click_center(screen, screen._kind_rects[0][1])
    assert screen.name_1 == "Computer 1"
    screen.name_2 = "Computer 1"
    screen.focused_control = "start"
    press(screen, pygame.K_RETURN)

    assert screen.error_message == "Player 2 name duplicates Player 1."
    assert calls == []
    assert switches == []


def test_setup_start_passes_kinds_and_difficulty_in_config():
    calls = []

    def starter(config):
        calls.append(config)
        return object()

    screen, _ = make_setup_screen(starter=starter)
    click_center(screen, screen._kind_rects[1][1])
    click_center(screen, screen._difficulty_rects[2])
    screen.focused_control = "start"
    press(screen, pygame.K_RETURN)

    assert calls == [
        default_config(
            names=("Player 1", "Computer 1"),
            kinds=(SetupPlayerKind.HUMAN, SetupPlayerKind.COMPUTER),
            difficulty=SetupDifficulty.HARD,
        )
    ]


def test_default_starter_propagates_kinds_and_difficulty_to_game_and_series():
    game = app_module.default_starter(
        default_config(
            kinds=(SetupPlayerKind.COMPUTER, SetupPlayerKind.HUMAN),
            difficulty=SetupDifficulty.EASY,
        )
    )
    assert [player.kind for player in game.players] == [
        PlayerKind.COMPUTER,
        PlayerKind.HUMAN,
    ]
    assert game.difficulty is Difficulty.EASY

    series = app_module.default_starter(
        default_config(
            names=("Computer 1", "Alice"),
            match=SetupMatch.NORMAL,
            kinds=(SetupPlayerKind.COMPUTER, SetupPlayerKind.HUMAN),
            difficulty=SetupDifficulty.HARD,
        )
    )
    assert isinstance(series, MatchSeries)
    first = series.current_game
    assert [player.kind for player in first.players] == [
        PlayerKind.COMPUTER,
        PlayerKind.HUMAN,
    ]
    assert first.difficulty is Difficulty.HARD
    for player in first.players:
        player.pool.clear()
        player.rack.clear()
    first._outcome = Outcome(first.players[1], EndReason.FORCED_PASS)
    series.advance()
    second = series.current_game
    assert [player.kind for player in second.players] == [
        PlayerKind.COMPUTER,
        PlayerKind.HUMAN,
    ]
    assert second.difficulty is Difficulty.HARD


def test_setup_plain_layout_places_toggles_and_difficulty_without_overlap():
    for size in ((800, 600), (1200, 800), (1600, 1000)):
        screen, _ = make_setup_screen()
        screen.player_count = 4
        _surface, layout = draw_screen(screen, size)

        assert len(screen._kind_rects) == 4
        for slot, (name_rect, pair) in enumerate(
            zip(screen._name_rects, screen._kind_rects), start=1
        ):
            human_rect, computer_rect = pair
            assert human_rect.y == name_rect.y
            assert human_rect.height == name_rect.height
            assert computer_rect.y == name_rect.y
            assert computer_rect.height == name_rect.height
            assert human_rect.left > name_rect.right
            assert human_rect.right < computer_rect.left
        assert len(screen._difficulty_rects) == 3
        assert screen._difficulty_heading_rect.bottom <= (
            screen._difficulty_rects[0].top
        )
        assert screen._difficulty_heading_rect.left > screen._radio_rects[0].right
        assert screen._difficulty_rects[0].left > screen._radio_rects[0].right

        rects = [
            *screen._count_button_rects,
            *screen._name_rects,
            *[rect for pair in screen._kind_rects for rect in pair],
            *screen._radio_rects,
            screen._difficulty_heading_rect,
            *screen._difficulty_rects,
            screen._board_heading_rect,
            *screen._board_rects,
            screen._timed_heading_rect,
            *screen._timed_rects,
            screen._match_heading_rect,
            *screen._match_rects,
            screen._hint_rect,
            screen._error_rect,
            screen._start_rect,
        ]
        for rect in rects:
            assert rect.width > 0
            assert rect.height > 0
            assert layout.content_rect.contains(rect), (size, rect)
        for index, left in enumerate(rects):
            for right in rects[index + 1 :]:
                assert not left.colliderect(right), (size, left, right)


@pytest.mark.parametrize(
    ("size", "player_count"),
    [((800, 600), 2), ((1200, 800), 2), ((1200, 800), 4)],
)
def test_abyssal_setup_layout_places_toggle_rows_and_difficulty_in_tip(
    size, player_count
):
    pygame.font.init()
    layout = compute_layout(size)
    screen = SetupScreen(AbyssalTheme(), object(), lambda _id: None)
    screen.player_count = player_count

    screen._set_rects(layout)

    metrics = screen._themed_metrics
    tip = metrics["tip_rect"]
    assert len(screen._kind_rects) == player_count
    for name_rect, pair in zip(
        screen._name_rects, screen._kind_rects
    ):
        human_rect, computer_rect = pair
        assert human_rect.y == name_rect.y
        assert human_rect.height == name_rect.height
        assert name_rect.right < human_rect.left
        assert human_rect.right < computer_rect.left
        assert computer_rect.right <= metrics["lx"] + metrics["left_width"]
    assert screen._difficulty_heading_rect.top >= tip.top
    assert screen._difficulty_heading_rect.bottom <= (
        screen._difficulty_rects[0].top
    )
    assert screen._difficulty_rects[-1].bottom <= tip.bottom
    for rect in screen._difficulty_rects:
        assert tip.contains(rect)
    rects = [
        *screen._name_rects,
        *[rect for pair in screen._kind_rects for rect in pair],
        *screen._radio_rects,
        screen._difficulty_heading_rect,
        *screen._difficulty_rects,
        screen._board_heading_rect,
        *screen._board_rects,
        screen._timed_heading_rect,
        *screen._timed_rects,
        screen._match_heading_rect,
        *screen._match_rects,
        screen._hint_rect,
        screen._error_rect,
        screen._start_rect,
    ]
    for rect in rects:
        assert rect.width > 0
        assert rect.height > 0
        assert metrics["card"].contains(rect), (size, rect)
    for index, left in enumerate(rects):
        for right in rects[index + 1 :]:
            assert not left.colliderect(right), (size, left, right)

    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    surface2 = pygame.Surface(layout.window_size)
    click_center(screen, screen._kind_rects[0][1])
    click_center(screen, screen._difficulty_rects[0])
    screen.draw(surface2, layout)
    assert pygame.image.tobytes(surface, "RGB") != pygame.image.tobytes(
        surface2, "RGB"
    )


def make_computer_game(
    *,
    first_rack=None,
    first_pool=None,
    second_kind=PlayerKind.HUMAN,
):
    first = make_player(
        "Computer 1",
        rack=[feather_tile()] if first_rack is None else first_rack,
        pool=[] if first_pool is None else first_pool,
    )
    first.kind = PlayerKind.COMPUTER
    second = make_player(
        "Computer 2" if second_kind is PlayerKind.COMPUTER else "Bob",
        rack=[feather_tile()],
    )
    second.kind = second_kind
    return Game(Board(), [first, second], 0)


def test_game_screen_computer_turn_applies_one_action_per_interval():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    refill = Tile(Color.RED, Shape.FLOWER)
    game = make_computer_game(first_rack=[tile], first_pool=[refill])
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(game)

    assert screen._computer_timer == 0.0
    screen.update(0.3)
    assert game.board.tile_at((4, 4)) is None
    assert game.current_player is game.players[0]
    assert screen._computer_timer == pytest.approx(0.3)

    screen.update(0.3)
    assert game.board.tile_at((4, 4)) == tile
    assert game.current_player is game.players[0]
    assert game.players[0].rack == []
    assert game.players[0].pool == [refill]
    assert screen._computer_timer == pytest.approx(0.0)

    screen.update(0.59)
    assert game.current_player is game.players[0]
    assert screen._computer_timer == pytest.approx(0.59)

    screen.update(0.01)
    assert game.current_player is game.players[1]
    assert game.players[0].rack == [refill]
    assert screen._computer_timer == 0.0

    screen.update(5.0)
    assert game.current_player is game.players[1]
    assert game.players[1].rack == [feather_tile()]
    assert screen._computer_timer == 0.0


def test_game_screen_computer_turn_applies_at_most_one_action_large_dt():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    refill = Tile(Color.RED, Shape.FLOWER)
    game = make_computer_game(first_rack=[tile], first_pool=[refill])
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(game)

    screen.update(5.0)

    assert game.board.tile_at((4, 4)) == tile
    assert game.current_player is game.players[0]
    assert screen._computer_timer == pytest.approx(4.4)

    screen.update(0.0)

    assert game.current_player is game.players[1]
    assert screen._computer_timer == 0.0


def test_game_screen_ignores_game_input_during_computer_turn():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_computer_game(first_rack=[tile])
    screen, theme, _assets, switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    set_all_pending_input_state(screen)
    slot = rack_slots(layout, theme.gap)[0]
    cell = cell_rect(layout, 4, 4)

    screen.handle_event(keydown(pygame.K_ESCAPE))
    screen.handle_event(keydown(pygame.K_a))
    screen.handle_event(keydown(pygame.K_RETURN))
    motion(screen, slot.center)
    click(screen, slot.center)
    release(screen, slot.center)
    click(screen, cell.center)
    click(screen, cell.center, button=3)

    assert game.board.tile_at((4, 4)) is None
    assert screen.selected_index == 0
    assert screen.dragging is True
    assert screen._pressed_was_selected is True
    assert screen.pending_action == PendingPlacement(0, (4, 5))
    assert screen.wind_index == 0
    assert screen.wind_source == (4, 4)
    assert screen.exchange_mode is True
    assert screen.exchange_selection == {0}
    assert switches == []


def test_game_screen_all_computer_game_reaches_overlay_through_updates():
    game = make_computer_game(
        first_rack=[feather_tile()],
        second_kind=PlayerKind.COMPUTER,
    )
    screen, _theme, _assets, switches = make_render_screen()
    screen.enter(game)

    assert screen._overlay_visible() is False
    screen.update(0.59)
    assert screen._overlay_visible() is False
    screen.update(0.01)

    assert game.game_over is True
    assert game.outcome == Outcome(game.players[0], EndReason.IMMEDIATE_WIN)
    assert screen._overlay_visible() is True
    assert screen._computer_timer == 0.0
    assert screen._overlay_heading() == "Computer 1 wins"
    _surface, layout = draw_screen(screen)

    new_button, return_button = screen._overlay_buttons(layout)
    assert new_button.enabled is False
    click_center(screen, return_button.rect)
    assert switches == [(ScreenId.SETUP, None)]


def _drive_all_computer_game_through_updates(
    screen, setup, difficulty, player_count, seed
):
    game = create_game(
        [f"Computer {index + 1}" for index in range(player_count)],
        0,
        seed=seed,
        setup=setup,
        kinds=[PlayerKind.COMPUTER] * player_count,
        difficulty=difficulty,
    )
    screen.enter(game)

    for _ in range(3000):
        screen.update(0.6)
        if game.game_over:
            break

    assert game.game_over, (setup, difficulty, player_count, seed)
    assert screen._overlay_visible()


@pytest.mark.parametrize(
    ("setup", "difficulty", "player_count", "seeds"),
    [
        pytest.param(
            SetupKind.STANDARD, Difficulty.NORMAL, 2, (0, 1), id="standard-normal-2"
        ),
        pytest.param(
            SetupKind.STANDARD, Difficulty.NORMAL, 3, (0, 1), id="standard-normal-3"
        ),
        pytest.param(
            SetupKind.STANDARD, Difficulty.NORMAL, 4, (1, 4, 5), id="standard-normal-4"
        ),
        pytest.param(
            SetupKind.SPIKE, Difficulty.HARD, 4, (3, 0, 1), id="spike-hard-4"
        ),
    ],
)
def test_game_screen_all_computer_games_terminate_through_updates(
    setup, difficulty, player_count, seeds
):
    screen, _theme, _assets, _switches = make_render_screen()
    for seed in seeds:
        _drive_all_computer_game_through_updates(
            screen, setup, difficulty, player_count, seed
        )


@pytest.mark.parametrize("setup", list(SetupKind))
@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_game_screen_all_easy_computer_games_terminate_through_updates(
    setup, player_count
):
    screen, _theme, _assets, _switches = make_render_screen()
    for seed in (0, 1):
        _drive_all_computer_game_through_updates(
            screen, setup, Difficulty.EASY, player_count, seed
        )


def test_game_screen_kiddie_easy_two_computers_terminate_through_updates():
    screen, _theme, _assets, _switches = make_render_screen()
    _drive_all_computer_game_through_updates(
        screen, SetupKind.KIDDIE, Difficulty.EASY, 2, 5
    )


def test_game_screen_computer_status_uses_display_name():
    game = make_computer_game()
    screen, theme, _assets, _switches = make_render_screen()
    screen.enter(game)
    layout = compute_layout((1200, 800))
    surface = pygame.Surface(layout.window_size)

    assert screen._status_text() == "Computer 1's turn"
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Computer 1's turn")


def test_game_screen_turn_timeout_ends_computer_turn_and_resets_timer():
    players = [
        make_player("Computer 1", rack=[feather_tile()]),
        make_player("Bob", rack=[feather_tile()]),
    ]
    players[0].kind = PlayerKind.COMPUTER
    source = FakeTimeSource()
    game = Game(Board(), players, 0, clock=TurnTimer(), time_source=source)
    calls = spy_update_clock(game)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(game)
    set_all_pending_input_state(screen)

    screen.update(0.5)
    assert screen._computer_timer == pytest.approx(0.5)
    assert game.board.tile_at((4, 4)) is None

    source.advance(60)
    screen.update(0)

    assert calls == [False, True]
    assert game.outcome is None
    assert game.current_player is game.players[1]
    assert game.board.tile_at((4, 4)) is None
    assert screen._feedback_text == "Computer 1's turn timed out. Rack refilled."
    assert screen._computer_timer == 0.0
    assert_input_state_cleared(screen)

    screen.update(5.0)
    assert game.current_player is game.players[1]
    assert game.board.tile_at((4, 4)) is None
    assert screen._computer_timer == 0.0


def test_game_screen_chess_timeout_during_computer_turn_sets_timeout_outcome():
    alice = make_player("Computer 1", rack=[feather_tile()])
    alice.kind = PlayerKind.COMPUTER
    bob = make_player("Bob", rack=[feather_tile()])
    source = FakeTimeSource()
    clock = ChessClock(ChessPreset.BULLET)
    game = Game(Board(), [alice, bob], 0, clock=clock, time_source=source)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(game)

    screen.update(0.5)
    assert screen._computer_timer == pytest.approx(0.5)
    source.advance(90)
    screen.update(0)

    assert game.outcome == Outcome(bob, EndReason.TIMEOUT)
    assert screen._overlay_visible() is True
    assert screen._overlay_heading() == "Bob wins"
    assert screen._overlay_reason() == "Computer 1's time ran out."
    assert screen._computer_timer == 0.0
    assert game.board.tile_at((4, 4)) is None


def test_game_screen_computer_timer_resets_on_enter_and_new_game():
    finished = make_finished_game(
        [make_player("Alice", rack=[feather_tile()]), make_player("Bob")],
        None,
        EndReason.FORCED_PASS,
    )
    new_game = make_computer_game(first_rack=[feather_tile()])
    config = default_config(names=("Computer 1", "Bob"))
    snapshot = SetupSnapshot(("Computer 1", "Bob"), 0, config)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(GameStartPayload(finished, lambda _config: new_game, snapshot, None))
    assert screen._computer_timer == 0.0

    screen._computer_timer = 0.5
    layout = compute_layout((1200, 800))
    new_button = screen._overlay_buttons(layout)[0]
    click_center(screen, new_button.rect)

    assert screen.game is new_game
    assert screen._computer_timer == 0.0


def test_game_screen_new_game_preserves_kinds_and_difficulty():
    old_game = make_finished_game(
        [make_player("Computer 1", rack=[feather_tile()]), make_player("Bob")],
        None,
        EndReason.FORCED_PASS,
    )
    config = default_config(
        names=("Computer 1", "Bob"),
        seed=7,
        kinds=(SetupPlayerKind.COMPUTER, SetupPlayerKind.HUMAN),
        difficulty=SetupDifficulty.HARD,
    )
    snapshot = SetupSnapshot(("Computer 1", "Bob"), 0, config)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(
        GameStartPayload(
            old_game, app_module.default_starter, snapshot, None
        )
    )
    layout = compute_layout((1200, 800))
    new_button = screen._overlay_buttons(layout)[0]

    click_center(screen, new_button.rect)

    new_game = screen.game
    assert isinstance(new_game, Game)
    assert [player.kind for player in new_game.players] == [
        PlayerKind.COMPUTER,
        PlayerKind.HUMAN,
    ]
    assert new_game.difficulty is Difficulty.HARD
    assert new_game.current_player is new_game.players[0]
    assert screen._overlay_visible() is False
    assert screen._computer_timer == 0.0

    screen.update(0.6)
    assert new_game.board.tile_at((4, 4)) is not None


def test_game_screen_undo_button_updates_board_rack_and_status():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(
        rack_tiles=[tile],
        pool_tiles=[Tile(Color.RED, Shape.FLOWER)],
    )
    game.place_tile(0, (4, 4))
    assert game.can_undo is True
    screen, theme, _assets, _switches = make_render_screen()
    surface, layout = enter_and_draw(screen, game)
    buttons = panel_button_rects(layout, theme)

    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", True),
            ("Undo", True),
            ("Exchange", False),
            ("Buy Wind (3)", False),
            ("Resign", True),
        ],
    )
    assert buttons[0].right < buttons[1].left
    assert buttons[0].y == buttons[1].y
    assert buttons[0].width == buttons[1].width
    assert buttons[2].top > buttons[0].bottom

    click_center(screen, buttons[1])

    assert game.board.tile_at((4, 4)) is None
    assert game.current_player.rack == [tile]
    assert game.can_undo is False
    assert_input_state_cleared(screen)
    assert screen._feedback_text == ""
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Alice's turn")
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", True),
            ("Undo", False),
            ("Exchange", True),
            ("Buy Wind (3)", False),
            ("Resign", True),
        ],
    )


def test_game_screen_undo_disabled_without_history_ignores_click():
    game = make_placement_game()
    screen, theme, _assets, _switches = make_render_screen()
    surface, layout = enter_and_draw(screen, game)
    buttons = panel_button_rects(layout, theme)
    before = snapshot_game(game)

    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", True),
            ("Undo", False),
            ("Exchange", True),
            ("Buy Wind (3)", False),
            ("Resign", True),
        ],
    )
    click_center(screen, buttons[1])

    assert snapshot_game(game) == before
    assert screen._feedback_text == ""


def test_game_screen_undo_disabled_after_game_over_ignores_click_and_key():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = Game(
        Board(),
        [make_player("Alice", rack=[tile]), make_player("Bob")],
        0,
    )
    game.place_tile(0, (4, 4))
    assert game.game_over is True
    assert game.can_undo is False
    screen, theme, _assets, _switches = make_render_screen()
    surface, layout = enter_and_draw(screen, game)
    buttons = panel_button_rects(layout, theme)
    before = snapshot_game(game)

    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", False),
            ("Undo", False),
            ("Exchange", False),
            ("Buy Wind (3)", False),
            ("Resign", False),
        ],
        dimmed=True,
    )
    click_center(screen, buttons[1])
    screen.handle_event(keydown(pygame.K_z, pygame.KMOD_CTRL))

    assert snapshot_game(game) == before
    assert game.can_undo is False
    assert game.game_over is True


def test_game_screen_themed_layout_shows_undo_control(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((1, 1))
    pygame.font.init()
    theme = AbyssalTheme()
    assets = AssetLoader()
    switches = []
    screen = GameScreen(
        theme,
        assets,
        lambda screen_id, payload=None: switches.append((screen_id, payload)),
    )
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    game = make_placement_game(
        rack_tiles=[tile],
        pool_tiles=[Tile(Color.RED, Shape.FLOWER)],
    )
    game.place_tile(0, (4, 4))
    screen.enter(game)
    layout = compute_layout((1200, 800))
    controls = screen._panel_controls(layout)

    assert [
        (control.label, control.enabled, control.action)
        for control in controls
    ] == [
        ("End Turn", True, PanelAction.END_TURN),
        ("Undo", True, PanelAction.UNDO),
        ("Exchange", False, PanelAction.EXCHANGE),
        ("Buy Wind (3)", False, PanelAction.BUY_WIND),
        ("Resign", True, PanelAction.RESIGN),
    ]
    assert controls[1].rect == panel_button_rects(layout, theme)[1]
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert switches == []


def test_game_screen_ctrl_z_undoes_one_action_and_ignores_repeat():
    game = make_second_placement_game(sunstones=1)
    game.place_tile(0, (4, 5), payment=Payment.SUNSTONE)
    assert game.can_undo is True
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(game)

    screen.handle_event(keydown(pygame.K_z))
    assert game.board.tile_at((4, 5)) is not None

    screen.handle_event(keydown(pygame.K_z, pygame.KMOD_CTRL))
    assert game.board.tile_at((4, 5)) is None
    assert game.board.tile_at((4, 4)) == Tile(Color.YELLOW, Shape.FEATHER)
    assert game.can_undo is True

    screen.handle_event(
        pygame.event.Event(
            pygame.KEYDOWN,
            {"key": pygame.K_z, "mod": pygame.KMOD_CTRL, "repeat": True},
        )
    )
    assert game.board.tile_at((4, 4)) == Tile(Color.YELLOW, Shape.FEATHER)
    assert game.can_undo is True

    screen.handle_event(keydown(pygame.K_z, pygame.KMOD_CTRL))
    assert game.board.tile_at((4, 4)) is None
    assert game.can_undo is False


@pytest.mark.parametrize("undo_source", ["button", "key"])
def test_game_screen_undo_during_computer_turn_ignores_other_input_and_resumes(
    undo_source,
):
    first = Tile(Color.YELLOW, Shape.FEATHER)
    second = Tile(Color.YELLOW, Shape.TURTLE)
    game = make_computer_game(
        first_rack=[first, second],
        first_pool=[Tile(Color.RED, Shape.FLOWER)],
    )
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    buttons = panel_button_rects(layout, theme)
    slot = rack_slots(layout, theme.gap)[0]

    screen.update(0.6)
    placed = game.board.tile_at((4, 4))
    assert placed in (first, second)
    assert game.can_undo is True
    before = snapshot_game(game)

    screen.handle_event(keydown(pygame.K_ESCAPE))
    screen.handle_event(keydown(pygame.K_a))
    click(screen, slot.center)
    release(screen, slot.center)
    click(screen, cell_rect(layout, 4, 4).center)
    click_center(screen, buttons[0])
    click_center(screen, buttons[2])
    click_center(screen, buttons[3])

    assert snapshot_game(game) == before
    assert screen.selected_index is None
    assert screen.pending_action is None
    assert screen.exchange_mode is False

    if undo_source == "button":
        click_center(screen, buttons[1])
    else:
        screen.handle_event(keydown(pygame.K_z, pygame.KMOD_CTRL))

    assert game.board.tile_at((4, 4)) is None
    assert game.current_player is game.players[0]
    assert game.current_player.rack == [first, second]
    assert game.can_undo is False
    assert_input_state_cleared(screen)
    assert screen._computer_timer == 0.0
    assert screen._computer_turn_player is None

    screen.update(0.0)
    screen.update(0.59)
    assert game.board.tile_at((4, 4)) is None
    screen.update(0.01)
    assert game.board.tile_at((4, 4)) == placed
    assert game.can_undo is True


def test_game_screen_undo_during_computer_turn_skips_current_frame_dt():
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    refill = Tile(Color.RED, Shape.FLOWER)
    game = make_computer_game(first_rack=[tile], first_pool=[refill])
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    buttons = panel_button_rects(layout, theme)

    screen.update(0.6)
    assert game.board.tile_at((4, 4)) == tile
    click_center(screen, buttons[1])
    assert game.board.tile_at((4, 4)) is None

    screen.update(1.0)
    assert game.board.tile_at((4, 4)) is None
    assert screen._computer_timer == 0.0
    screen.update(0.59)
    assert game.board.tile_at((4, 4)) is None
    screen.update(0.01)
    assert game.board.tile_at((4, 4)) == tile


def test_game_screen_undo_during_computer_turn_can_return_to_human_player():
    human_tile = Tile(Color.YELLOW, Shape.FEATHER)
    human = make_player(
        "Human",
        rack=[human_tile],
        pool=[Tile(Color.YELLOW, Shape.FLOWER)],
    )
    computer = make_player(
        "Computer 1",
        rack=[Tile(Color.YELLOW, Shape.TURTLE)],
    )
    computer.kind = PlayerKind.COMPUTER
    game = Game(Board(), [human, computer], 0)
    game.place_tile(0, (4, 4))
    game.end_turn()
    assert game.current_player is computer
    assert game.can_undo is True
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    buttons = panel_button_rects(layout, theme)

    click_center(screen, buttons[1])

    assert game.current_player is human
    assert game.board.tile_at((4, 4)) is None
    assert human.rack == [human_tile]
    assert game.can_undo is False
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Human's turn")

    slot = rack_slots(layout, theme.gap)[0]
    click_slot(screen, slot)
    assert screen.selected_index == 0
    click(screen, cell_rect(layout, 4, 4).center)

    assert game.board.tile_at((4, 4)) == human_tile
    assert game.can_undo is True


def test_game_screen_payment_mode_omits_undo_and_ignores_ctrl_z():
    game = make_second_placement_game(sunstones=1)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    click_slot(screen, slot)
    click(screen, cell_rect(layout, 4, 5).center)
    assert screen.pending_action == PendingPlacement(0, (4, 5))
    before = snapshot_game(game)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    labels = [control.label for control in screen._panel_controls(layout)]
    assert all("Undo" not in label for label in labels)
    assert labels == [
        "1 Sunstone (have 1)",
        "2 Halfstones (have 0)",
        "Cancel",
    ]
    screen.handle_event(keydown(pygame.K_z, pygame.KMOD_CTRL))

    assert screen.pending_action == PendingPlacement(0, (4, 5))
    assert snapshot_game(game) == before
    assert game.can_undo is True


def test_game_screen_exchange_mode_omits_undo_and_ignores_ctrl_z():
    game = make_second_placement_game(sunstones=1)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    buttons = panel_button_rects(layout, theme)
    slots = rack_slots(layout, theme.gap)
    click_center(screen, buttons[2])
    click(screen, slots[0].center)
    assert screen.exchange_mode is True
    assert screen.exchange_selection == {0}
    before = snapshot_game(game)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    labels = [control.label for control in screen._panel_controls(layout)]
    assert labels == ["Confirm", "Cancel"]
    screen.handle_event(keydown(pygame.K_z, pygame.KMOD_CTRL))

    assert screen.exchange_mode is True
    assert screen.exchange_selection == {0}
    assert screen.pending_action is None
    assert snapshot_game(game) == before
    assert game.can_undo is True


def test_game_screen_wind_mode_omits_undo_and_ignores_ctrl_z():
    game = make_paid_wind_game(2, 2)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slots = rack_slots(layout, theme.gap)
    click(screen, slots[0].center)
    click(screen, cell_rect(layout, 4, 4).center)
    assert screen.wind_index == 0
    assert screen.wind_source == (4, 4)
    before = snapshot_game(game)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    labels = [control.label for control in screen._panel_controls(layout)]
    assert labels == ["Cancel"]
    screen.handle_event(keydown(pygame.K_z, pygame.KMOD_CTRL))

    assert screen.wind_index == 0
    assert screen.wind_source == (4, 4)
    assert screen.pending_action is None
    assert snapshot_game(game) == before
    assert game.can_undo is True


def test_game_screen_undo_clears_selection_drag_pressed_and_feedback():
    game = make_second_placement_game(sunstones=1)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    click_slot(screen, slot)
    click(screen, slot.center)
    assert screen.selected_index == 0
    assert screen.dragging is True
    assert screen._pressed_was_selected is True
    screen._set_feedback("stale feedback")
    assert screen._feedback_text == "stale feedback"

    screen.handle_event(keydown(pygame.K_z, pygame.KMOD_CTRL))

    assert_input_state_cleared(screen)
    assert screen._feedback_text == ""
    assert screen._feedback_time == 0.0
    assert game.can_undo is False
    assert game.board.tile_at((4, 4)) is None


def make_resign_multiplayer_game(player_count):
    names = ["Alice", "Bob", "Carol", "Dave"][:player_count]
    board = Board()
    board.seed((4, 4), Tile(Color.RED, Shape.BIRD))
    players = [
        make_player(
            names[0],
            rack=[
                Tile(Color.NAVY, Shape.BIRD),
                Tile(Color.YELLOW, Shape.BIRD),
            ],
            pool=[Tile(Color.PURPLE, Shape.BIRD)],
        )
    ] + [
        make_player(name, rack=[Tile(Color.NAVY, Shape.BIRD)])
        for name in names[1:]
    ]
    game = Game(board, players, 0)
    game.place_tile(0, (4, 5))
    return game


@pytest.mark.parametrize(
    ("player_count", "expected_text"),
    [
        (2, "Alice will lose the game."),
        (
            3,
            (
                "Alice will be out and play continues only if legal moves remain; "
                "otherwise the game ends at once."
            ),
        ),
        (
            4,
            (
                "Alice will be out and play continues only if legal moves remain; "
                "otherwise the game ends at once."
            ),
        ),
    ],
)
def test_game_screen_resign_dialog_layout_and_text(player_count, expected_text):
    game = make_panel_game(player_count)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    buttons = panel_button_rects(layout, theme)

    click_center(screen, buttons[4])

    assert screen._resign_dialog_open is True
    assert screen._resign_dialog_heading() == "Resign game?"
    assert screen._resign_dialog_text() == expected_text
    card = screen._resign_dialog_card_rect(layout)
    assert card.center == layout.content_rect.center
    assert layout.content_rect.contains(card)
    dialog_buttons = screen._resign_dialog_buttons(layout)
    assert [button.label for button in dialog_buttons] == ["Resign", "Cancel"]
    first, second = (button.rect for button in dialog_buttons)
    assert card.contains(first) and card.contains(second)
    assert first.left == card.left + 24
    assert second.right == card.right - 24
    assert first.right < second.left
    assert first.bottom == card.bottom - 24
    assert second.bottom == card.bottom - 24


@pytest.mark.parametrize("theme_cls", [Theme, AbyssalTheme])
@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_game_screen_resign_dialog_keeps_consequence_visible_for_long_name(
    theme_cls, player_count
):
    screen, theme, _assets, _switches = make_render_screen(theme_cls)
    game = make_panel_game(player_count)
    _surface, layout = enter_and_draw(screen, game)
    click_center(screen, panel_button_rects(layout, theme)[4])
    consequence = (
        "will lose the game."
        if player_count == 2
        else (
            "will be out and play continues only if legal moves remain; "
            "otherwise the game ends at once."
        )
    )

    for name in ["Alice", "W" * 40]:
        game.players[0].name = name
        drawn = []
        original_blit_text = screen._blit_text

        def spy_blit_text(
            surface,
            font,
            text,
            color,
            rect,
            drawn=drawn,
            original_blit_text=original_blit_text,
        ):
            drawn.append(screen._fit_text(font, text, rect.width - 4))
            original_blit_text(surface, font, text, color, rect)

        screen._blit_text = spy_blit_text
        try:
            surface = pygame.Surface(layout.window_size)
            screen.draw(surface, layout)
        finally:
            screen._blit_text = original_blit_text
        rendered = " ".join(part for part in drawn if part)
        assert consequence in rendered


def test_game_screen_resign_dialog_draws_scrim_and_closes_cleanly():
    game = make_panel_game(2)
    screen, theme, _assets, _switches = make_render_screen()
    baseline, layout = enter_and_draw(screen, game)
    buttons = panel_button_rects(layout, theme)

    click_center(screen, buttons[4])
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    dialog_buttons = screen._resign_dialog_buttons(layout)

    assert surface.get_at((0, 0))[:3] == dimmed_color(theme.background)
    assert pygame.image.tobytes(surface, "RGB") != pygame.image.tobytes(
        baseline, "RGB"
    )
    for button in dialog_buttons:
        assert surface.get_at(button.rect.topleft)[:3] == theme.text

    click_center(screen, dialog_buttons[1].rect)
    assert screen._resign_dialog_open is False
    closed = pygame.Surface(layout.window_size)
    screen.draw(closed, layout)
    assert pygame.image.tobytes(closed, "RGB") == pygame.image.tobytes(
        baseline, "RGB"
    )


def test_game_screen_resign_dialog_draws_in_decorated_theme(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((1, 1))
    pygame.font.init()
    theme = AbyssalTheme()
    assets = AssetLoader()
    switches = []
    screen = GameScreen(
        theme,
        assets,
        lambda screen_id, payload=None: switches.append((screen_id, payload)),
    )
    game = make_panel_game(2)
    screen.enter(game)
    layout = compute_layout((1200, 800))
    baseline = pygame.Surface(layout.window_size)
    screen.draw(baseline, layout)

    click_center(screen, panel_button_rects(layout, theme)[4])
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    assert screen._resign_dialog_open is True
    assert surface.get_at((0, 0))[:3] != baseline.get_at((0, 0))[:3]
    assert pygame.image.tobytes(surface, "RGB") != pygame.image.tobytes(
        baseline, "RGB"
    )
    assert switches == []


@pytest.mark.parametrize("cancel_method", ["button", "escape"])
def test_game_screen_resign_dialog_cancel_preserves_game_and_selection(
    cancel_method,
):
    game = make_second_placement_game(sunstones=1)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    click(screen, slot.center)
    screen._set_feedback("keep me")
    before = snapshot_game(game)
    buttons = panel_button_rects(layout, theme)

    click_center(screen, buttons[4])
    assert screen._resign_dialog_open is True
    assert screen.selected_index == 0
    assert screen.dragging is True
    assert screen._feedback_text == "keep me"
    assert snapshot_game(game) == before

    if cancel_method == "button":
        dialog_buttons = screen._resign_dialog_buttons(layout)
        assert dialog_buttons[1].label == "Cancel"
        click_center(screen, dialog_buttons[1].rect)
    else:
        screen.handle_event(keydown(pygame.K_ESCAPE))

    assert screen._resign_dialog_open is False
    assert screen.selected_index == 0
    assert screen.dragging is True
    assert screen._feedback_text == "keep me"
    assert snapshot_game(game) == before
    assert game.current_player.resigned is False


def test_game_screen_resign_dialog_blocks_board_panel_and_other_input():
    game = make_second_placement_game(sunstones=1)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    slot = rack_slots(layout, theme.gap)[0]
    click(screen, slot.center)
    before = snapshot_game(game)
    panel_buttons = panel_button_rects(layout, theme)

    click_center(screen, panel_buttons[4])
    assert screen._resign_dialog_open is True

    for button in panel_buttons:
        click_center(screen, button)
    click(screen, slot.center)
    release(screen, slot.center)
    cell = cell_rect(layout, 4, 5)
    click(screen, cell.center)
    click(screen, cell.center, button=3)
    motion(screen, cell.center)
    release(screen, cell.center)
    screen.handle_event(keydown(pygame.K_z, pygame.KMOD_CTRL))
    screen.handle_event(keydown(pygame.K_RETURN))
    screen.handle_event(keydown(pygame.K_SPACE))
    screen.handle_event(keydown(pygame.K_a))

    assert screen._resign_dialog_open is True
    assert screen.selected_index == 0
    assert screen.dragging is True
    assert screen.pending_action is None
    assert screen.exchange_mode is False
    assert screen._feedback_text == ""
    assert snapshot_game(game) == before
    assert _switches == []


def test_game_screen_resign_rejected_shows_feedback_and_keeps_dialog(monkeypatch):
    game = make_panel_game(2)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)

    def reject():
        raise ValueError("cannot resign now")

    monkeypatch.setattr(game, "resign", reject)
    click_center(screen, panel_button_rects(layout, theme)[4])
    dialog_buttons = screen._resign_dialog_buttons(layout)
    click_center(screen, dialog_buttons[0].rect)

    assert screen._resign_dialog_open is True
    assert screen._feedback_text == "cannot resign now"
    assert game.players[0].resigned is False


def test_game_screen_resign_confirmed_two_player_ends_game_and_blocks_undo():
    game = make_second_placement_game(sunstones=0)
    assert game.can_undo is True
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    buttons = panel_button_rects(layout, theme)

    click_center(screen, buttons[4])
    dialog_buttons = screen._resign_dialog_buttons(layout)
    click_center(screen, dialog_buttons[0].rect)

    assert screen._resign_dialog_open is False
    assert game.players[0].resigned is True
    assert game.outcome == Outcome(game.players[1], EndReason.RESIGN)
    assert game.can_undo is False
    assert screen._overlay_visible() is True
    assert screen._overlay_heading() == "Bob wins"
    assert screen._overlay_reason() == "Alice resigned."
    before = snapshot_game(game)
    click_center(screen, buttons[1])
    screen._undo()
    assert snapshot_game(game) == before

    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_status_text(surface, theme, layout, "Bob wins", dimmed=True)
    assert_panel_buttons_drawn(
        surface,
        theme,
        layout,
        [
            ("End Turn", False),
            ("Undo", False),
            ("Exchange", False),
            ("Buy Wind (3)", False),
            ("Resign", False),
        ],
        dimmed=True,
    )


@pytest.mark.parametrize("player_count", [3, 4])
def test_game_screen_resign_confirmed_multiplayer_eliminates_and_skips_turn(
    player_count,
):
    game = make_resign_multiplayer_game(player_count)
    placed = game.board.tile_at((4, 5))
    assert placed is not None
    screen, theme, assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    buttons = panel_button_rects(layout, theme)

    click_center(screen, buttons[4])
    dialog_buttons = screen._resign_dialog_buttons(layout)
    click_center(screen, dialog_buttons[0].rect)

    assert screen._resign_dialog_open is False
    assert game.players[0].resigned is True
    assert game.outcome is None
    assert game.current_player is game.players[1]
    assert game.board.tile_at((4, 5)) == placed
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_panel_blocks(surface, theme, assets, game, layout)

    seen = []
    names = [player.name for player in game.players]
    for _ in range(player_count - 1):
        seen.append(game.current_player.name)
        click_center(screen, panel_button_rects(layout, theme)[0])
    assert seen == names[1:]
    assert game.current_player is game.players[1]


def test_game_screen_resign_disabled_and_ignored_during_computer_turn():
    game = make_computer_game()
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    controls = screen._panel_controls(layout)
    assert controls[4].label == "Resign"
    assert controls[4].action is PanelAction.RESIGN
    assert controls[4].enabled is False
    before = snapshot_game(game)

    click_center(screen, panel_button_rects(layout, theme)[4])

    assert screen._resign_dialog_open is False
    assert snapshot_game(game) == before


@pytest.mark.parametrize("mode", ["payment", "exchange", "wind"])
def test_game_screen_resign_position_inert_in_pending_modes(mode):
    if mode == "payment":
        game = make_second_placement_game(sunstones=1)
    elif mode == "exchange":
        game = make_fresh_exchange_game()
    else:
        game = make_paid_wind_game(2, 2)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)
    buttons = panel_button_rects(layout, theme)
    if mode == "payment":
        slot = rack_slots(layout, theme.gap)[0]
        click_slot(screen, slot)
        click(screen, cell_rect(layout, 4, 5).center)
        assert screen.pending_action is not None
    elif mode == "exchange":
        click_center(screen, buttons[2])
        assert screen.exchange_mode is True
    else:
        slot = rack_slots(layout, theme.gap)[0]
        click(screen, slot.center)
        click(screen, cell_rect(layout, 4, 4).center)
        assert screen.wind_index == 0
    before = snapshot_game(game)
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)
    assert_blank_button(surface, theme, buttons[4])

    click_center(screen, buttons[4])

    assert screen._resign_dialog_open is False
    assert snapshot_game(game) == before


def test_game_screen_resign_dialog_keeps_turn_timer_running_and_timeout_closes():
    board = Board()
    board.seed((4, 4), Tile(Color.RED, Shape.BIRD))
    game, source = make_turn_timer_game(
        board=board,
        alice_rack=[Tile(Color.NAVY, Shape.BIRD)],
        alice_pool=[
            Tile(Color.RED, Shape.TURTLE),
            Tile(Color.NAVY, Shape.TURTLE),
            Tile(Color.RED, Shape.BIRD),
            Tile(Color.NAVY, Shape.BIRD),
        ],
        bob_rack=[Tile(Color.RED, Shape.TURTLE)],
    )
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)

    click_center(screen, panel_button_rects(layout, theme)[4])
    assert screen._resign_dialog_open is True
    source.advance(30)
    screen.update(0)
    assert screen._resign_dialog_open is True
    assert game.current_player is game.players[0]
    assert game.clock.remaining_seconds == 30.0

    source.advance(30)
    screen.update(0)

    assert screen._resign_dialog_open is False
    assert game.current_player is game.players[1]
    assert game.outcome is None
    assert screen._feedback_text == "Alice's turn timed out. Rack refilled."
    assert_input_state_cleared(screen)


def test_game_screen_resign_dialog_closes_on_chess_timeout():
    game, source = make_chess_game(ChessPreset.BULLET)
    screen, theme, _assets, _switches = make_render_screen()
    _surface, layout = enter_and_draw(screen, game)

    click_center(screen, panel_button_rects(layout, theme)[4])
    assert screen._resign_dialog_open is True
    source.advance(90)
    screen.update(0)

    assert screen._resign_dialog_open is False
    assert game.outcome == Outcome(game.players[1], EndReason.TIMEOUT)
    assert screen._overlay_visible() is True
    assert screen._overlay_reason() == "Alice's time ran out."
    assert_input_state_cleared(screen)


def test_game_screen_overlay_resignation_reason_lists_resigned_players():
    players = [
        make_player("Alice"),
        make_player("Bob"),
        make_player("Cara"),
    ]
    players[0].resigned = True
    game = make_finished_game(players, players[2], EndReason.RESIGN)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(game)

    assert screen._overlay_heading() == "Cara wins"
    assert screen._overlay_reason() == "Alice resigned."

    players[1].resigned = True
    assert screen._overlay_reason() == "Alice and Bob resigned."


def test_game_screen_overlay_resignation_tie_names_resignation():
    players = [
        make_player("Alice"),
        make_player("Bob", rack=[WIND_TILE]),
        make_player("Cara", rack=[WIND_TILE]),
    ]
    players[0].resigned = True
    game = make_finished_game(players, None, EndReason.RESIGN)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(game)

    assert screen._overlay_heading() == "Bob and Cara tie"
    assert screen._overlay_reason() == "Alice resigned."


def test_game_screen_series_resignation_credits_winner_and_next_game_restores_players():
    series = MatchSeries(("Alice", "Bob"), 0, MatchKind.NORMAL, seed=42)
    game = series.current_game
    config = default_config(names=("Alice", "Bob"), match=SetupMatch.NORMAL)
    snapshot = SetupSnapshot(("Alice", "Bob"), 0, config)
    screen, _theme, _assets, _switches = make_render_screen()
    screen.enter(GameStartPayload(game, lambda _config: series, snapshot, series))
    layout = compute_layout((1200, 800))
    surface = pygame.Surface(layout.window_size)
    screen.draw(surface, layout)

    click_center(screen, panel_button_rects(layout, _theme)[4])
    dialog_buttons = screen._resign_dialog_buttons(layout)
    click_center(screen, dialog_buttons[0].rect)

    assert game.outcome == Outcome(game.players[1], EndReason.RESIGN)
    assert screen._overlay_heading() == "Bob wins game 1"
    assert screen._overlay_count_lines() == [
        "Alice: 0 of 2 wins",
        "Bob: 1 of 2 wins",
    ]
    next_button = screen._overlay_buttons(layout)[0]
    assert next_button.label == "Next Game"
    click_center(screen, next_button.rect)

    assert series.wins == {"Alice": 0, "Bob": 1}
    next_game = screen.game
    assert [player.name for player in next_game.players] == ["Alice", "Bob"]
    assert all(player.resigned is False for player in next_game.players)
