import pytest

from latice.board import BOARD_SIZE, MOON_SQUARE, SUN_SQUARES, Board
from latice.tiles import WIND_TILE, Color, Shape, Tile

RED_BIRD = Tile(Color.RED, Shape.BIRD)
RED_TURTLE = Tile(Color.RED, Shape.TURTLE)
NAVY_BIRD = Tile(Color.NAVY, Shape.BIRD)
NAVY_TURTLE = Tile(Color.NAVY, Shape.TURTLE)


def test_layout_constants():
    assert BOARD_SIZE == 9
    assert MOON_SQUARE == (4, 4)
    assert SUN_SQUARES == frozenset(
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
    assert isinstance(SUN_SQUARES, frozenset)


def test_fresh_board_is_empty_in_row_major_order():
    board = Board()
    expected = [(row, col) for row in range(9) for col in range(9)]
    assert board.empty_squares() == expected
    for corner in [(0, 0), (0, 8), (8, 0), (8, 8), (0, 4), (4, 0)]:
        assert board.tile_at(corner) is None
        assert board.is_empty(corner) is True


def test_empty_squares_returns_a_fresh_list():
    board = Board()
    squares = board.empty_squares()
    squares.clear()
    assert len(board.empty_squares()) == 81


def test_bounds_and_out_of_bounds_queries():
    board = Board()
    for pos in [(0, 0), (0, 8), (8, 0), (8, 8)]:
        assert board.in_bounds(pos) is True
    for pos in [(-1, 0), (0, -1), (9, 0), (0, 9), (-1, -1), (9, 9)]:
        assert board.in_bounds(pos) is False
        assert board.is_sun_square(pos) is False
        assert board.is_moon_square(pos) is False
        with pytest.raises(ValueError):
            board.tile_at(pos)
        with pytest.raises(ValueError):
            board.is_empty(pos)
    assert board.is_empty((8, 0)) is True


def test_sun_and_moon_membership_matches_constants():
    board = Board()
    sun_count = 0
    moon_count = 0
    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            pos = (row, col)
            assert board.is_sun_square(pos) is (pos in SUN_SQUARES)
            assert board.is_moon_square(pos) is (pos == MOON_SQUARE)
            sun_count += board.is_sun_square(pos)
            moon_count += board.is_moon_square(pos)
    assert sun_count == 16
    assert moon_count == 1
    assert board.is_sun_square((4, 4)) is False
    assert board.is_moon_square((0, 0)) is False


def test_seed_allows_wind_and_unmatched_layout():
    board = Board()
    assert board.seed((0, 0), WIND_TILE) is None
    assert board.seed((0, 1), RED_BIRD) is None
    assert board.seed((0, 2), NAVY_TURTLE) is None
    assert board.tile_at((0, 0)) == WIND_TILE
    assert board.tile_at((0, 1)) == RED_BIRD
    assert board.tile_at((0, 2)) == NAVY_TURTLE
    assert board.is_empty((0, 1)) is False


def test_seed_rejects_occupied_out_of_bounds_and_non_tile():
    board = Board()
    board.seed((0, 0), RED_BIRD)
    with pytest.raises(ValueError):
        board.seed((0, 0), NAVY_TURTLE)
    assert board.tile_at((0, 0)) == RED_BIRD
    with pytest.raises(ValueError):
        board.seed((-1, 0), RED_BIRD)
    with pytest.raises(ValueError):
        board.seed((9, 0), RED_BIRD)
    with pytest.raises(TypeError):
        board.seed((0, 1), "not a tile")
    with pytest.raises(TypeError):
        board.seed((0, 1), None)
    assert board.is_empty((0, 1)) is True


def test_opening_only_allows_moon_square():
    board = Board()
    assert board.can_place(RED_BIRD, MOON_SQUARE) is True
    assert board.can_place(RED_BIRD, (0, 0)) is False
    assert board.can_place(RED_BIRD, (0, 4)) is False
    assert board.can_place(RED_BIRD, (3, 4)) is False
    assert board.can_place(RED_BIRD, (4, 3)) is False
    assert board.place(RED_BIRD, MOON_SQUARE) is None
    assert board.tile_at(MOON_SQUARE) == RED_BIRD


def test_opening_moon_square_needs_matching_neighbor_once_non_empty():
    board = Board()
    board.seed((0, 0), RED_BIRD)
    assert board.can_place(NAVY_TURTLE, MOON_SQUARE) is False
    with pytest.raises(ValueError):
        board.place(NAVY_TURTLE, MOON_SQUARE)
    board.seed((3, 4), RED_TURTLE)
    assert board.can_place(NAVY_TURTLE, MOON_SQUARE) is True
    assert board.place(NAVY_TURTLE, MOON_SQUARE) is None


def test_normal_placement_needs_matching_orthogonal_neighbor():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    assert board.can_place(RED_TURTLE, (4, 5)) is True
    assert board.can_place(NAVY_BIRD, (5, 4)) is True
    assert board.can_place(NAVY_TURTLE, (4, 3)) is False
    assert board.can_place(RED_TURTLE, (0, 0)) is False


def test_placement_requires_every_occupied_neighbor_to_match():
    board = Board()
    board.seed((3, 4), RED_BIRD)
    board.seed((4, 5), NAVY_BIRD)
    assert board.can_place(RED_BIRD, (4, 4)) is True
    board.seed((5, 4), Tile(Color.GREEN, Shape.GECKO))
    assert board.can_place(RED_BIRD, (4, 4)) is False


def test_placement_ignores_diagonal_and_empty_neighbors():
    board = Board()
    board.seed((0, 0), NAVY_TURTLE)
    board.seed((0, 1), RED_BIRD)
    assert board.can_place(RED_TURTLE, (1, 1)) is True
    empty_board = Board()
    empty_board.seed((0, 0), RED_BIRD)
    assert empty_board.can_place(RED_BIRD, (1, 1)) is False


def test_placement_at_corners_and_edges():
    board = Board()
    board.seed((0, 1), RED_BIRD)
    board.seed((8, 7), RED_BIRD)
    assert board.can_place(RED_TURTLE, (0, 0)) is True
    assert board.can_place(RED_TURTLE, (8, 8)) is True
    assert board.place(RED_TURTLE, (0, 0)) is None
    assert board.place(NAVY_BIRD, (8, 8)) is None


def test_placement_onto_occupied_square_fails():
    board = Board()
    board.seed(MOON_SQUARE, RED_BIRD)
    assert board.can_place(RED_BIRD, MOON_SQUARE) is False
    with pytest.raises(ValueError):
        board.place(RED_BIRD, MOON_SQUARE)
    assert board.tile_at(MOON_SQUARE) == RED_BIRD


def test_full_board_rejects_every_placement():
    board = Board()
    tiles = [Tile(c, s) for c in Color for s in Shape]
    index = 0
    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            board.seed((row, col), tiles[index % len(tiles)])
            index += 1
    assert board.empty_squares() == []
    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            assert board.can_place(RED_BIRD, (row, col)) is False


def test_wind_cannot_be_placed():
    board = Board()
    assert board.can_place(WIND_TILE, MOON_SQUARE) is False
    with pytest.raises(ValueError):
        board.place(WIND_TILE, MOON_SQUARE)
    board.seed((4, 5), RED_BIRD)
    assert board.can_place(WIND_TILE, (4, 4)) is False
    assert board.can_place(WIND_TILE, (4, 6)) is False


def test_seeded_wind_blocks_neighbor_placement():
    board = Board()
    board.seed((4, 4), WIND_TILE)
    assert board.can_place(RED_BIRD, (4, 5)) is False
    assert board.can_place(RED_BIRD, (3, 4)) is False


def test_seeded_wind_makes_board_non_empty_for_opening():
    board = Board()
    board.seed((0, 0), WIND_TILE)
    assert board.can_place(RED_BIRD, MOON_SQUARE) is False


def test_remove_clears_square_and_returns_none():
    board = Board()
    board.seed((2, 3), WIND_TILE)
    assert board.remove((2, 3)) is None
    assert board.tile_at((2, 3)) is None
    assert board.is_empty((2, 3)) is True
    with pytest.raises(ValueError):
        board.remove((2, 3))
    with pytest.raises(ValueError):
        board.remove((9, 0))


def test_board_empty_again_uses_opening_rule():
    board = Board()
    board.seed(MOON_SQUARE, RED_BIRD)
    assert board.can_place(RED_TURTLE, (0, 0)) is False
    board.remove(MOON_SQUARE)
    assert board.can_place(RED_TURTLE, (0, 0)) is False
    assert board.can_place(RED_TURTLE, MOON_SQUARE) is True


def test_shift_moves_color_tile_without_neighbor_match():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    board.seed((4, 6), NAVY_TURTLE)
    assert board.can_shift((4, 4), (4, 5)) is True
    assert board.shift((4, 4), (4, 5)) is None
    assert board.tile_at((4, 4)) is None
    assert board.tile_at((4, 5)) == RED_BIRD


def test_shift_rejects_diagonal_two_square_and_same_square():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    assert board.can_shift((4, 4), (3, 3)) is False
    assert board.can_shift((4, 4), (4, 6)) is False
    assert board.can_shift((4, 4), (4, 4)) is False
    with pytest.raises(ValueError):
        board.shift((4, 4), (3, 3))
    assert board.tile_at((4, 4)) == RED_BIRD


def test_shift_rejects_occupied_destination_and_empty_source():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    board.seed((4, 5), NAVY_TURTLE)
    assert board.can_shift((4, 4), (4, 5)) is False
    assert board.can_shift((0, 0), (0, 1)) is False
    with pytest.raises(ValueError):
        board.shift((4, 4), (4, 5))
    assert board.tile_at((4, 4)) == RED_BIRD
    assert board.tile_at((4, 5)) == NAVY_TURTLE


def test_shift_rejects_wind_source():
    board = Board()
    board.seed((4, 4), WIND_TILE)
    assert board.can_shift((4, 4), (4, 5)) is False
    with pytest.raises(ValueError):
        board.shift((4, 4), (4, 5))
    assert board.tile_at((4, 4)) == WIND_TILE
    assert board.tile_at((4, 5)) is None


def test_shift_rejects_out_of_bounds():
    board = Board()
    board.seed((0, 0), RED_BIRD)
    moves = [
        ((-1, 0), (0, 0)),
        ((0, 0), (-1, 0)),
        ((0, 0), (0, 9)),
        ((8, 8), (9, 8)),
    ]
    for source, dest in moves:
        assert board.can_shift(source, dest) is False
        with pytest.raises(ValueError):
            board.shift(source, dest)
    assert board.tile_at((0, 0)) == RED_BIRD


def test_shift_onto_sun_and_moon_square_follows_normal_rules():
    board = Board()
    board.seed((0, 1), RED_BIRD)
    assert board.can_shift((0, 1), (0, 0)) is True
    assert board.shift((0, 1), (0, 0)) is None
    assert board.tile_at((0, 0)) == RED_BIRD
    board.seed((4, 3), NAVY_TURTLE)
    assert board.can_shift((4, 3), (4, 4)) is True
    assert board.shift((4, 3), MOON_SQUARE) is None
    assert board.tile_at(MOON_SQUARE) == NAVY_TURTLE


MALFORMED_POSITIONS = [
    None,
    (1,),
    (1, 2, 3),
    [1, 2],
    (1, "2"),
    (True, 0),
    (0, False),
]


@pytest.mark.parametrize("pos", MALFORMED_POSITIONS)
def test_malformed_position_raises_type_error(pos):
    board = Board()
    board.seed((0, 0), RED_BIRD)
    with pytest.raises(TypeError):
        board.in_bounds(pos)
    with pytest.raises(TypeError):
        board.tile_at(pos)
    with pytest.raises(TypeError):
        board.is_empty(pos)
    with pytest.raises(TypeError):
        board.is_sun_square(pos)
    with pytest.raises(TypeError):
        board.is_moon_square(pos)
    with pytest.raises(TypeError):
        board.can_place(RED_BIRD, pos)
    with pytest.raises(TypeError):
        board.place(RED_BIRD, pos)
    with pytest.raises(TypeError):
        board.seed(pos, RED_BIRD)
    with pytest.raises(TypeError):
        board.remove(pos)
    with pytest.raises(TypeError):
        board.can_shift(pos, (0, 1))
    with pytest.raises(TypeError):
        board.can_shift((0, 0), pos)
    with pytest.raises(TypeError):
        board.shift(pos, (0, 1))
    with pytest.raises(TypeError):
        board.shift((0, 0), pos)


@pytest.mark.parametrize("tile", ["not a tile", None, 42])
def test_non_tile_raises_type_error(tile):
    board = Board()
    with pytest.raises(TypeError):
        board.can_place(tile, MOON_SQUARE)
    with pytest.raises(TypeError):
        board.place(tile, MOON_SQUARE)
    with pytest.raises(TypeError):
        board.seed((0, 0), tile)


def test_illegal_moves_leave_board_unchanged():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    empty_before = board.empty_squares()

    with pytest.raises(ValueError):
        board.place(NAVY_TURTLE, (4, 5))
    assert board.tile_at((4, 5)) is None
    assert board.empty_squares() == empty_before

    with pytest.raises(ValueError):
        board.place(RED_BIRD, (9, 0))
    assert board.empty_squares() == empty_before

    with pytest.raises(ValueError):
        board.remove((0, 0))
    assert board.empty_squares() == empty_before

    with pytest.raises(ValueError):
        board.shift((4, 4), (4, 6))
    assert board.tile_at((4, 4)) == RED_BIRD
    assert board.tile_at((4, 6)) is None
    assert board.empty_squares() == empty_before


def test_can_place_and_can_shift_return_false_for_out_of_bounds():
    board = Board()
    board.seed((0, 0), RED_BIRD)
    for pos in [(-1, 0), (0, -1), (9, 0), (0, 9)]:
        assert board.can_place(RED_BIRD, pos) is False
    assert board.can_shift((0, 0), (-1, 0)) is False
