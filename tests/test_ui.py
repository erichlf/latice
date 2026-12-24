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
        (SetupScreen, ScreenId.GAME),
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
    app = App()

    assert app.step(events=[pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)])
    assert app.manager.current_screen_id is ScreenId.GAME
    assert app.step(events=[pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)])
    assert app.manager.current_screen_id is ScreenId.RESULT
    assert app.step(events=[pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN)])
    assert app.manager.current_screen_id is ScreenId.SETUP


def test_app_step_posts_events_to_current_screen():
    app = App()
    pygame.event.clear()
    app.step(events=[])
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))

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

    app = App()
    events = [
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN),
        pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN),
    ]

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
        def __init__(self):
            calls.append("init")

        def run(self):
            calls.append("run")

    monkeypatch.setattr(app_module, "App", FakeApp)

    assert main() is None
    assert calls == ["init"]


def test_main_runs_app_without_dummy_driver(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "x11")
    calls = []

    class FakeApp:
        def __init__(self):
            calls.append("init")

        def run(self):
            calls.append("run")

    monkeypatch.setattr(app_module, "App", FakeApp)

    assert main() is None
    assert calls == ["init", "run"]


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
