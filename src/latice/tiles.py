import random
from dataclasses import dataclass
from enum import Enum, auto


class Color(Enum):
    YELLOW = auto()
    NAVY = auto()
    PURPLE = auto()
    RED = auto()
    GREEN = auto()
    TEAL = auto()


class Shape(Enum):
    FEATHER = auto()
    BIRD = auto()
    TURTLE = auto()
    FLOWER = auto()
    GECKO = auto()
    DOLPHIN = auto()


@dataclass(frozen=True)
class Tile:
    color: Color | None
    shape: Shape | None

    def __post_init__(self) -> None:
        if (self.color is None) != (self.shape is None):
            raise ValueError("color and shape must both be set or both be None")
        if self.color is not None and not isinstance(self.color, Color):
            raise TypeError("color must be a Color")
        if self.shape is not None and not isinstance(self.shape, Shape):
            raise TypeError("shape must be a Shape")

    @property
    def is_wind(self) -> bool:
        return self.color is None

    def matches(self, other: "Tile") -> bool:
        if self.is_wind or other.is_wind:
            return False
        return self.color == other.color or self.shape == other.shape


WIND_TILE = Tile(None, None)


def build_deck() -> list[Tile]:
    return [
        Tile(color, shape) for color in Color for shape in Shape for _ in range(2)
    ] + [WIND_TILE] * 12


def shuffle(tiles: list[Tile], rng: random.Random) -> None:
    rng.shuffle(tiles)
