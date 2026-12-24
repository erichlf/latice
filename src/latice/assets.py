from pathlib import Path

import pygame

from latice.tiles import Tile


class AssetLoader:
    def __init__(self, base_dir: str | Path | None = None) -> None:
        if base_dir is None:
            base_dir = Path(__file__).resolve().parent / "assets" / "images"
        self._base_dir = Path(base_dir)
        self._cache: dict[str, pygame.Surface] = {}

    def _load(self, filename: str) -> pygame.Surface:
        if filename in self._cache:
            return self._cache[filename]
        path = self._base_dir / filename
        if not path.is_file():
            raise FileNotFoundError(f"asset not found: {path}")
        surface = pygame.image.load(str(path)).convert_alpha()
        self._cache[filename] = surface
        return surface

    def tile(self, tile: Tile) -> pygame.Surface:
        if not isinstance(tile, Tile):
            raise TypeError("tile must be a Tile")
        if tile.is_wind:
            return self._load("wind.png")
        return self._load(
            f"tile_{tile.color.name.lower()}_{tile.shape.name.lower()}.png"
        )

    def sun_square(self) -> pygame.Surface:
        return self._load("sun_square.png")

    def moon_square(self) -> pygame.Surface:
        return self._load("moon_square.png")

    def sunstone(self) -> pygame.Surface:
        return self._load("sunstone.png")

    def halfstone(self) -> pygame.Surface:
        return self._load("halfstone.png")

    def app_icon(self) -> pygame.Surface:
        return self._load("icon.png")
