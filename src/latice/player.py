import random
from collections.abc import Sequence
from dataclasses import dataclass, field

from latice.ai import PlayerKind
from latice.tiles import Tile, build_deck, shuffle


@dataclass
class Player:
    name: str
    pool: list[Tile] = field(default_factory=list)
    rack: list[Tile] = field(default_factory=list)
    sunstones: int = 0
    halfstones: int = 0
    kind: PlayerKind = PlayerKind.HUMAN
    resigned: bool = False

    def __setattr__(self, attr: str, value: object) -> None:
        if attr == "kind":
            if not isinstance(value, PlayerKind):
                raise TypeError("kind must be a PlayerKind")
            object.__setattr__(self, attr, value)
            return
        if attr == "resigned":
            if not isinstance(value, bool):
                raise TypeError("resigned must be a bool")
            object.__setattr__(self, attr, value)
            return
        if attr == "name":
            if not isinstance(value, str):
                raise TypeError("name must be a str")
            stripped = value.strip()
            if not stripped:
                raise ValueError("name must not be empty")
            object.__setattr__(self, attr, stripped)
            return
        if attr in ("pool", "rack"):
            if not isinstance(value, list):
                raise TypeError(f"{attr} must be a list")
            snapshot = list(value)
            for tile in snapshot:
                if not isinstance(tile, Tile):
                    raise TypeError(f"{attr} must contain only Tile objects")
            if attr == "rack" and len(snapshot) > 5:
                raise ValueError("rack can hold at most five tiles")
            object.__setattr__(self, attr, snapshot)
            return
        if attr in ("sunstones", "halfstones"):
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{attr} must be an int")
            if value < 0:
                raise ValueError(f"{attr} must not be negative")
            object.__setattr__(self, attr, value)
            return
        object.__setattr__(self, attr, value)

    @property
    def remaining_tiles(self) -> int:
        return len(self.pool) + len(self.rack)


def _validate_setup(names: Sequence[str], rng: random.Random) -> list[str]:
    if not isinstance(rng, random.Random):
        raise TypeError("rng must be a random.Random instance")
    if isinstance(names, (str, bytes)) or not isinstance(names, Sequence):
        raise TypeError("names must be a sequence of strings")
    snapshot = tuple(names)
    player_count = len(snapshot)
    if player_count not in (2, 3, 4):
        raise ValueError("player count must be 2, 3, or 4")
    if not all(isinstance(name, str) for name in snapshot):
        raise TypeError("names must contain only strings")
    stripped_names: list[str] = []
    for name in snapshot:
        stripped = name.strip()
        if not stripped:
            raise ValueError("name must not be empty")
        stripped_names.append(stripped)
    if len(set(stripped_names)) != len(stripped_names):
        raise ValueError("player names must be unique")
    return stripped_names


def standard_setup(names: Sequence[str], rng: random.Random) -> list[Player]:
    stripped_names = _validate_setup(names, rng)
    player_count = len(stripped_names)
    deck = build_deck()
    shuffle(deck, rng)
    players = []
    for index, name in enumerate(stripped_names):
        dealt = deck[index::player_count]
        players.append(Player(name, dealt[5:], dealt[:5], sunstones=0, halfstones=0))
    return players


def kiddie_setup(names: Sequence[str], rng: random.Random) -> list[Player]:
    stripped_names = _validate_setup(names, rng)
    player_count = len(stripped_names)
    tiles = [tile for tile in build_deck() if not tile.is_wind]
    shuffle(tiles, rng)
    players = []
    for index, name in enumerate(stripped_names):
        dealt = tiles[index::player_count]
        players.append(Player(name, dealt[5:], dealt[:5], sunstones=0, halfstones=0))
    return players


def tournament_setup(names: Sequence[str], rng: random.Random) -> list[Player]:
    stripped_names = _validate_setup(names, rng)
    player_count = len(stripped_names)
    deck = build_deck()
    color_tiles = [tile for tile in deck if not tile.is_wind]
    wind_tiles = [tile for tile in deck if tile.is_wind]
    shuffle(color_tiles, rng)
    shuffle(wind_tiles, rng)
    players = []
    for index, name in enumerate(stripped_names):
        combined = color_tiles[index::player_count] + wind_tiles[index::player_count]
        shuffle(combined, rng)
        players.append(
            Player(name, combined[5:], combined[:5], sunstones=0, halfstones=0)
        )
    return players
