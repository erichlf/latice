from latice.tiles import Tile

BOARD_SIZE = 9
MOON_SQUARE = (4, 4)
SUN_SQUARES = frozenset(
    {
        (0, 0),
        (1, 1),
        (2, 2),
        (0, 4),
        (4, 0),
        (0, 8),
        (1, 7),
        (2, 6),
        (4, 8),
        (8, 8),
        (7, 7),
        (6, 6),
        (8, 0),
        (8, 4),
        (7, 1),
        (6, 2),
    }
)


def _is_valid_pos(pos: object) -> bool:
    return (
        isinstance(pos, tuple)
        and len(pos) == 2
        and all(isinstance(c, int) and not isinstance(c, bool) for c in pos)
    )


def _require_pos(pos: object) -> None:
    if not _is_valid_pos(pos):
        raise TypeError("position must be a tuple of two ints")


def _require_tile(tile: object) -> None:
    if not isinstance(tile, Tile):
        raise TypeError("tile must be a Tile")


def _in_bounds(pos: tuple[int, int]) -> bool:
    row, col = pos
    return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE


def _neighbors(pos: tuple[int, int]) -> list[tuple[int, int]]:
    row, col = pos
    return [(row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1)]


class Board:
    def __init__(self) -> None:
        self._tiles: dict[tuple[int, int], Tile] = {}

    def in_bounds(self, pos: tuple[int, int]) -> bool:
        _require_pos(pos)
        return _in_bounds(pos)

    def tile_at(self, pos: tuple[int, int]) -> Tile | None:
        _require_pos(pos)
        if not _in_bounds(pos):
            raise ValueError("position out of bounds")
        return self._tiles.get(pos)

    def is_empty(self, pos: tuple[int, int]) -> bool:
        _require_pos(pos)
        if not _in_bounds(pos):
            raise ValueError("position out of bounds")
        return pos not in self._tiles

    def is_sun_square(self, pos: tuple[int, int]) -> bool:
        _require_pos(pos)
        return pos in SUN_SQUARES

    def is_moon_square(self, pos: tuple[int, int]) -> bool:
        _require_pos(pos)
        return pos == MOON_SQUARE

    def empty_squares(self) -> list[tuple[int, int]]:
        return [
            (row, col)
            for row in range(BOARD_SIZE)
            for col in range(BOARD_SIZE)
            if (row, col) not in self._tiles
        ]

    def can_place(self, tile: Tile, pos: tuple[int, int]) -> bool:
        _require_pos(pos)
        _require_tile(tile)
        if tile.is_wind or not _in_bounds(pos) or pos in self._tiles:
            return False
        if not self._tiles:
            return pos == MOON_SQUARE
        neighbor_tiles = [
            self._tiles[neighbor_pos]
            for neighbor_pos in _neighbors(pos)
            if neighbor_pos in self._tiles
        ]
        return bool(neighbor_tiles) and all(
            tile.matches(neighbor_tile) for neighbor_tile in neighbor_tiles
        )

    def place(self, tile: Tile, pos: tuple[int, int]) -> None:
        if not self.can_place(tile, pos):
            raise ValueError("illegal placement")
        self._tiles[pos] = tile

    def seed(self, pos: tuple[int, int], tile: Tile) -> None:
        _require_pos(pos)
        _require_tile(tile)
        if not _in_bounds(pos) or pos in self._tiles:
            raise ValueError("invalid seed position")
        self._tiles[pos] = tile

    def remove(self, pos: tuple[int, int]) -> None:
        _require_pos(pos)
        if not _in_bounds(pos) or pos not in self._tiles:
            raise ValueError("invalid remove position")
        del self._tiles[pos]

    def can_shift(self, source: tuple[int, int], dest: tuple[int, int]) -> bool:
        _require_pos(source)
        _require_pos(dest)
        if not _in_bounds(source) or not _in_bounds(dest):
            return False
        tile = self._tiles.get(source)
        if tile is None or tile.is_wind or dest in self._tiles:
            return False
        return abs(source[0] - dest[0]) + abs(source[1] - dest[1]) == 1

    def shift(self, source: tuple[int, int], dest: tuple[int, int]) -> None:
        if not self.can_shift(source, dest):
            raise ValueError("illegal shift")
        self._tiles[dest] = self._tiles.pop(source)
