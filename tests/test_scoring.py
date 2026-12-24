from dataclasses import FrozenInstanceError

import pytest

from latice.board import Board
from latice.scoring import Award, ScoringMode, score_placement
from latice.tiles import WIND_TILE, Color, Shape, Tile

RED_BIRD = Tile(Color.RED, Shape.BIRD)
RED_TURTLE = Tile(Color.RED, Shape.TURTLE)
NAVY_BIRD = Tile(Color.NAVY, Shape.BIRD)
NAVY_TURTLE = Tile(Color.NAVY, Shape.TURTLE)


def test_award_equal_values_compare_equal_and_hash_equal():
    assert Award(1, 0) == Award(1, 0)
    assert hash(Award(1, 0)) == hash(Award(1, 0))


def test_award_different_values_compare_unequal():
    assert Award(1, 0) != Award(0, 1)


def test_award_fields_in_declared_order():
    award = Award(2, 1)
    assert award.sunstones == 2
    assert award.halfstones == 1


def test_award_is_immutable():
    award = Award(1, 0)
    with pytest.raises(FrozenInstanceError):
        award.sunstones = 2
    with pytest.raises(FrozenInstanceError):
        award.halfstones = 1


@pytest.mark.parametrize(
    ("sunstones", "halfstones"),
    [
        (True, 0),
        (False, 0),
        (1.0, 0),
        ("1", 0),
        (None, 0),
        (0, True),
        (0, False),
        (0, 1.0),
        (0, "1"),
        (0, None),
    ],
)
def test_award_non_int_field_raises_type_error(sunstones, halfstones):
    with pytest.raises(TypeError):
        Award(sunstones, halfstones)


@pytest.mark.parametrize(("sunstones", "halfstones"), [(-1, 0), (0, -1)])
def test_award_negative_field_raises_value_error(sunstones, halfstones):
    with pytest.raises(ValueError):
        Award(sunstones, halfstones)


def test_award_has_no_upper_bound():
    award = Award(100, 100)
    assert award.sunstones == 100
    assert award.halfstones == 100


NEIGHBOR_OFFSETS = [(-1, 0), (1, 0), (0, -1), (0, 1)]


@pytest.mark.parametrize(
    ("match_count", "expected"),
    [
        (0, Award(0, 0)),
        (1, Award(0, 0)),
        (2, Award(0, 1)),
        (3, Award(1, 0)),
        (4, Award(2, 0)),
    ],
)
def test_interior_match_counts_off_sun_square(match_count, expected):
    board = Board()
    pos = (4, 5)
    board.seed(pos, RED_BIRD)
    for offset, tile in zip(
        NEIGHBOR_OFFSETS[:match_count], [RED_TURTLE, NAVY_BIRD] * 2, strict=False
    ):
        board.seed((pos[0] + offset[0], pos[1] + offset[1]), tile)
    assert score_placement(board, pos) == expected


@pytest.mark.parametrize(
    ("match_count", "expected"),
    [
        (0, Award(1, 0)),
        (1, Award(1, 0)),
        (2, Award(1, 1)),
        (3, Award(2, 0)),
        (4, Award(3, 0)),
    ],
)
def test_sun_bonus_at_every_match_count(match_count, expected):
    board = Board()
    pos = (1, 1)
    board.seed(pos, RED_BIRD)
    for offset, tile in zip(
        NEIGHBOR_OFFSETS[:match_count], [RED_TURTLE, NAVY_BIRD] * 2, strict=False
    ):
        board.seed((pos[0] + offset[0], pos[1] + offset[1]), tile)
    assert score_placement(board, pos) == expected


def test_latice_on_sun_square_awards_three_sunstones():
    board = Board()
    pos = (1, 1)
    board.seed(pos, RED_BIRD)
    for dr, dc in NEIGHBOR_OFFSETS:
        board.seed((pos[0] + dr, pos[1] + dc), RED_BIRD)
    assert score_placement(board, pos) == Award(3, 0)


def test_opening_tile_on_moon_square_awards_nothing():
    board = Board()
    board.place(RED_BIRD, (4, 4))
    assert score_placement(board, (4, 4)) == Award(0, 0)


def test_seeded_isolated_tile_off_and_on_sun_square():
    board = Board()
    board.seed((4, 5), RED_BIRD)
    assert score_placement(board, (4, 5)) == Award(0, 0)

    sun_board = Board()
    sun_board.seed((1, 1), RED_BIRD)
    assert score_placement(sun_board, (1, 1)) == Award(1, 0)


def _snapshot(board, positions):
    return (
        {pos: board.tile_at(pos) for pos in positions},
        board.empty_squares(),
    )


@pytest.mark.parametrize("kind", [RED_TURTLE, NAVY_BIRD, RED_BIRD])
def test_each_match_kind_adds_one_matching_side(kind):
    board = Board()
    board.seed((4, 5), RED_BIRD)
    board.seed((3, 5), kind)
    board.seed((4, 6), RED_TURTLE)
    assert score_placement(board, (4, 5)) == Award(0, 1)


def test_identical_neighbor_counts_once_per_side():
    board = Board()
    board.seed((4, 5), RED_BIRD)
    for dr, dc in NEIGHBOR_OFFSETS:
        board.seed((4 + dr, 5 + dc), RED_BIRD)
    assert score_placement(board, (4, 5)) == Award(2, 0)


def test_matching_diagonals_do_not_count():
    board = Board()
    board.seed((4, 5), RED_BIRD)
    for pos in [(3, 4), (3, 6), (5, 4), (5, 6)]:
        board.seed(pos, RED_BIRD)
    assert score_placement(board, (4, 5)) == Award(0, 0)


def test_mismatching_diagonal_does_not_raise_or_count():
    board = Board()
    board.seed((4, 5), RED_BIRD)
    board.seed((4, 4), RED_TURTLE)
    board.seed((3, 6), NAVY_TURTLE)
    assert score_placement(board, (4, 5)) == Award(0, 0)


def test_corner_double_on_sun_square_with_off_board_neighbors():
    board = Board()
    board.seed((0, 0), RED_BIRD)
    board.seed((0, 1), RED_TURTLE)
    board.seed((1, 0), NAVY_BIRD)
    assert score_placement(board, (0, 0)) == Award(1, 1)


def test_edge_trefoil_ignores_off_board_neighbor():
    board = Board()
    board.seed((0, 2), RED_BIRD)
    board.seed((0, 1), RED_TURTLE)
    board.seed((0, 3), NAVY_BIRD)
    board.seed((1, 2), RED_BIRD)
    assert score_placement(board, (0, 2)) == Award(1, 0)


def test_successful_scoring_leaves_board_unchanged():
    board = Board()
    positions = [(4, 5), (3, 5), (4, 4), (4, 6)]
    board.seed((4, 5), RED_BIRD)
    board.seed((3, 5), RED_TURTLE)
    board.seed((4, 4), NAVY_BIRD)
    board.seed((4, 6), RED_BIRD)
    before = _snapshot(board, positions)
    assert score_placement(board, (4, 5)) == Award(1, 0)
    assert _snapshot(board, positions) == before


@pytest.mark.parametrize("board", [None, "board", 42, object()])
def test_non_board_argument_raises_type_error(board):
    with pytest.raises(TypeError):
        score_placement(board, (4, 5))


MALFORMED_POSITIONS = [
    None,
    (1,),
    (1, 2, 3),
    [1, 2],
    (1, "2"),
    (True, 0),
    (0, False),
    (1.0, 2),
]


@pytest.mark.parametrize("pos", MALFORMED_POSITIONS)
def test_malformed_position_raises_type_error(pos):
    board = Board()
    board.seed((0, 0), RED_BIRD)
    before = _snapshot(board, [(0, 0), (0, 1), (1, 0)])
    with pytest.raises(TypeError):
        score_placement(board, pos)
    assert _snapshot(board, [(0, 0), (0, 1), (1, 0)]) == before


@pytest.mark.parametrize(
    "pos", [(-1, 0), (0, -1), (9, 0), (0, 9), (-1, -1), (9, 9)]
)
def test_out_of_bounds_position_raises_value_error(pos):
    board = Board()
    board.seed((0, 0), RED_BIRD)
    before = _snapshot(board, [(0, 0), (0, 1), (1, 0)])
    with pytest.raises(ValueError):
        score_placement(board, pos)
    assert _snapshot(board, [(0, 0), (0, 1), (1, 0)]) == before


def test_empty_square_raises_value_error():
    board = Board()
    before = _snapshot(board, [(4, 5), (4, 4), (4, 6)])
    with pytest.raises(ValueError):
        score_placement(board, (4, 5))
    assert _snapshot(board, [(4, 5), (4, 4), (4, 6)]) == before


def test_empty_sun_square_with_seeded_neighbors_raises_value_error():
    board = Board()
    board.seed((0, 1), RED_BIRD)
    board.seed((1, 0), RED_TURTLE)
    board.seed((1, 2), NAVY_BIRD)
    board.seed((2, 1), RED_BIRD)
    positions = [(1, 1), (0, 1), (1, 0), (1, 2), (2, 1)]
    before = _snapshot(board, positions)
    with pytest.raises(ValueError):
        score_placement(board, (1, 1))
    assert _snapshot(board, positions) == before


def test_wind_tile_at_target_raises_value_error():
    board = Board()
    board.seed((4, 5), WIND_TILE)
    positions = [(4, 5), (4, 4)]
    before = _snapshot(board, positions)
    with pytest.raises(ValueError):
        score_placement(board, (4, 5))
    assert _snapshot(board, positions) == before


@pytest.mark.parametrize("neighbor", [NAVY_TURTLE, WIND_TILE])
def test_nonmatching_occupied_neighbor_raises_value_error(neighbor):
    board = Board()
    board.seed((4, 5), RED_BIRD)
    board.seed((4, 4), neighbor)
    positions = [(4, 5), (4, 4)]
    before = _snapshot(board, positions)
    with pytest.raises(ValueError):
        score_placement(board, (4, 5))
    assert _snapshot(board, positions) == before


@pytest.mark.parametrize(
    ("match_count", "expected"),
    [
        (0, Award(0, 0)),
        (1, Award(0, 1)),
        (2, Award(1, 0)),
        (3, Award(1, 0)),
        (4, Award(1, 0)),
    ],
)
def test_kiddie_interior_match_counts_off_sun_square(match_count, expected):
    board = Board()
    pos = (4, 5)
    board.seed(pos, RED_BIRD)
    for offset, tile in zip(
        NEIGHBOR_OFFSETS[:match_count], [RED_TURTLE, NAVY_BIRD] * 2, strict=False
    ):
        board.seed((pos[0] + offset[0], pos[1] + offset[1]), tile)
    assert score_placement(board, pos, mode=ScoringMode.KIDDIE) == expected


@pytest.mark.parametrize(
    ("match_count", "expected"),
    [
        (0, Award(1, 0)),
        (1, Award(1, 1)),
        (2, Award(2, 0)),
        (3, Award(2, 0)),
        (4, Award(2, 0)),
    ],
)
def test_kiddie_sun_square_awards_at_every_match_count(match_count, expected):
    board = Board()
    pos = (1, 1)
    board.seed(pos, RED_BIRD)
    for offset, tile in zip(
        NEIGHBOR_OFFSETS[:match_count], [RED_TURTLE, NAVY_BIRD] * 2, strict=False
    ):
        board.seed((pos[0] + offset[0], pos[1] + offset[1]), tile)
    assert score_placement(board, pos, mode=ScoringMode.KIDDIE) == expected


@pytest.mark.parametrize("mode", ["KIDDIE", "STANDARD", None, 0, object()])
def test_non_scoring_mode_raises_type_error(mode):
    board = Board()
    board.seed((4, 5), RED_BIRD)
    with pytest.raises(TypeError):
        score_placement(board, (4, 5), mode=mode)


@pytest.mark.parametrize("mode", [ScoringMode.STANDARD, ScoringMode.KIDDIE])
def test_scoring_errors_apply_in_every_mode(mode):
    empty_board = Board()
    with pytest.raises(ValueError):
        score_placement(empty_board, (4, 5), mode=mode)

    wind_board = Board()
    wind_board.seed((4, 5), WIND_TILE)
    with pytest.raises(ValueError):
        score_placement(wind_board, (4, 5), mode=mode)

    mismatch_board = Board()
    mismatch_board.seed((4, 5), RED_BIRD)
    mismatch_board.seed((4, 4), NAVY_TURTLE)
    with pytest.raises(ValueError):
        score_placement(mismatch_board, (4, 5), mode=mode)
