from dataclasses import dataclass

from latice.board import Board

_NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))
_BASE_AWARDS = {
    0: (0, 0),
    1: (0, 0),
    2: (0, 1),
    3: (1, 0),
    4: (2, 0),
}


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


def score_placement(board: Board, pos: tuple[int, int]) -> Award:
    if not isinstance(board, Board):
        raise TypeError("board must be a Board")
    tile = board.tile_at(pos)
    if tile is None:
        raise ValueError("cannot score an empty square")
    if tile.is_wind:
        raise ValueError("cannot score a wind tile")
    matches = 0
    for dr, dc in _NEIGHBOR_OFFSETS:
        neighbor_pos = (pos[0] + dr, pos[1] + dc)
        if not board.in_bounds(neighbor_pos):
            continue
        neighbor = board.tile_at(neighbor_pos)
        if neighbor is None:
            continue
        if not tile.matches(neighbor):
            raise ValueError("neighbor does not match placed tile")
        matches += 1
    sunstones, halfstones = _BASE_AWARDS[matches]
    if board.is_sun_square(pos):
        sunstones += 1
    return Award(sunstones, halfstones)
