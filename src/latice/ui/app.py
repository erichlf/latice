import os

import pygame

from latice.assets import AssetLoader
from latice.ui.layout import compute_layout
from latice.ui.manager import ScreenId, ScreenManager
from latice.ui.screens import (
    GameScreen,
    ResultScreen,
    SetupConfig,
    SetupMatch,
    SetupScreen,
    Starter,
)
from latice.ui.theme import AbyssalTheme

WINDOW_SIZE = (1200, 800)
MIN_WINDOW_SIZE = (800, 600)


def default_starter(config: SetupConfig) -> object:
    from latice.ai import Difficulty, PlayerKind
    from latice.clock import TimedMode
    from latice.game_factory import SetupKind, create_game
    from latice.match import MatchKind, MatchSeries

    setup = SetupKind[config.board.name]
    timed = TimedMode[config.timed.name]
    kinds = tuple(PlayerKind[kind.name] for kind in (config.kinds or ()))
    if not kinds:
        kinds = None
    difficulty = Difficulty[config.difficulty.name]
    if config.match is SetupMatch.SINGLE:
        return create_game(
            config.names,
            config.starting_player_index,
            seed=config.seed,
            setup=setup,
            timed=timed,
            kinds=kinds,
            difficulty=difficulty,
        )
    kind = {
        SetupMatch.NORMAL: MatchKind.NORMAL,
        SetupMatch.CHAMPIONSHIP: MatchKind.CHAMPIONSHIP,
    }[config.match]
    return MatchSeries(
        config.names,
        config.starting_player_index,
        kind,
        seed=config.seed,
        setup=setup,
        timed=timed,
        kinds=kinds,
        difficulty=difficulty,
    )


class App:
    def __init__(
        self,
        starter: Starter | None = None,
        seed: int | None = None,
    ) -> None:
        pygame.init()
        pygame.font.init()
        pygame.display.set_mode(WINDOW_SIZE, pygame.RESIZABLE)
        pygame.display.set_caption("Latice")

        self.assets = AssetLoader()
        pygame.display.set_icon(self.assets.app_icon())

        self.theme = AbyssalTheme()
        self.layout = compute_layout(WINDOW_SIZE)
        self.manager = ScreenManager()
        self.running = True

        screens = {
            ScreenId.SETUP: SetupScreen(
                self.theme,
                self.assets,
                self.manager.switch_to,
                starter=default_starter if starter is None else starter,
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
    starter: Starter | None = None, seed: int | None = None
) -> None:
    app = App(starter=starter, seed=seed)
    if os.environ.get("SDL_VIDEODRIVER") == "dummy":
        return
    app.run()
