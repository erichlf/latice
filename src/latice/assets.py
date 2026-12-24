import re
from pathlib import Path

import pygame

_SAFE_NAME = re.compile(r"[a-z0-9_]+")
_MAX_NAME_LENGTH = 32


class AssetLoader:
    """Loads and caches asset surfaces.

    Returned surfaces are shared and cached per instance: callers must
    not mutate them, as later callers receive the same object.
    """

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
        surface = pygame.image.load(str(path))
        if pygame.display.get_init() and pygame.display.get_surface() is not None:
            surface = surface.convert_alpha()
        self._cache[filename] = surface
        return surface

    def tile(self, tile: object) -> pygame.Surface:
        for attr in ("is_wind", "color", "shape"):
            if not hasattr(tile, attr):
                raise TypeError(f"tile must provide {attr}")
        if not isinstance(tile.is_wind, bool):
            raise TypeError("tile is_wind must be a bool")
        if (tile.color is None) != (tile.shape is None):
            raise ValueError("tile color and shape must both be set or both be None")
        if tile.is_wind != (tile.color is None):
            raise ValueError("tile is_wind must match color and shape being unset")
        if tile.is_wind:
            return self._load("wind.png")
        names = []
        for attr in ("color", "shape"):
            name = getattr(getattr(tile, attr), "name", None)
            if not isinstance(name, str) or not name:
                raise TypeError(f"tile {attr} must have a valid name")
            lowered = name.lower()
            if (
                len(lowered) > _MAX_NAME_LENGTH
                or _SAFE_NAME.fullmatch(lowered) is None
            ):
                raise ValueError(f"tile {attr} name is invalid")
            names.append(lowered)
        filename = f"tile_{names[0]}_{names[1]}.png"
        try:
            return self._load(filename)
        except FileNotFoundError as error:
            raise ValueError("unknown tile color/shape") from error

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
