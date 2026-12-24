from collections.abc import Callable

import pygame

from latice.assets import AssetLoader
from latice.ui.layout import Layout
from latice.ui.manager import ScreenId
from latice.ui.theme import Theme


class Screen:
    def __init__(
        self,
        theme: Theme,
        assets: AssetLoader,
        switch_to: Callable[[ScreenId], None],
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

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
            self.switch_to(ScreenId.GAME)

    def draw(self, surface: pygame.Surface, layout: Layout) -> None:
        surface.fill(self.theme.background)
        text = self.theme.get_font(48).render(self._title, True, self.theme.text)
        surface.blit(text, text.get_rect(center=layout.title_rect.center))


class GameScreen(Screen):
    _title = "Game"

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
