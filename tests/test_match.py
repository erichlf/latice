import random

import pytest

from latice.ai import Difficulty, PlayerKind
from latice.clock import ChessClock, ChessPreset, TimedMode, TurnTimer
from latice.game import EndReason, Outcome
from latice.game_factory import SetupKind, create_game
from latice.match import MatchKind, MatchSeries
from latice.player import Player


def finish(series, winner=None):
    game = series.current_game
    if winner is None:
        game._outcome = Outcome(None, EndReason.FORCED_PASS)
    else:
        player = next(p for p in game.players if p.name == winner)
        game._outcome = Outcome(player, EndReason.IMMEDIATE_WIN)
    return series.advance()


def test_normal_series_ends_at_two_wins():
    series = MatchSeries(["Alice", "Bob"], 0, MatchKind.NORMAL, seed=42)

    assert series.kind is MatchKind.NORMAL
    assert series.wins_needed == 2
    assert series.current_game_number == 1
    assert series.series_over is False
    assert series.winner is None
    assert series.wins == {"Alice": 0, "Bob": 0}
    assert series.completed_outcomes == []

    assert finish(series, "Alice") is None
    assert series.current_game_number == 2
    assert series.series_over is False
    assert series.winner is None
    assert series.wins == {"Alice": 1, "Bob": 0}

    assert finish(series, "Alice") is None
    assert series.series_over is True
    assert series.winner == "Alice"
    assert series.wins == {"Alice": 2, "Bob": 0}
    assert series.current_game is None
    assert len(series.completed_outcomes) == 2

    with pytest.raises(ValueError):
        series.advance()
    assert series.current_game is None
    assert len(series.completed_outcomes) == 2
    assert series.current_game_number == 2
    assert series.winner == "Alice"
    assert series.wins == {"Alice": 2, "Bob": 0}


def test_championship_ends_at_three_wins():
    series = MatchSeries(["Alice", "Bob"], 1, MatchKind.CHAMPIONSHIP, seed=7)

    assert series.kind is MatchKind.CHAMPIONSHIP
    assert series.wins_needed == 3
    finish(series, "Alice")
    finish(series, "Alice")
    assert series.series_over is False
    assert series.winner is None
    assert series.wins == {"Alice": 2, "Bob": 0}
    assert series.current_game is not None
    assert series.current_game_number == 3

    finish(series, "Alice")
    assert series.series_over is True
    assert series.winner == "Alice"
    assert series.wins == {"Alice": 3, "Bob": 0}
    assert series.current_game is None
    assert series.current_game_number == 3
    assert len(series.completed_outcomes) == 3


def test_single_decisive_ends_after_one_game():
    series = MatchSeries(["Alice", "Bob"], 0, MatchKind.SINGLE, seed=3)

    assert series.wins_needed == 1
    finish(series, "Bob")

    assert series.series_over is True
    assert series.winner == "Bob"
    assert series.wins == {"Alice": 0, "Bob": 1}
    assert len(series.completed_outcomes) == 1
    assert series.current_game is None
    assert series.current_game_number == 1


def test_single_tie_ends_with_no_winner():
    series = MatchSeries(["Alice", "Bob"], 0, MatchKind.SINGLE, seed=3)

    finish(series, None)

    assert series.series_over is True
    assert series.winner is None
    assert series.wins == {"Alice": 0, "Bob": 0}
    assert series.current_game is None
    assert series.current_game_number == 1
    outcomes = series.completed_outcomes
    assert len(outcomes) == 1
    assert outcomes[0] == Outcome(None, EndReason.FORCED_PASS)

    with pytest.raises(ValueError):
        series.advance()


def test_normal_tie_adds_no_wins_and_replays():
    series = MatchSeries(["Alice", "Bob"], 0, MatchKind.NORMAL, seed=11)
    first_game = series.current_game

    finish(series, None)

    assert series.series_over is False
    assert series.winner is None
    assert series.wins == {"Alice": 0, "Bob": 0}
    assert series.current_game_number == 2
    assert series.current_game is not None
    assert series.current_game is not first_game
    outcomes = series.completed_outcomes
    assert len(outcomes) == 1
    assert outcomes[0] == Outcome(None, EndReason.FORCED_PASS)


@pytest.mark.parametrize(
    "reason",
    [
        EndReason.IMMEDIATE_WIN,
        EndReason.FORCED_PASS,
        EndReason.TIMEOUT,
        EndReason.RESIGN,
    ],
)
def test_any_outcome_with_winner_counts_as_win(reason):
    series = MatchSeries(["Alice", "Bob"], 0, MatchKind.NORMAL, seed=5)
    game = series.current_game
    outcome = Outcome(
        next(p for p in game.players if p.name == "Bob"),
        reason,
    )
    game._outcome = outcome

    series.advance()

    assert series.wins == {"Alice": 0, "Bob": 1}
    completed = series.completed_outcomes
    assert completed[0] is outcome


@pytest.mark.parametrize(
    ("names", "winner", "other"),
    [
        (["Alice", "Bob", "Carol"], "Carol", "Bob"),
        (["Alice", "Bob", "Carol", "Dana"], "Dana", "Bob"),
    ],
)
def test_wins_accumulate_by_player_name_in_multiplayer_series(names, winner, other):
    series = MatchSeries(names, 0, MatchKind.NORMAL, seed=19)

    finish(series, winner)
    finish(series, other)
    assert series.series_over is False
    assert series.wins == {name: int(name in (winner, other)) for name in names}

    finish(series, winner)

    assert series.series_over is True
    assert series.winner == winner
    assert series.wins == {
        name: 2 if name == winner else int(name == other) for name in names
    }
    assert len(series.completed_outcomes) == 3


@pytest.mark.parametrize("first_player_index", [0, 1, 2])
def test_normal_series_preserves_first_player_across_games(first_player_index):
    series = MatchSeries(
        ["Alice", "Bob", "Carol"], first_player_index, MatchKind.NORMAL, seed=9
    )

    assert series.current_game.current_player_index == first_player_index
    finish(series, None)
    assert series.current_game.current_player_index == first_player_index
    finish(series, "Alice")
    assert series.current_game.current_player_index == first_player_index
    finish(series, "Bob")
    assert series.current_game.current_player_index == first_player_index
    finish(series, "Alice")
    assert series.series_over is True
    assert series.current_game is None


@pytest.mark.parametrize("kind", [MatchKind.SINGLE, MatchKind.CHAMPIONSHIP])
def test_other_kinds_preserve_first_player(kind):
    series = MatchSeries(["Alice", "Bob"], 1, kind, seed=23)

    assert series.current_game.current_player_index == 1
    if kind is MatchKind.SINGLE:
        finish(series, "Bob")
        assert series.series_over is True
        assert series.current_game is None
        return

    finish(series, "Alice")
    assert series.current_game.current_player_index == 1
    finish(series, "Bob")
    assert series.current_game.current_player_index == 1
    finish(series, "Alice")
    assert series.current_game.current_player_index == 1
    finish(series, "Alice")
    assert series.series_over is True
    assert series.current_game is None


def occupied_count(board):
    return sum(
        1
        for row in range(9)
        for col in range(9)
        if board.tile_at((row, col)) is not None
    )


def test_resignation_counts_as_series_win_and_resigned_player_plays_next_game():
    series = MatchSeries(["Alice", "Bob"], 0, MatchKind.NORMAL, seed=5)
    game = series.current_game
    game.resign()
    assert game.outcome == Outcome(game.players[1], EndReason.RESIGN)

    series.advance()

    assert series.wins == {"Alice": 0, "Bob": 1}
    assert series.current_game is not game
    next_game = series.current_game
    assert [player.name for player in next_game.players] == ["Alice", "Bob"]
    assert all(player.resigned is False for player in next_game.players)


def test_replacement_game_is_fresh_and_uses_stored_names():
    names = [" Alice ", "Bob"]
    series = MatchSeries(names, 0, MatchKind.NORMAL, seed=13)
    first = series.current_game
    assert [player.name for player in first.players] == ["Alice", "Bob"]

    names[:] = ["Zoe", "Yan"]
    finish(series, "Alice")

    second = series.current_game
    assert second is not first
    assert second.board is not first.board
    assert all(
        second_player is not first_player
        for first_player, second_player in zip(first.players, second.players)
    )
    assert [player.name for player in second.players] == ["Alice", "Bob"]
    assert all(len(player.rack) == 5 for player in second.players)
    assert all(len(player.pool) == 37 for player in second.players)
    assert all(
        player.sunstones == 0 and player.halfstones == 0 for player in second.players
    )
    assert occupied_count(second.board) == 0
    assert second.is_opening_move


@pytest.mark.parametrize(
    ("setup", "board_tiles", "pools", "stones"),
    [
        (SetupKind.STANDARD, 0, [37, 37], (0, 0)),
        (SetupKind.TOURNAMENT, 0, [37, 37], (0, 0)),
        (SetupKind.KIDDIE, 0, [31, 31], (0, 0)),
        (SetupKind.FAST_START, 9, [33, 32], (1, 0)),
        (SetupKind.SPIKE, 21, [27, 26], (1, 1)),
        (SetupKind.ENDGAME, 33, [21, 20], (2, 0)),
    ],
)
def test_all_setups_apply_to_every_game(setup, board_tiles, pools, stones):
    series = MatchSeries(
        ["Alice", "Bob"], 0, MatchKind.NORMAL, seed=17, setup=setup
    )

    def check(game):
        assert occupied_count(game.board) == board_tiles
        assert [len(player.rack) for player in game.players] == [5, 5]
        assert [len(player.pool) for player in game.players] == pools
        assert [
            (player.sunstones, player.halfstones) for player in game.players
        ] == [stones, stones]
        assert game.current_player_index == 0

    first = series.current_game
    check(first)

    finish(series, "Alice")
    second = series.current_game
    check(second)
    assert second.board is not first.board


def board_snapshot(board):
    return tuple(
        board.tile_at((row, col))
        for row in range(9)
        for col in range(9)
    )


def deal_snapshot(game):
    return (
        board_snapshot(game.board),
        tuple(
            (
                player.name,
                tuple(player.rack),
                tuple(player.pool),
                player.sunstones,
                player.halfstones,
            )
            for player in game.players
        ),
    )


def test_same_seed_deals_identical_sequence_of_games():
    names = ["Alice", "Bob", "Carol"]
    first = MatchSeries(
        names, 1, MatchKind.CHAMPIONSHIP, seed=77, setup=SetupKind.SPIKE
    )
    second = MatchSeries(
        names, 1, MatchKind.CHAMPIONSHIP, seed=77, setup=SetupKind.SPIKE
    )

    deals = []
    for _ in range(3):
        assert deal_snapshot(first.current_game) == deal_snapshot(second.current_game)
        deals.append(deal_snapshot(first.current_game))
        finish(first, "Alice")
        finish(second, "Alice")

    assert deals[0] != deals[1]
    assert deals[1] != deals[2]


def test_derived_seeds_drawn_as_64_bit_ints_from_master_rng():
    rng = random.Random(31)
    names = ["Alice", "Bob"]
    expected_first = create_game(names, 0, rng.getrandbits(64))
    expected_second = create_game(names, 0, rng.getrandbits(64))
    series = MatchSeries(names, 0, MatchKind.NORMAL, seed=31)

    assert deal_snapshot(series.current_game) == deal_snapshot(expected_first)
    finish(series, "Alice")
    assert deal_snapshot(series.current_game) == deal_snapshot(expected_second)


def test_advance_before_outcome_raises_without_state_change():
    series = MatchSeries(["Alice", "Bob"], 0, MatchKind.NORMAL, seed=4)
    game = series.current_game

    with pytest.raises(ValueError):
        series.advance()

    assert series.current_game is game
    assert game.outcome is None
    assert series.completed_outcomes == []
    assert series.wins == {"Alice": 0, "Bob": 0}
    assert series.current_game_number == 1
    assert series.series_over is False
    assert series.winner is None


def test_advance_with_unknown_winner_raises_without_state_change():
    series = MatchSeries(["Alice", "Bob"], 0, MatchKind.NORMAL, seed=4)
    game = series.current_game
    game._outcome = Outcome(Player("Zoe"), EndReason.IMMEDIATE_WIN)

    with pytest.raises(ValueError):
        series.advance()

    assert series.current_game is game
    assert series.completed_outcomes == []
    assert series.wins == {"Alice": 0, "Bob": 0}
    assert series.current_game_number == 1
    assert series.series_over is False
    assert series.winner is None


def test_kind_must_be_matchkind():
    for kind in ["NORMAL", None, 0, "single", object()]:
        with pytest.raises(TypeError):
            MatchSeries(["Alice", "Bob"], 0, kind, seed=1)

    with pytest.raises(TypeError):
        MatchSeries(["Alice", "Bob"], 0)


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"names": "Alice"}, TypeError),
        ({"names": None}, TypeError),
        ({"names": ["Alice"]}, ValueError),
        ({"names": [f"Player {i}" for i in range(5)]}, ValueError),
        ({"names": ["Alice", ""]}, ValueError),
        ({"names": ["Alice", " Alice "]}, ValueError),
        ({"names": ["Alice", 42]}, TypeError),
        ({"first_player_index": True}, TypeError),
        ({"first_player_index": 1.0}, TypeError),
        ({"first_player_index": "0"}, TypeError),
        ({"first_player_index": -1}, ValueError),
        ({"first_player_index": 2}, ValueError),
        ({"setup": "STANDARD"}, TypeError),
        ({"setup": None}, TypeError),
        ({"setup": 0}, TypeError),
    ],
)
def test_invalid_arguments_raise_same_errors_as_create_game(kwargs, error):
    arguments = {
        "names": ["Alice", "Bob"],
        "first_player_index": 0,
        "kind": MatchKind.NORMAL,
        "seed": 1,
    }
    arguments.update(kwargs)

    with pytest.raises(error):
        MatchSeries(**arguments)


def test_returned_wins_and_completed_outcomes_are_copies():
    series = MatchSeries(["Alice", "Bob"], 0, MatchKind.NORMAL, seed=6)
    assert list(series.wins) == ["Alice", "Bob"]

    wins = series.wins
    wins["Alice"] = 99
    wins["Zoe"] = 5
    del wins["Bob"]
    assert series.wins == {"Alice": 0, "Bob": 0}
    assert series.wins is not series.wins
    assert series.wins is not wins

    finish(series, "Alice")
    assert series.wins == {"Alice": 1, "Bob": 0}

    outcomes = series.completed_outcomes
    assert len(outcomes) == 1
    outcomes.clear()
    assert len(series.completed_outcomes) == 1
    assert series.completed_outcomes is not series.completed_outcomes
    assert series.completed_outcomes is not outcomes


def test_match_default_timed_mode_has_no_clock():
    series = MatchSeries(["Alice", "Bob"], 0, MatchKind.NORMAL, seed=1)
    assert series.current_game.clock is None
    finish(series, "Alice")
    assert series.current_game.clock is None


def test_match_turn_timer_gives_fresh_clock_per_game():
    series = MatchSeries(
        ["Alice", "Bob"],
        0,
        MatchKind.NORMAL,
        seed=1,
        timed=TimedMode.TURN_TIMER,
    )
    first_clock = series.current_game.clock
    assert isinstance(first_clock, TurnTimer)
    finish(series, "Alice")
    second_clock = series.current_game.clock
    assert isinstance(second_clock, TurnTimer)
    assert second_clock is not first_clock
    finish(series, "Bob")
    third_clock = series.current_game.clock
    assert isinstance(third_clock, TurnTimer)
    assert third_clock not in (first_clock, second_clock)


@pytest.mark.parametrize(
    ("timed", "preset"),
    [
        (TimedMode.REGULATION, ChessPreset.REGULATION),
        (TimedMode.BLITZ, ChessPreset.BLITZ),
        (TimedMode.BULLET, ChessPreset.BULLET),
    ],
)
def test_match_chess_clock_gives_fresh_preset_clock_per_game(timed, preset):
    series = MatchSeries(
        ["Alice", "Bob"],
        0,
        MatchKind.NORMAL,
        seed=1,
        timed=timed,
    )
    clocks = [series.current_game.clock]
    finish(series, "Alice")
    clocks.append(series.current_game.clock)
    assert len({id(clock) for clock in clocks}) == 2
    for clock in clocks:
        assert isinstance(clock, ChessClock)
        assert clock.preset is preset


@pytest.mark.parametrize(
    "timed", [TimedMode.REGULATION, TimedMode.BLITZ, TimedMode.BULLET]
)
@pytest.mark.parametrize("player_count", [3, 4])
def test_match_rejects_chess_clock_outside_two_players(timed, player_count):
    names = [f"Player {i}" for i in range(player_count)]
    with pytest.raises(
        ValueError, match="chess clock requires exactly two players"
    ):
        MatchSeries(names, 0, MatchKind.NORMAL, seed=1, timed=timed)


@pytest.mark.parametrize("timed", ["NONE", None, 0, object()])
def test_match_rejects_non_timed_mode(timed):
    with pytest.raises(TypeError):
        MatchSeries(["Alice", "Bob"], 0, MatchKind.NORMAL, seed=1, timed=timed)


def test_match_series_defaults_to_all_human_normal():
    series = MatchSeries(["Alice", "Bob"], 0, MatchKind.NORMAL, seed=1)

    assert series.current_game.difficulty is Difficulty.NORMAL
    assert [player.kind for player in series.current_game.players] == [
        PlayerKind.HUMAN,
        PlayerKind.HUMAN,
    ]


def test_match_series_passes_kinds_and_difficulty_to_every_game():
    kinds = [PlayerKind.COMPUTER, PlayerKind.HUMAN, PlayerKind.COMPUTER]
    series = MatchSeries(
        ["Computer 1", "Alice", "Computer 2"],
        0,
        MatchKind.NORMAL,
        seed=5,
        kinds=kinds,
        difficulty=Difficulty.HARD,
    )
    for game_number in range(2):
        game = series.current_game
        assert game.difficulty is Difficulty.HARD
        assert [player.kind for player in game.players] == kinds
        finish(series, "Alice")
        if game_number == 0:
            assert series.current_game is not None
