import pygame

from latice.ui.manager import ScreenId


class Screen:
    def __init__(self, theme, assets, switch_to):
        self.theme = theme
        self.assets = assets
        self.switch_to = switch_to

    def handle_event(self, event):
        return None

    def update(self, dt):
        return None

    def enter(self, payload=None):
        return None

    def draw(self, surface, layout):
        return None


class SetupScreen(Screen):
    _title = "Setup"

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
            self.switch_to(ScreenId.GAME)

    def draw(self, surface, layout):
        surface.fill(self.theme.background)
        text = self.theme.get_font(48).render(self._title, True, self.theme.text)
        surface.blit(text, text.get_rect(center=layout.title_rect.center))


class GameScreen(Screen):
    _title = "Game"

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
            self.switch_to(ScreenId.RESULT)

    def draw(self, surface, layout):
        surface.fill(self.theme.background)
        text = self.theme.get_font(48).render(self._title, True, self.theme.text)
        surface.blit(text, text.get_rect(center=layout.title_rect.center))


class ResultScreen(Screen):
    _title = "Result"

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
            self.switch_to(ScreenId.SETUP)

    def draw(self, surface, layout):
        surface.fill(self.theme.background)
        text = self.theme.get_font(48).render(self._title, True, self.theme.text)
        surface.blit(text, text.get_rect(center=layout.title_rect.center))
