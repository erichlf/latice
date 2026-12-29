import random
from collections import Counter

import pytest
from support import CountingSequence

from latice.board import Board
from latice.clock import (
    ChessClock,
    ChessPreset,
    TimedMode,
    TurnTimer,
)
from latice.game import Game
from latice.game_factory import SetupKind, create_game
from latice.player import standard_setup
from latice.scoring import ScoringMode
from latice.tiles import build_deck

FAST_START_COORDS = [
    (2, 2),
    (2, 6),
    (3, 3),
    (3, 5),
    (4, 4),
    (5, 3),
    (5, 5),
    (6, 2),
    (6, 6),
]

SPIKE_COORDS = [
    (1, 1),
    (1, 7),
    (2, 2),
    (2, 4),
    (2, 6),
    (3, 3),
    (3, 4),
    (3, 5),
    (4, 2),
    (4, 3),
    (4, 4),
    (4, 5),
    (4, 6),
    (5, 3),
    (5, 4),
    (5, 5),
    (6, 2),
    (6, 4),
    (6, 6),
    (7, 1),
    (7, 7),
]

ENDGAME_COORDS = [
    (0, 0),
    (0, 4),
    (0, 8),
    (1, 1),
    (1, 4),
    (1, 7),
    (2, 2),
    (2, 4),
    (2, 6),
    (3, 3),
    (3, 4),
    (3, 5),
    (4, 0),
    (4, 1),
    (4, 2),
    (4, 3),
    (4, 4),
    (4, 5),
    (4, 6),
    (4, 7),
    (4, 8),
    (5, 3),
    (5, 4),
    (5, 5),
    (6, 2),
    (6, 4),
    (6, 6),
    (7, 1),
    (7, 4),
    (7, 7),
    (8, 0),
    (8, 4),
    (8, 8),
]

PRESET_COORDS = [
    (SetupKind.FAST_START, FAST_START_COORDS, 9),
    (SetupKind.SPIKE, SPIKE_COORDS, 21),
    (SetupKind.ENDGAME, ENDGAME_COORDS, 33),
]

PRESET_TOTALS = {
    (SetupKind.FAST_START, 2): ([38, 37], [33, 32]),
    (SetupKind.FAST_START, 3): ([25, 25, 25], [20, 20, 20]),
    (SetupKind.FAST_START, 4): ([19, 19, 19, 18], [14, 14, 14, 13]),
    (SetupKind.SPIKE, 2): ([32, 31], [27, 26]),
    (SetupKind.SPIKE, 3): ([21, 21, 21], [16, 16, 16]),
    (SetupKind.SPIKE, 4): ([16, 16, 16, 15], [11, 11, 11, 10]),
    (SetupKind.ENDGAME, 2): ([26, 25], [21, 20]),
    (SetupKind.ENDGAME, 3): ([17, 17, 17], [12, 12, 12]),
    (SetupKind.ENDGAME, 4): ([13, 13, 13, 12], [8, 8, 8, 7]),
}

STARTING_STONES = {
    SetupKind.STANDARD: (0, 0),
    SetupKind.TOURNAMENT: (0, 0),
    SetupKind.KIDDIE: (0, 0),
    SetupKind.FAST_START: (1, 0),
    SetupKind.SPIKE: (1, 1),
    SetupKind.ENDGAME: (2, 0),
}


def _board_tiles(board):
    return [
        tile
        for row in range(9)
        for col in range(9)
        if (tile := board.tile_at((row, col))) is not None
    ]


def test_setup_kind_members():
    assert {member.name for member in SetupKind} == {
        "STANDARD",
        "TOURNAMENT",
        "KIDDIE",
        "FAST_START",
        "SPIKE",
        "ENDGAME",
    }


@pytest.mark.parametrize("setup", ["STANDARD", None, 0, "fast_start", object()])
def test_create_game_rejects_non_enum_setup(setup):
    with pytest.raises(TypeError):
        create_game(["Alice", "Bob"], 0, seed=1, setup=setup)


@pytest.mark.parametrize("setup", list(SetupKind))
def test_create_game_is_deterministic_for_same_seed(setup):
    names = ["Alice", "Bob", "Carol"]
    first = create_game(names, 1, seed=42, setup=setup)
    second = create_game(names, 1, seed=42, setup=setup)
    for row in range(9):
        for col in range(9):
            assert first.board.tile_at((row, col)) == second.board.tile_at((row, col))
    assert len(first.players) == len(second.players)
    for left, right in zip(first.players, second.players):
        assert left.name == right.name
        assert left.rack == right.rack
        assert left.pool == right.pool
        assert left.sunstones == right.sunstones
        assert left.halfstones == right.halfstones


def test_three_argument_create_game_matches_standard_setup():
    names = ["Alice", "Bob", "Carol"]
    game = create_game(names, 1, seed=42)
    rng = random.Random(42)
    players = standard_setup(names, rng)
    expected = Game(Board(), players, 1, rng)
    assert game.players == expected.players
    assert game.current_player_index == expected.current_player_index
    assert _board_tiles(game.board) == []
    assert game.is_opening_move


def test_create_game_with_explicit_standard_matches_default():
    names = ["Alice", "Bob"]
    default = create_game(names, 0, seed=5)
    explicit = create_game(names, 0, seed=5, setup=SetupKind.STANDARD)
    assert default.players == explicit.players
    assert _board_tiles(default.board) == _board_tiles(explicit.board)


def test_tournament_create_game_has_empty_board_and_zero_stones():
    game = create_game(["Alice", "Bob", "Carol"], 2, seed=8, setup=SetupKind.TOURNAMENT)
    assert _board_tiles(game.board) == []
    assert game.is_opening_move
    assert game.current_player_index == 2
    assert all(
        player.sunstones == 0 and player.halfstones == 0 for player in game.players
    )
    for player in game.players:
        tiles = player.pool + player.rack
        assert sum(1 for tile in tiles if tile.is_wind) == 4
        assert sum(1 for tile in tiles if not tile.is_wind) == 24


@pytest.mark.parametrize(("setup", "coords", "count"), PRESET_COORDS)
def test_preset_places_tiles_on_exact_coordinates(setup, coords, count):
    game = create_game(["Alice", "Bob"], 0, seed=5, setup=setup)
    occupied = {
        (row, col)
        for row in range(9)
        for col in range(9)
        if game.board.tile_at((row, col)) is not None
    }
    assert occupied == set(coords)
    assert len(occupied) == count
    for pos in coords:
        tile = game.board.tile_at(pos)
        assert tile is not None
        assert not tile.is_wind


@pytest.mark.parametrize("setup", list(SetupKind))
def test_every_setup_conserves_all_tiles(setup):
    game = create_game(["Alice", "Bob"], 0, seed=11, setup=setup)
    board_tiles = _board_tiles(game.board)
    player_tiles = [tile for player in game.players for tile in player.rack + player.pool]
    dealt = Counter(board_tiles + player_tiles)
    if setup is SetupKind.KIDDIE:
        assert sum(dealt.values()) == 72
        assert dealt == Counter(tile for tile in build_deck() if not tile.is_wind)
        assert sum(1 for tile in dealt.elements() if tile.is_wind) == 0
    else:
        assert sum(dealt.values()) == 84
        assert dealt == Counter(build_deck())
        assert sum(1 for tile in dealt.elements() if tile.is_wind) == 12


@pytest.mark.parametrize("setup", [item[0] for item in PRESET_COORDS])
@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_preset_totals_and_pool_sizes(setup, player_count):
    names = [f"Player {i}" for i in range(player_count)]
    game = create_game(names, 0, seed=9, setup=setup)
    totals, pools = PRESET_TOTALS[(setup, player_count)]
    assert [player.remaining_tiles for player in game.players] == totals
    assert [len(player.pool) for player in game.players] == pools
    assert all(len(player.rack) == 5 for player in game.players)
    assert [player.name for player in game.players] == names


def test_fast_start_extra_tile_follows_starting_player():
    game = create_game(["Alice", "Bob"], 1, seed=9, setup=SetupKind.FAST_START)
    alice, bob = game.players
    assert [player.name for player in game.players] == ["Alice", "Bob"]
    assert bob.remaining_tiles == 38
    assert len(bob.pool) == 33
    assert len(bob.rack) == 5
    assert alice.remaining_tiles == 37
    assert len(alice.pool) == 32
    assert len(alice.rack) == 5


@pytest.mark.parametrize("setup", list(SetupKind))
@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_every_setup_gives_every_player_a_five_tile_rack(setup, player_count):
    names = [f"Player {i}" for i in range(player_count)]
    game = create_game(names, 1, seed=3, setup=setup)
    assert all(len(player.rack) == 5 for player in game.players)


@pytest.mark.parametrize(("setup", "stones"), list(STARTING_STONES.items()))
def test_starting_stones_for_every_setup(setup, stones):
    game = create_game(["Alice", "Bob", "Carol"], 0, seed=12, setup=setup)
    expected_sun, expected_half = stones
    assert all(
        player.sunstones == expected_sun and player.halfstones == expected_half
        for player in game.players
    )


def test_preset_seeded_sun_and_moon_tiles_award_no_stones():
    game = create_game(["Alice", "Bob"], 0, seed=12, setup=SetupKind.FAST_START)
    assert game.board.tile_at((2, 2)) is not None
    assert game.board.is_sun_square((2, 2))
    assert game.board.tile_at((4, 4)) is not None
    assert game.board.is_moon_square((4, 4))
    assert all(
        player.sunstones == 1 and player.halfstones == 0 for player in game.players
    )


@pytest.mark.parametrize("setup", [item[0] for item in PRESET_COORDS])
def test_preset_opening_state(setup):
    game = create_game(["Alice", "Bob"], 1, seed=4, setup=setup)
    assert not game.is_opening_move
    assert game.current_player_index == 1
    assert game.is_next_move_free


@pytest.mark.parametrize("setup", [item[0] for item in PRESET_COORDS])
def test_preset_allows_legal_first_placement_without_payment(setup):
    move = None
    for seed in range(50):
        candidate = create_game(["Alice", "Bob"], 0, seed=seed, setup=setup)
        player = candidate.current_player
        for index, tile in enumerate(player.rack):
            for row in range(9):
                for col in range(9):
                    if candidate.board.can_place(tile, (row, col)):
                        move = (candidate, index, (row, col))
                        break
                if move:
                    break
            if move:
                break
        if move:
            break
    assert move is not None
    candidate, index, pos = move
    candidate.place_tile(index, pos)
    assert candidate.board.tile_at(pos) is not None


@pytest.mark.parametrize(
    "setup", [SetupKind.STANDARD, SetupKind.TOURNAMENT, SetupKind.KIDDIE]
)
def test_empty_board_setups_are_opening_moves(setup):
    game = create_game(["Alice", "Bob"], 0, seed=4, setup=setup)
    assert game.is_opening_move


@pytest.mark.parametrize("names", [["Alice"], [str(i) for i in range(5)]])
def test_create_game_invalid_player_count_raises_value_error(names):
    with pytest.raises(ValueError):
        create_game(names, 0, seed=1)


@pytest.mark.parametrize(
    "names",
    [["Alice", ""], ["Alice", "   "], ["Alice", " Alice "], ["Alice", "Alice"]],
)
def test_create_game_invalid_names_raise_value_error(names):
    with pytest.raises(ValueError):
        create_game(names, 0, seed=1)


@pytest.mark.parametrize("names", [["Alice", 42], [42, 42]])
def test_create_game_non_string_names_raise_type_error(names):
    with pytest.raises(TypeError):
        create_game(names, 0, seed=1)


@pytest.mark.parametrize("names", ["Alice", b"Alice", None, 42])
def test_create_game_wrong_names_container_raises_type_error(names):
    with pytest.raises(TypeError):
        create_game(names, 0, seed=1)


@pytest.mark.parametrize("index", [True, False, 1.0, "0", None])
def test_create_game_non_int_or_bool_first_player_raises_type_error(index):
    with pytest.raises(TypeError):
        create_game(["Alice", "Bob"], index, seed=1)


@pytest.mark.parametrize("index", [-1, 2, 5])
def test_create_game_out_of_range_first_player_raises_value_error(index):
    with pytest.raises(ValueError):
        create_game(["Alice", "Bob"], index, seed=1)


@pytest.mark.parametrize("setup", list(SetupKind))
def test_create_game_snapshots_names_once(setup):
    names = CountingSequence([" Alice ", "Bob"])
    game = create_game(names, 0, seed=1, setup=setup)
    assert names.iterations == 1
    assert names.reads == 2
    assert [player.name for player in game.players] == ["Alice", "Bob"]


@pytest.mark.parametrize("setup", [item[0] for item in PRESET_COORDS])
def test_preset_wind_tiles_are_only_in_player_racks_and_pools(setup):
    game = create_game(["Alice", "Bob", "Carol"], 1, seed=7, setup=setup)
    board_winds = [tile for tile in _board_tiles(game.board) if tile.is_wind]
    player_winds = [
        tile
        for player in game.players
        for tile in player.rack + player.pool
        if tile.is_wind
    ]
    assert board_winds == []
    assert len(player_winds) == 12


@pytest.mark.parametrize(
    ("player_count", "remaining", "pool_size"),
    [(2, 36, 31), (3, 24, 19), (4, 18, 13)],
)
def test_kiddie_create_game_deals_only_color_tiles_evenly(
    player_count, remaining, pool_size
):
    names = [f"Player {i}" for i in range(player_count)]
    game = create_game(names, 0, seed=9, setup=SetupKind.KIDDIE)
    assert _board_tiles(game.board) == []
    assert game.is_opening_move
    assert [player.name for player in game.players] == names
    for player in game.players:
        tiles = player.pool + player.rack
        assert len(tiles) == remaining
        assert len(player.rack) == 5
        assert len(player.pool) == pool_size
        assert player.remaining_tiles == remaining
        assert player.sunstones == 0
        assert player.halfstones == 0
        assert all(not tile.is_wind for tile in tiles)


@pytest.mark.parametrize("setup", list(SetupKind))
def test_create_game_selects_scoring_mode_by_setup(setup):
    game = create_game(["Alice", "Bob"], 0, seed=1, setup=setup)
    expected = ScoringMode.KIDDIE if setup is SetupKind.KIDDIE else ScoringMode.STANDARD
    assert game._mode is expected


@pytest.mark.parametrize(("player_count", "cost"), [(2, 3), (3, 3), (4, 2)])
def test_kiddie_factory_game_wind_buyback_cost_and_empty_discard(player_count, cost):
    names = [f"Player {i}" for i in range(player_count)]
    game = create_game(names, 0, seed=9, setup=SetupKind.KIDDIE)
    assert game.wind_buyback_cost == cost
    assert game.wind_discard_pile == []


def test_timed_mode_members():
    assert [member.name for member in TimedMode] == [
        "NONE",
        "TURN_TIMER",
        "REGULATION",
        "BLITZ",
        "BULLET",
    ]


def test_create_game_defaults_to_no_clock():
    game = create_game(["Alice", "Bob"], 0, seed=1)
    assert game.clock is None


def test_create_game_gives_fresh_turn_timer():
    game = create_game(["Alice", "Bob"], 0, seed=1, timed=TimedMode.TURN_TIMER)
    assert isinstance(game.clock, TurnTimer)
    other = create_game(
        ["Alice", "Bob"], 0, seed=1, timed=TimedMode.TURN_TIMER
    )
    assert other.clock is not game.clock


@pytest.mark.parametrize(
    ("timed", "preset"),
    [
        (TimedMode.REGULATION, ChessPreset.REGULATION),
        (TimedMode.BLITZ, ChessPreset.BLITZ),
        (TimedMode.BULLET, ChessPreset.BULLET),
    ],
)
def test_create_game_gives_chess_clock_for_selected_preset(timed, preset):
    game = create_game(["Alice", "Bob"], 0, seed=1, timed=timed)
    assert isinstance(game.clock, ChessClock)
    assert game.clock.preset is preset
    first, second = game.clock.remaining_seconds
    assert abs(first - preset.initial_seconds) < 1
    assert second == float(preset.initial_seconds)


@pytest.mark.parametrize("timed", ["NONE", None, 0, "turn_timer", object()])
def test_create_game_rejects_non_timed_mode(timed):
    with pytest.raises(TypeError):
        create_game(["Alice", "Bob"], 0, seed=1, timed=timed)


@pytest.mark.parametrize(
    "timed", [TimedMode.REGULATION, TimedMode.BLITZ, TimedMode.BULLET]
)
@pytest.mark.parametrize("player_count", [3, 4])
def test_create_game_rejects_chess_clock_outside_two_players(
    timed, player_count
):
    names = [f"Player {i}" for i in range(player_count)]
    with pytest.raises(
        ValueError, match="chess clock requires exactly two players"
    ):
        create_game(names, 0, seed=1, timed=timed)


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_create_game_allows_turn_timer_for_two_to_four_players(player_count):
    names = [f"Player {i}" for i in range(player_count)]
    game = create_game(names, 0, seed=1, timed=TimedMode.TURN_TIMER)
    assert isinstance(game.clock, TurnTimer)


def test_create_game_defaults_to_all_human_normal_difficulty():
    from latice.ai import Difficulty, PlayerKind

    game = create_game(["Alice", "Bob"], 0, seed=1)

    assert [player.kind for player in game.players] == [
        PlayerKind.HUMAN,
        PlayerKind.HUMAN,
    ]
    assert game.difficulty is Difficulty.NORMAL


def test_create_game_sets_kinds_and_difficulty():
    from latice.ai import Difficulty, PlayerKind

    game = create_game(
        ["Alice", "Bob", "Cara"],
        1,
        seed=2,
        kinds=[PlayerKind.COMPUTER, PlayerKind.HUMAN, PlayerKind.COMPUTER],
        difficulty=Difficulty.HARD,
    )

    assert [player.kind for player in game.players] == [
        PlayerKind.COMPUTER,
        PlayerKind.HUMAN,
        PlayerKind.COMPUTER,
    ]
    assert game.difficulty is Difficulty.HARD
    assert game.current_player.name == "Bob"


@pytest.mark.parametrize(
    "kinds",
    [
        [],
        ["COMPUTER"],
        ["COMPUTER", "HUMAN", "HUMAN"],
        [None, None],
    ],
)
def test_create_game_rejects_bad_kinds(kinds):
    with pytest.raises((TypeError, ValueError)):
        create_game(["Alice", "Bob"], 0, seed=1, kinds=kinds)


@pytest.mark.parametrize("difficulty", ["NORMAL", None, 0])
def test_create_game_rejects_bad_difficulty(difficulty):
    with pytest.raises(TypeError):
        create_game(["Alice", "Bob"], 0, seed=1, difficulty=difficulty)
