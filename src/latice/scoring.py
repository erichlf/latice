from dataclasses import dataclass
from enum import Enum, auto

from latice.board import Board

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))
_BASE_AWARDS = {
    0: (0, 0),
    1: (0, 0),
    2: (0, 1),
    3: (1, 0),
    4: (2, 0),
}
_KIDDIE_BASE_AWARDS = {
    0: (0, 0),
    1: (0, 1),
    2: (1, 0),
    3: (1, 0),
    4: (1, 0),
}


class ScoringMode(Enum):
    STANDARD = auto()
    KIDDIE = auto()


@dataclass(frozen=True)
class Award:
    sunstones: int
    halfstones: int

    def __post_init__(self) -> None:
        for value in (self.sunstones, self.halfstones):
            if not isinstance(value, int) or isinstance(value, bool):
                raise TypeError("award fields must be ints")
            if value < 0:
                raise ValueError("award fields must be non-negative")


def score_placement(
    board: Board, pos: tuple[int, int], mode: ScoringMode = ScoringMode.STANDARD
) -> Award:
    if not isinstance(board, Board):
        raise TypeError("board must be a Board")
    if not isinstance(mode, ScoringMode):
        raise TypeError("mode must be a ScoringMode")
    tile = board.tile_at(pos)
    if tile is None:
        raise ValueError("cannot score an empty square")
    if tile.is_wind:
        raise ValueError("cannot score a wind tile")
    matches = 0
    for dr, dc in NEIGHBOR_OFFSETS:
        neighbor_pos = (pos[0] + dr, pos[1] + dc)
        if not board.in_bounds(neighbor_pos):
            continue
        neighbor = board.tile_at(neighbor_pos)
        if neighbor is None:
            continue
        if not tile.matches(neighbor):
            raise ValueError("neighbor does not match placed tile")
        matches += 1
    return award_for_matches(
        matches, mode, sun_square=board.is_sun_square(pos)
    )


def award_for_matches(
    matches: int,
    mode: ScoringMode = ScoringMode.STANDARD,
    *,
    sun_square: bool = False,
) -> Award:
    if not isinstance(mode, ScoringMode):
        raise TypeError("mode must be a ScoringMode")
    if isinstance(matches, bool) or not isinstance(matches, int):
        raise TypeError("matches must be an int")
    awards = _KIDDIE_BASE_AWARDS if mode is ScoringMode.KIDDIE else _BASE_AWARDS
    if matches not in awards:
        raise ValueError("matches must be between 0 and 4")
    sunstones, halfstones = awards[matches]
    if sun_square:
        sunstones += 1
    return Award(sunstones, halfstones)
