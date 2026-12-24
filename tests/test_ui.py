import ast
from dataclasses import FrozenInstanceError
from pathlib import Path

import pygame
import pytest

from latice.assets import AssetLoader
from latice.ui import app as app_module
from latice.ui.app import App, main
from latice.ui.layout import Layout, compute_layout
from latice.ui.manager import ScreenId, ScreenManager
from latice.ui.screens import GameScreen, ResultScreen, Screen, SetupScreen
from latice.ui.theme import Theme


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


def test_layout_at_1200_by_800():
    layout = compute_layout((1200, 800))

    assert isinstance(layout, Layout)
    assert layout.window_size == (1200, 800)
    assert layout.content_rect == (24, 24, 1152, 752)
    assert layout.title_rect == (24, 24, 1152, 64)
    assert layout.panel_rect == (888, 104, 288, 672)
    assert layout.board_rect == (112, 104, 672, 672)


def test_layout_at_800_by_600():
    layout = compute_layout((800, 600))

    assert layout.window_size == (800, 600)
    assert layout.content_rect == (24, 24, 752, 552)
    assert layout.title_rect == (24, 24, 752, 64)
    assert layout.panel_rect == (588, 104, 188, 472)
    assert layout.board_rect == (62, 104, 472, 472)


def test_layout_is_frozen():
    layout = compute_layout((1200, 800))

    with pytest.raises(FrozenInstanceError):
        layout.window_size = (800, 600)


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


def test_theme_values():
    theme = Theme()

    assert theme.background == (241, 227, 195)
    assert theme.text == (29, 53, 87)
    assert theme.accent == (239, 160, 11)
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
    surface = pygame.Surface((1200, 800))
    surface.fill((1, 2, 3))
    assert screen.draw(surface, compute_layout((1200, 800))) is None
    assert surface.get_at((0, 0))[:3] == (1, 2, 3)
    assert calls == []


@pytest.mark.parametrize(
    ("screen_cls", "next_id"),
    [
        (GameScreen, ScreenId.RESULT),
        (ResultScreen, ScreenId.SETUP),
    ],
)
def test_placeholder_enter_cycles_on_return_only(screen_cls, next_id):
    switches = []
    assets = object()
    screen = screen_cls(Theme(), assets, switches.append)

    assert screen.assets is assets
    screen.enter({"ignored": True})
    assert screen.update(0.25) is None
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    screen.handle_event(pygame.event.Event(pygame.KEYUP, key=pygame.K_RETURN))
    assert switches == []

    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert switches == [next_id]


@pytest.mark.parametrize(
    ("screen_cls", "title"),
    [
        (SetupScreen, "Setup"),
        (GameScreen, "Game"),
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


def test_app_step_cycles_screens_on_return_events():
    app = App(game_factory=lambda _names, _index, _seed: object())

    assert app.step(events=start_setup_events())
    assert app.manager.current_screen_id is ScreenId.GAME
    assert app.step(events=[pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)])
    assert app.manager.current_screen_id is ScreenId.RESULT
    assert app.step(events=[pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)])
    assert app.manager.current_screen_id is ScreenId.SETUP


def test_app_step_posts_events_to_current_screen():
    app = App(game_factory=lambda _names, _index, _seed: object())
    pygame.event.clear()
    app.step(events=[])
    for event in start_setup_events():
        pygame.event.post(event)

    assert app.step() is True

    assert app.manager.current_screen_id is ScreenId.GAME


def test_app_step_two_returns_end_on_result_and_draw_and_update_result(monkeypatch):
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

    app = App(game_factory=lambda _names, _index, _seed: object())
    events = [*start_setup_events(), keydown(pygame.K_RETURN)]

    assert app.step(dt=0.25, events=events) is True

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


def test_app_rejected_resize_leaves_display_and_layout_unchanged():
    app = App()
    layout = app.layout
    surface = pygame.display.get_surface()
    event = pygame.event.Event(
        pygame.VIDEORESIZE, {"size": (700, 500), "w": 700, "h": 500}
    )

    assert app.step(events=[event]) is True

    assert pygame.display.get_surface() is surface
    assert pygame.display.get_surface().get_size() == (1200, 800)
    assert app.layout is layout


def test_main_returns_without_running_under_dummy_driver(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    calls = []

    class FakeApp:
        def __init__(self, game_factory=None, seed=None):
            calls.append(("init", game_factory, seed))

        def run(self):
            calls.append("run")

    monkeypatch.setattr(app_module, "App", FakeApp)

    assert main() is None
    assert calls == [("init", None, None)]


def test_main_runs_app_without_dummy_driver(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "x11")
    calls = []

    class FakeApp:
        def __init__(self, game_factory=None, seed=None):
            calls.append(("init", game_factory, seed))

        def run(self):
            calls.append("run")

    monkeypatch.setattr(app_module, "App", FakeApp)

    assert main() is None
    assert calls == [("init", None, None), "run"]


def make_setup_screen(game_factory=None, seed=None):
    switches = []
    screen = SetupScreen(
        Theme(),
        object(),
        lambda screen_id, payload=None: switches.append((screen_id, payload)),
        game_factory=game_factory,
        seed=seed,
    )
    return screen, switches


def press(screen, key, unicode=None, mod=0):
    attrs = {"key": key, "mod": mod}
    if unicode is not None:
        attrs["unicode"] = unicode
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, attrs))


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
    assert screen.error_message is None
    assert screen.focused_control == "name_1"

    screen.player_count = 4
    screen.name_1 = "Alice"
    screen.name_4 = ""
    screen.starting_player_index = 3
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
    assert screen.error_message is None
    assert screen.focused_control == "name_1"


def test_setup_enter_preserves_last_drawn_rects():
    screen, _ = make_setup_screen()
    draw_screen(screen, (800, 600))
    start_rect = screen._start_rect.copy()
    radio_rects = [rect.copy() for rect in screen._radio_rects]

    screen.enter()

    assert start_rect == pygame.Rect(24, 532, 160, 44)
    assert screen._start_rect == start_rect
    assert screen._radio_rects == radio_rects


def test_game_screen_stores_payload_and_defaults_to_none():
    screen = GameScreen(Theme(), object(), lambda _id: None)

    assert screen.game is None

    payload = object()
    screen.enter(payload)
    assert screen.game is payload

    screen.enter()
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
    press(screen, pygame.K_2)
    press(screen, pygame.K_3, unicode="3")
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
    press(screen, pygame.K_a, unicode="A")
    assert screen.name_2 == "Player A"
    press(screen, pygame.K_SPACE)
    assert screen.name_2 == "Player A "
    press(screen, pygame.K_b)
    assert screen.name_2 == "Player A b"
    press(screen, pygame.K_BACKSPACE)
    assert screen.name_2 == "Player A "

    screen.focused_control = "name_1"
    long_name = "X" * 120
    for char in long_name:
        press(screen, ord(char), unicode=char)
    assert screen.name_1 == "Player 1" + long_name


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

    expected, _ = make_setup_screen()
    expected.player_count = 4
    expected.name_1 = "Alice"
    expected.name_2 = "Player 2"
    expected.name_3 = "Bob"
    expected.name_4 = "Player 4"

    actual_surface, _ = draw_screen(screen)
    expected_surface, _ = draw_screen(expected)

    for actual_rect, expected_rect in zip(
        screen._radio_rects, expected._radio_rects
    ):
        actual_row = pygame.image.tobytes(
            actual_surface.subsurface(actual_rect), "RGB"
        )
        expected_row = pygame.image.tobytes(
            expected_surface.subsurface(expected_rect), "RGB"
        )
        assert actual_row == expected_row


def test_setup_mouse_hit_testing_follows_last_drawn_layout():
    game = object()
    calls = []

    def factory(names, first_player_index, seed):
        calls.append((names, first_player_index, seed))
        return game

    screen, switches = make_setup_screen(game_factory=factory)
    draw_screen(screen, (800, 600))

    assert screen._start_rect == pygame.Rect(24, 532, 160, 44)
    click_center(screen, screen._start_rect)

    assert calls == [(["Player 1", "Player 2"], 0, None)]
    assert switches == [(ScreenId.GAME, game)]


def test_setup_draws_four_players_at_800_by_600():
    screen, _ = make_setup_screen()
    screen.player_count = 4

    surface, layout = draw_screen(screen, (800, 600))

    assert surface.get_size() == (800, 600)
    assert len(screen._name_rects) == 4
    assert screen._name_rects[-1].bottom == 344
    assert screen._radio_rects[-1].bottom == 484
    assert screen._error_rect.top == 500
    assert screen._error_rect.bottom == 524
    assert screen._start_rect == pygame.Rect(24, 532, 160, 44)
    assert screen._start_rect.bottom <= layout.content_rect.bottom


def test_setup_focus_navigation_and_advancement():
    screen, _ = make_setup_screen()
    assert screen.focused_control == "name_1"

    press(screen, pygame.K_TAB)
    assert screen.focused_control == "name_2"
    press(screen, pygame.K_TAB)
    assert screen.focused_control == "starting"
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
    assert screen.focused_control == "starting"
    press(screen, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    assert screen.focused_control == "name_2"
    press(screen, pygame.K_TAB, mod=pygame.KMOD_SHIFT)
    assert screen.focused_control == "name_1"

    press(screen, pygame.K_LEFT)
    assert screen.focused_control == "count"
    screen.focused_control = "name_1"
    press(screen, pygame.K_RIGHT)
    assert screen.focused_control == "name_2"
    press(screen, pygame.K_RIGHT)
    assert screen.focused_control == "starting"
    screen.focused_control = "name_2"
    press(screen, pygame.K_LEFT)
    assert screen.focused_control == "name_1"
    press(screen, pygame.K_LEFT)
    assert screen.focused_control == "count"

    screen.focused_control = "count"
    press(screen, pygame.K_RETURN)
    assert screen.focused_control == "name_1"
    screen.focused_control = "count"
    press(screen, pygame.K_SPACE)
    assert screen.focused_control == "name_1"
    press(screen, pygame.K_RETURN)
    assert screen.focused_control == "name_2"
    press(screen, pygame.K_RETURN)
    assert screen.focused_control == "starting"
    press(screen, pygame.K_SPACE)
    assert screen.focused_control == "start"
    screen.focused_control = "starting"
    press(screen, pygame.K_RETURN)
    assert screen.focused_control == "start"


def test_setup_validation_reports_first_error_in_order():
    calls = []

    def factory(names, first_player_index, seed):
        calls.append((names, first_player_index, seed))
        return object()

    screen, switches = make_setup_screen(game_factory=factory, seed=7)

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
    screen, _ = make_setup_screen(game_factory=lambda _names, _index, _seed: object())
    screen.name_1 = ""
    assert screen.error_message is None

    screen.focused_control = "start"
    press(screen, pygame.K_RETURN)
    assert screen.error_message == "Player 1 name must not be empty."

    screen.focused_control = "name_1"
    press(screen, pygame.K_a)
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


def test_setup_missing_factory_raises_only_on_valid_start():
    screen, _ = make_setup_screen()
    screen.name_1 = ""
    screen.focused_control = "start"
    press(screen, pygame.K_RETURN)
    assert screen.error_message == "Player 1 name must not be empty."

    screen.name_1 = " Alice "
    screen.name_2 = " Bob "
    screen.focused_control = "start"
    with pytest.raises(RuntimeError, match="no game factory is configured"):
        press(screen, pygame.K_RETURN)
    assert screen.error_message is None


def test_setup_valid_start_calls_factory_and_switches_with_payload():
    game = object()
    calls = []

    def factory(names, first_player_index, seed):
        calls.append((names, first_player_index, seed))
        return game

    screen, switches = make_setup_screen(game_factory=factory, seed=42)
    screen.name_1 = " Alice "
    screen.name_2 = " Bob "
    screen.starting_player_index = 1
    screen.focused_control = "start"

    press(screen, pygame.K_RETURN)

    assert calls == [(["Alice", "Bob"], 1, 42)]
    assert switches == [(ScreenId.GAME, game)]
    assert switches[0][1] is game
    assert screen.error_message is None


def test_setup_start_button_click_and_space_attempt_to_start():
    calls = []

    def factory(names, first_player_index, seed):
        calls.append((names, first_player_index, seed))
        return object()

    screen, switches = make_setup_screen(game_factory=factory, seed=3)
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


def test_app_start_flow_passes_factory_seed_and_sets_game_screen():
    game = object()
    calls = []

    def factory(names, first_player_index, seed):
        calls.append((names, first_player_index, seed))
        return game

    app = App(game_factory=factory, seed=42)

    assert app.step(events=start_setup_events()) is True

    assert calls == [(["Player 1", "Player 2"], 0, 42)]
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


def test_main_passes_factory_and_seed_to_app(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    seen = []

    class FakeApp:
        def __init__(self, game_factory=None, seed=None):
            seen.append((game_factory, seed))

        def run(self):
            pass

    monkeypatch.setattr(app_module, "App", FakeApp)
    factory = object()

    assert main(game_factory=factory, seed=42) is None
    assert seen == [(factory, 42)]


def test_create_game_with_seed_42_deals_identical_games():
    from latice import __main__ as main_module
    from latice.board import BOARD_SIZE

    names = ["Alice", "Bob", "Cara"]
    first = main_module.create_game(names, 1, seed=42)
    second = main_module.create_game(names, 1, seed=42)

    assert [player.name for player in first.players] == names
    assert first.current_player_index == 1
    assert first.current_player.name == "Bob"
    assert len(first.board.empty_squares()) == BOARD_SIZE * BOARD_SIZE
    for left, right in zip(first.players, second.players):
        assert left.name == right.name
        assert left.rack == right.rack
        assert left.pool == right.pool


def test_module_main_forwards_factory_and_seed_to_ui_main(monkeypatch):
    from latice import __main__ as main_module

    calls = []

    def fake_main(game_factory=None, seed=None):
        calls.append((game_factory, seed))

    monkeypatch.setattr(app_module, "main", fake_main)
    factory = object()

    assert main_module.main(game_factory=factory, seed=42) is None
    assert calls == [(factory, 42)]

    assert main_module.main() is None
    assert calls[-1] == (main_module.create_game, None)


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
    assert len(files) == 6
    for path in files:
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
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
