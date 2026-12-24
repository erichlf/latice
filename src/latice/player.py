import random
from collections.abc import Sequence
from dataclasses import dataclass, field

from latice.tiles import Tile, build_deck, shuffle


@dataclass
class Player:
    name: str
    pool: list[Tile] = field(default_factory=list)
    rack: list[Tile] = field(default_factory=list)
    sunstones: int = 0
    halfstones: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.name, str):
            raise TypeError("name must be a str")
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("name must not be empty")
        if not isinstance(self.pool, list):
            raise TypeError("pool must be a list")
        if not isinstance(self.rack, list):
            raise TypeError("rack must be a list")
        for tile in self.pool:
            if not isinstance(tile, Tile):
                raise TypeError("pool must contain only Tile objects")
        for tile in self.rack:
            if not isinstance(tile, Tile):
                raise TypeError("rack must contain only Tile objects")
        if len(self.rack) > 5:
            raise ValueError("rack can hold at most five tiles")
        for stone_name in ("sunstones", "halfstones"):
            value = getattr(self, stone_name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{stone_name} must be an int")
            if value < 0:
                raise ValueError(f"{stone_name} must not be negative")
        self.pool = list(self.pool)
        self.rack = list(self.rack)

    @property
    def remaining_tiles(self) -> int:
        return len(self.pool) + len(self.rack)


def standard_setup(names: Sequence[str], rng: random.Random) -> list[Player]:
    if not isinstance(rng, random.Random):
        raise TypeError("rng must be a random.Random instance")
    if isinstance(names, (str, bytes)) or not isinstance(names, Sequence):
        raise TypeError("names must be a sequence of strings")
    player_count = len(names)
    if player_count not in (2, 3, 4):
        raise ValueError("player count must be 2, 3, or 4")
    for i in range(player_count):
        for j in range(i + 1, player_count):
            if names[i] == names[j]:
                raise ValueError("player names must be unique")
    deck = build_deck()
    shuffle(deck, rng)
    players = []
    for index, name in enumerate(names):
        dealt = deck[index::player_count]
        players.append(Player(name, dealt[5:], dealt[:5], sunstones=0, halfstones=0))
    return players
