import pygame

from latice.ui.layout import GAP, MARGIN, TITLE_HEIGHT


class Theme:
    background = (241, 227, 195)
    text = (29, 53, 87)
    accent = (239, 160, 11)
    disabled = (128, 128, 128)
    margin = MARGIN
    gap = GAP
    title_height = TITLE_HEIGHT

    def __init__(self) -> None:
        self._font_cache: dict[int, pygame.font.Font] = {}

    def get_font(self, size: int) -> pygame.font.Font:
        if size not in self._font_cache:
            self._font_cache[size] = pygame.font.Font(None, size)
        return self._font_cache[size]
