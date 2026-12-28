from pathlib import Path
from typing import ClassVar

import pygame

from latice.ui.layout import GAP, MARGIN, TITLE_HEIGHT
from latice.ui.ocean import abyss_background


class Theme:
    background = (241, 227, 195)
    text = (29, 53, 87)
    accent = (239, 160, 11)
    disabled = (128, 128, 128)
    margin = MARGIN
    gap = GAP
    title_height = TITLE_HEIGHT
    decorated = False

    def __init__(self) -> None:
        self._font_cache: dict[int, pygame.font.Font] = {}

    def get_font(self, size: int) -> pygame.font.Font:
        if size not in self._font_cache:
            self._font_cache[size] = pygame.font.Font(None, size)
        return self._font_cache[size]

    def paint_background(
        self, surface: pygame.Surface, size: tuple[int, int]
    ) -> None:
        surface.fill(self.background)


class AbyssalTheme(Theme):
    """Bioluminescent deep-sea theme."""

    background = (2, 11, 21)
    text = (233, 252, 255)
    accent = (71, 240, 211)
    disabled = (101, 136, 147)
    muted = (136, 183, 197)
    error = (255, 143, 130)
    accent_text = (3, 33, 41)
    decorated = True

    panel_fill = (5, 29, 44, 214)
    panel_border = (88, 224, 220, 64)
    panel_accent = (54, 232, 212, 230)
    card_fill = (8, 39, 56, 160)
    card_border = (120, 218, 225, 38)
    active_fill = (13, 55, 68, 195)
    active_border = (63, 230, 203, 205)
    card_radius = 14
    panel_radius = 22
    pill_fill = (5, 31, 46, 220)
    pill_border = (101, 228, 224, 68)
    logo_fill = (8, 42, 59, 235)
    logo_border = (60, 160, 162, 115)
    board_fill = (5, 34, 51, 238)
    board_border = (88, 224, 220, 70)
    board_radius = 22
    cell_fill = (7, 43, 64)
    cell_alt = (8, 47, 70)
    cell_legal = (12, 61, 78)
    grid_line = (18, 58, 78)
    sun_color = (255, 209, 102)
    moon_color = (143, 204, 255)
    rack_fill = (5, 31, 46, 190)
    rack_border = (88, 224, 220, 55)
    rack_radius = 16
    slot_fill = (9, 48, 67, 150)
    slot_border = (120, 216, 225, 40)
    slot_selected_fill = (13, 63, 75, 200)
    soft_fill = (137, 224, 231, 22)
    soft_border = (137, 224, 231, 45)
    status_fill = (8, 40, 57, 165)
    status_border = (88, 224, 220, 42)
    option_fill = (8, 37, 54, 140)
    option_border = (131, 222, 227, 36)
    option_text = (185, 217, 225)
    option_selected_fill = (15, 58, 68, 185)
    input_fill = (4, 26, 40, 170)
    input_border = (120, 218, 225, 50)
    hint_fill = (69, 243, 208, 16)
    hint_border = (69, 243, 208, 42)
    segment_fill = (8, 37, 54, 150)
    segment_border = (131, 222, 227, 36)
    footer_line = (125, 215, 222, 36)
    button_radius = 11

    _FONT_WEIGHTS: ClassVar[dict[str, tuple[str, ...]]] = {
        "regular": ("Lato-Regular.ttf", "Lato-Medium.ttf"),
        "bold": ("Lato-Bold.ttf", "Lato-Semibold.ttf"),
        "black": ("Lato-Black.ttf", "Lato-Heavy.ttf", "Lato-Bold.ttf"),
    }

    def __init__(self) -> None:
        super().__init__()
        self._font_dirs = self._find_font_dirs()
        self._weighted_font_cache: dict[
            tuple[int, str], pygame.font.Font
        ] = {}

    def _weighted_font(self, size: int, weight: str) -> pygame.font.Font:
        key = (size, weight)
        cached = self._weighted_font_cache.get(key)
        if cached is not None:
            return cached
        path = self._font_path_for(weight)
        font = (
            pygame.font.Font(None, size)
            if path is None
            else pygame.font.Font(path, size)
        )
        self._weighted_font_cache[key] = font
        return font

    def bold_font(self, size: int) -> pygame.font.Font:
        return self._weighted_font(size, "bold")

    def black_font(self, size: int) -> pygame.font.Font:
        return self._weighted_font(size, "black")

    @staticmethod
    def _find_font_dirs() -> tuple[Path, ...]:
        directories: list[Path] = []
        matched = pygame.font.match_font("lato") if pygame.font.get_init() else None
        if matched:
            directories.append(Path(matched).parent)
        directories.append(Path("/usr/share/fonts/truetype/lato"))
        local = Path.home() / ".local/share/fonts"
        if local.is_dir():
            directories.extend(local.glob("**/Lato-Regular.ttf"))
        unique: list[Path] = []
        for directory in directories:
            directory = directory if directory.is_dir() else directory.parent
            if directory not in unique:
                unique.append(directory)
        return tuple(unique)

    def _font_path_for(self, weight: str) -> str | None:
        for name in self._FONT_WEIGHTS[weight]:
            for directory in self._font_dirs:
                candidate = directory / name
                if candidate.is_file():
                    return str(candidate)
        return None

    def _font_path(self, size: int) -> str | None:
        if size >= 30:
            weight = "black"
        elif size >= 16:
            weight = "bold"
        else:
            weight = "regular"
        return self._font_path_for(weight)

    def get_font(self, size: int) -> pygame.font.Font:
        if size not in self._font_cache:
            path = self._font_path(size)
            if path is None:
                font = pygame.font.Font(None, size)
            else:
                font = pygame.font.Font(path, size)
            self._font_cache[size] = font
        return self._font_cache[size]

    def paint_background(
        self, surface: pygame.Surface, size: tuple[int, int]
    ) -> None:
        surface.blit(abyss_background(size), (0, 0))
