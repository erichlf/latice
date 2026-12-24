import os

import pygame

from latice.assets import AssetLoader
from latice.game_factory import create_game
from latice.ui.layout import compute_layout
from latice.ui.manager import ScreenId, ScreenManager
from latice.ui.screens import GameFactory, GameScreen, ResultScreen, SetupScreen
from latice.ui.theme import Theme

WINDOW_SIZE = (1200, 800)
MIN_WINDOW_SIZE = (800, 600)


class App:
    def __init__(
        self,
        game_factory: GameFactory | None = None,
        seed: int | None = None,
    ) -> None:
        pygame.init()
        pygame.font.init()
        pygame.display.set_mode(WINDOW_SIZE, pygame.RESIZABLE)
        pygame.display.set_caption("Latice")

        self.assets = AssetLoader()
        pygame.display.set_icon(self.assets.app_icon())

        self.theme = Theme()
        self.layout = compute_layout(WINDOW_SIZE)
        self.manager = ScreenManager()
        self.running = True

        screens = {
            ScreenId.SETUP: SetupScreen(
                self.theme,
                self.assets,
                self.manager.switch_to,
                game_factory=create_game if game_factory is None else game_factory,
                seed=seed,
            ),
            ScreenId.GAME: GameScreen(
                self.theme, self.assets, self.manager.switch_to
            ),
            ScreenId.RESULT: ResultScreen(
                self.theme, self.assets, self.manager.switch_to
            ),
        }
        for screen_id, screen in screens.items():
            self.manager.register(screen_id, screen)

        self.manager.switch_to(ScreenId.SETUP)

    def step(
        self, dt: float = 0.0, events: list[pygame.event.Event] | None = None
    ) -> bool:
        if not self.running:
            return False
        if events is None:
            events = pygame.event.get()

        captured_screen = self.manager.current_screen
        for event in events:
            if event.type == pygame.QUIT:
                self.running = False
                return False
            if event.type == pygame.VIDEORESIZE:
                width = max(event.size[0], MIN_WINDOW_SIZE[0])
                height = max(event.size[1], MIN_WINDOW_SIZE[1])
                enforced = (width, height)
                pygame.display.set_mode(enforced, pygame.RESIZABLE)
                self.layout = compute_layout(enforced)
                # Later events in this batch still target the captured screen,
                # so it must hit-test against the new layout (spec §4).
                captured_screen.layout_changed(self.layout)
                continue
            captured_screen.handle_event(event)

        screen = self.manager.current_screen
        screen.update(dt)
        screen.draw(pygame.display.get_surface(), self.layout)
        pygame.display.flip()
        return True

    def run(self) -> None:
        clock = pygame.time.Clock()
        try:
            while self.running:
                dt = clock.tick(60) / 1000.0
                if not self.step(dt):
                    break
        finally:
            pygame.quit()


def main(
    game_factory: GameFactory | None = None, seed: int | None = None
) -> None:
    app = App(game_factory=game_factory, seed=seed)
    if os.environ.get("SDL_VIDEODRIVER") == "dummy":
        return
    app.run()
