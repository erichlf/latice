import random
from collections import Counter
from dataclasses import FrozenInstanceError, fields

import pytest

from latice.ai import PlayerKind
from latice.board import Board
from latice.clock import ChessClock, ChessPreset, TurnTimer
from latice.game import EndReason, Game, Outcome, Payment
from latice.player import Player
from latice.scoring import Award, ScoringMode
from latice.tiles import WIND_TILE, Color, Shape, Tile

RED_BIRD = Tile(Color.RED, Shape.BIRD)
RED_TURTLE = Tile(Color.RED, Shape.TURTLE)
NAVY_BIRD = Tile(Color.NAVY, Shape.BIRD)
NAVY_TURTLE = Tile(Color.NAVY, Shape.TURTLE)
YELLOW_BIRD = Tile(Color.YELLOW, Shape.BIRD)
YELLOW_TURTLE = Tile(Color.YELLOW, Shape.TURTLE)
PURPLE_BIRD = Tile(Color.PURPLE, Shape.BIRD)
PURPLE_TURTLE = Tile(Color.PURPLE, Shape.TURTLE)
TEAL_BIRD = Tile(Color.TEAL, Shape.BIRD)
TEAL_TURTLE = Tile(Color.TEAL, Shape.TURTLE)
GREEN_BIRD = Tile(Color.GREEN, Shape.BIRD)
GREEN_TURTLE = Tile(Color.GREEN, Shape.TURTLE)


class FixedShuffleRandom(random.Random):
    def __init__(self):
        super().__init__(0)
        self.calls = 0

    def shuffle(self, x):
        self.calls += 1


class MutatingRaisingRandom(random.Random):
    def __init__(self):
        super().__init__(0)
        self.calls = 0

    def shuffle(self, x):
        self.calls += 1
        x.reverse()
        x.append(WIND_TILE)
        raise RuntimeError("rng failed")


def make_players(*names):
    return [Player(name) for name in (names or ("Alice", "Bob"))]


def snapshot(game):
    board = tuple(
        game.board.tile_at((row, col)) for row in range(9) for col in range(9)
    )
    players = tuple(
        (list(player.rack), list(player.pool), player.sunstones, player.halfstones)
        for player in game.players
    )
    return (
        board,
        players,
        game.current_player_index,
        game.outcome,
        game.is_opening_move,
        game._free_moves,
        game._turn_placements,
        game.wind_discard_pile,
    )


class FakeTimeSource:
    def __init__(self, value=0.0):
        self.value = value

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


def test_outcome_and_enums_shape():
    assert [member.name for member in EndReason] == [
        "IMMEDIATE_WIN",
        "FORCED_PASS",
        "TIMEOUT",
        "RESIGN",
    ]
    assert [member.name for member in Payment] == ["SUNSTONE", "HALFSTONES"]
    assert [field.name for field in fields(Outcome)] == ["winner", "reason"]
    alice = Player("Alice")
    outcome = Outcome(alice, EndReason.IMMEDIATE_WIN)
    assert outcome.winner is alice
    assert outcome.reason is EndReason.IMMEDIATE_WIN
    assert Outcome(None, EndReason.FORCED_PASS).winner is None
    with pytest.raises(FrozenInstanceError):
        outcome.winner = None


@pytest.mark.parametrize("winner", ["Alice", 42, object()])
def test_outcome_non_player_winner_raises_type_error(winner):
    with pytest.raises(TypeError):
        Outcome(winner, EndReason.FORCED_PASS)


@pytest.mark.parametrize("reason", ["IMMEDIATE_WIN", None, 42])
def test_outcome_non_end_reason_raises_type_error(reason):
    with pytest.raises(TypeError):
        Outcome(None, reason)


def test_outcome_immediate_win_without_winner_raises_value_error():
    with pytest.raises(ValueError):
        Outcome(None, EndReason.IMMEDIATE_WIN)


def test_outcome_timeout_without_winner_raises_value_error():
    with pytest.raises(ValueError):
        Outcome(None, EndReason.TIMEOUT)


def test_outcome_resign_allows_winner_or_tie():
    alice = Player("Alice")
    assert Outcome(alice, EndReason.RESIGN).winner is alice
    assert Outcome(None, EndReason.RESIGN).winner is None


@pytest.mark.parametrize("board", [None, "board", 42, object()])
def test_game_rejects_non_board(board):
    with pytest.raises(TypeError):
        Game(board, make_players(), 0)


@pytest.mark.parametrize("players", [None, tuple(make_players()), "players", 42])
def test_game_rejects_non_list_players(players):
    with pytest.raises(TypeError):
        Game(Board(), players, 0)


@pytest.mark.parametrize("players", [[], [Player("Alice")], [Player(str(i)) for i in range(5)]])
def test_game_rejects_bad_player_count(players):
    with pytest.raises(ValueError):
        Game(Board(), players, 0)


@pytest.mark.parametrize("entry", ["Alice", None, 42])
def test_game_rejects_non_player_entry(entry):
    with pytest.raises(TypeError):
        Game(Board(), [Player("Alice"), entry], 0)


def test_game_rejects_duplicate_player_object():
    alice = Player("Alice")
    with pytest.raises(ValueError):
        Game(Board(), [alice, alice], 0)


def test_game_accepts_distinct_equal_players():
    game = Game(Board(), [Player("Alice"), Player("Alice")], 0)
    assert len(game.players) == 2


@pytest.mark.parametrize("index", [True, False, 1.0, "0", None])
def test_game_rejects_non_int_or_bool_first_player_index(index):
    with pytest.raises(TypeError):
        Game(Board(), make_players(), index)


@pytest.mark.parametrize("index", [-1, 2, 5])
def test_game_rejects_out_of_range_first_player_index(index):
    with pytest.raises(ValueError):
        Game(Board(), make_players(), index)


def test_game_exposes_shared_and_copied_state():
    board = Board()
    players = make_players()
    game = Game(board, players, 1)
    assert game.board is board
    exposed = game.players
    assert exposed == players
    assert exposed is not players
    assert exposed is not game.players
    assert exposed[0] is players[0]
    assert exposed[1] is players[1]
    assert game.current_player is players[1]
    assert game.current_player_index == 1
    assert game.outcome is None
    assert game.game_over is False
    assert game.is_opening_move is True
    board.seed((4, 5), RED_BIRD)
    assert game.is_opening_move is False


def test_game_allows_non_empty_board_and_arbitrary_player_contents():
    board = Board()
    board.seed((4, 5), RED_BIRD)
    game = Game(board, [Player("Alice", [NAVY_TURTLE], [RED_BIRD], 3, 2), Player("Bob")], 0)
    assert game.board is board
    assert game.is_opening_move is False


def test_game_accepts_three_arguments_without_rng():
    game = Game(Board(), make_players(), 0)
    assert game.current_player_index == 0


@pytest.mark.parametrize("rng", [0, "seed", object(), True, random])
def test_game_rejects_non_random_rng(rng):
    with pytest.raises(TypeError):
        Game(Board(), make_players(), 0, rng)


def test_game_accepts_random_rng():
    game = Game(Board(), make_players(), 0, random.Random(7))
    assert game.current_player_index == 0


def test_opening_placement_goes_on_moon_and_awards_nothing():
    game = Game(Board(), [Player("Alice", [RED_BIRD], [RED_BIRD, NAVY_TURTLE]), Player("Bob")], 0)
    award = game.place_tile(0, (4, 4))
    assert award == Award(0, 0)
    assert game.board.tile_at((4, 4)) is RED_BIRD
    assert game.players[0].rack == [NAVY_TURTLE]
    assert game.is_opening_move is False
    assert game.players[0].sunstones == 0
    assert game.players[0].halfstones == 0


def test_opening_off_moon_and_wind_placements_fail_unchanged():
    board = Board()
    players = [Player("Alice", [RED_BIRD], [RED_BIRD, WIND_TILE]), Player("Bob")]
    game = Game(board, players, 0)
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (4, 5))
    assert snapshot(game) == before
    with pytest.raises(ValueError):
        game.place_tile(1, (4, 4))
    assert snapshot(game) == before


def test_rack_index_placement_moves_tile_credits_award_and_returns_it():
    board = Board()
    board.seed((0, 1), RED_BIRD)
    board.seed((1, 0), RED_TURTLE)
    game = Game(
        board,
        [
            Player("Alice", [NAVY_BIRD], [NAVY_TURTLE, RED_BIRD, WIND_TILE]),
            Player("Bob"),
        ],
        0,
    )
    award = game.place_tile(1, (1, 1))
    assert award == Award(1, 1)
    assert game.board.tile_at((1, 1)) is RED_BIRD
    assert game.current_player.rack == [NAVY_TURTLE, WIND_TILE]
    assert game.current_player.sunstones == 1
    assert game.current_player.halfstones == 1


@pytest.mark.parametrize("index", [True, False, 1.0, "0", None])
def test_place_tile_rejects_non_int_or_bool_index(index):
    game = Game(Board(), [Player("Alice", rack=[RED_BIRD]), Player("Bob")], 0)
    before = snapshot(game)
    with pytest.raises(TypeError):
        game.place_tile(index, (4, 4))
    assert snapshot(game) == before


@pytest.mark.parametrize("index", [-1, 2, 10])
def test_place_tile_rejects_out_of_range_index(index):
    game = Game(Board(), [Player("Alice", rack=[RED_BIRD]), Player("Bob")], 0)
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(index, (4, 4))
    assert snapshot(game) == before


@pytest.mark.parametrize(
    "pos", [None, (1,), (1, 2, 3), [1, 2], (1, "2"), (True, 0), (1.0, 2)]
)
def test_place_tile_rejects_malformed_pos(pos):
    game = Game(Board(), [Player("Alice", rack=[RED_BIRD]), Player("Bob")], 0)
    before = snapshot(game)
    with pytest.raises(TypeError):
        game.place_tile(0, pos)
    assert snapshot(game) == before


@pytest.mark.parametrize("payment", ["sunstone", 1, object()])
def test_place_tile_rejects_bad_payment_type(payment):
    game = Game(Board(), [Player("Alice", rack=[RED_BIRD]), Player("Bob")], 0)
    before = snapshot(game)
    with pytest.raises(TypeError):
        game.place_tile(0, (4, 4), payment=payment)
    assert snapshot(game) == before


def test_place_tile_rejects_occupied_square_unchanged():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    game = Game(
        board, [Player("Alice", rack=[NAVY_TURTLE]), Player("Bob")], 0
    )
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (4, 4))
    assert snapshot(game) == before


def test_place_tile_rejects_unmatched_neighbor_unchanged():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    game = Game(
        board, [Player("Alice", rack=[NAVY_TURTLE]), Player("Bob")], 0
    )
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (4, 5))
    assert snapshot(game) == before


@pytest.mark.parametrize("pos", [(-1, 0), (0, -1), (9, 0), (0, 9)])
def test_place_tile_rejects_out_of_bounds_unchanged(pos):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    game = Game(
        board, [Player("Alice", rack=[RED_BIRD]), Player("Bob")], 0
    )
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, pos)
    assert snapshot(game) == before


def test_place_tile_rejects_wind_tile_unchanged():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    game = Game(
        board, [Player("Alice", rack=[WIND_TILE]), Player("Bob")], 0
    )
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (4, 5))
    assert snapshot(game) == before


def _extra_placement_game(sunstones=2, halfstones=2):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[WIND_TILE],
        rack=[RED_TURTLE, NAVY_BIRD, RED_BIRD],
        sunstones=sunstones,
        halfstones=halfstones,
    )
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    return game


def test_extra_placement_sunstone_deducts_one():
    game = _extra_placement_game(sunstones=2, halfstones=3)
    assert game.place_tile(0, (3, 4), payment=Payment.SUNSTONE) == Award(0, 0)
    assert game.board.tile_at((3, 4)) is NAVY_BIRD
    assert game.current_player.rack == [RED_BIRD]
    assert game.current_player.sunstones == 1
    assert game.current_player.halfstones == 3


def test_extra_placement_halfstones_deduct_two():
    game = _extra_placement_game(sunstones=2, halfstones=3)
    assert game.place_tile(0, (3, 4), payment=Payment.HALFSTONES) == Award(0, 0)
    assert game.board.tile_at((3, 4)) is NAVY_BIRD
    assert game.current_player.rack == [RED_BIRD]
    assert game.current_player.sunstones == 2
    assert game.current_player.halfstones == 1


def test_third_placement_pays_again():
    game = _extra_placement_game(sunstones=2, halfstones=2)
    assert game.place_tile(0, (3, 4), payment=Payment.SUNSTONE) == Award(0, 0)
    assert game.board.tile_at((3, 4)) is NAVY_BIRD
    assert game.current_player.rack == [RED_BIRD]
    assert game.place_tile(0, (4, 6), payment=Payment.SUNSTONE) == Award(0, 0)
    assert game.board.tile_at((4, 6)) is RED_BIRD
    assert game.current_player.rack == []
    assert game.current_player.sunstones == 0


def test_extra_placement_missing_payment_raises_and_keeps_slot_open():
    game = _extra_placement_game(sunstones=2, halfstones=2)
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (3, 4))
    assert snapshot(game) == before
    assert game.place_tile(0, (3, 4), payment=Payment.SUNSTONE) == Award(0, 0)
    assert game.board.tile_at((3, 4)) is NAVY_BIRD
    assert game.current_player.rack == [RED_BIRD]
    assert game.current_player.sunstones == 1


def test_extra_placement_insufficient_halfstones_fails_without_deduction():
    game = _extra_placement_game(sunstones=1, halfstones=0)
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (3, 4), payment=Payment.HALFSTONES)
    assert snapshot(game) == before
    assert game.place_tile(0, (3, 4), payment=Payment.SUNSTONE) == Award(0, 0)
    assert game.board.tile_at((3, 4)) is NAVY_BIRD
    assert game.current_player.rack == [RED_BIRD]
    assert game.current_player.sunstones == 0


def test_extra_placement_insufficient_sunstone_fails_without_deduction():
    game = _extra_placement_game(sunstones=0, halfstones=2)
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (3, 4), payment=Payment.SUNSTONE)
    assert snapshot(game) == before
    assert game.place_tile(0, (3, 4), payment=Payment.HALFSTONES) == Award(0, 0)
    assert game.board.tile_at((3, 4)) is NAVY_BIRD
    assert game.current_player.rack == [RED_BIRD]
    assert game.current_player.halfstones == 0


def test_failed_illegal_extra_placement_leaves_slot_open():
    game = _extra_placement_game(sunstones=2, halfstones=2)
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(1, (4, 5), payment=Payment.SUNSTONE)
    assert snapshot(game) == before
    assert game.place_tile(1, (4, 6), payment=Payment.SUNSTONE) == Award(0, 0)
    assert game.board.tile_at((4, 6)) is RED_BIRD
    assert game.current_player.rack == [NAVY_BIRD]
    assert game.current_player.sunstones == 1


@pytest.mark.parametrize("payment", [Payment.SUNSTONE, Payment.HALFSTONES])
def test_payment_on_first_placement_deducts_nothing(payment):
    game = Game(
        Board(),
        [
            Player(
                "Alice",
                pool=[NAVY_TURTLE],
                rack=[RED_BIRD],
                sunstones=2,
                halfstones=2,
            ),
            Player("Bob"),
        ],
        0,
    )
    assert game.place_tile(0, (4, 4), payment=payment) == Award(0, 0)
    assert game.board.tile_at((4, 4)) is RED_BIRD
    assert game.current_player.rack == []
    assert game.current_player.sunstones == 2
    assert game.current_player.halfstones == 2


def test_first_placement_award_can_fund_later_placement():
    board = Board()
    board.seed((1, 0), RED_BIRD)
    alice = Player("Alice", pool=[WIND_TILE], rack=[RED_TURTLE, RED_BIRD])
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.place_tile(0, (1, 1)) == Award(1, 0)
    assert game.current_player.sunstones == 1
    assert game.place_tile(0, (0, 1), payment=Payment.SUNSTONE) == Award(0, 0)
    assert game.board.tile_at((0, 1)) is RED_BIRD
    assert game.current_player.rack == []
    assert game.current_player.sunstones == 0


def test_extra_placement_award_cannot_fund_its_own_payment():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    board.seed((2, 5), NAVY_BIRD)
    board.seed((3, 4), RED_TURTLE)
    alice = Player("Alice", pool=[WIND_TILE], rack=[RED_TURTLE, RED_BIRD])
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    assert game.current_player.sunstones == 0
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (3, 5), payment=Payment.SUNSTONE)
    assert snapshot(game) == before


def test_immediate_win_when_pool_and_rack_become_empty():
    alice = Player("Alice", pool=[], rack=[RED_BIRD])
    game = Game(Board(), [alice, Player("Bob")], 0)
    game.place_tile(0, (4, 4))
    assert game.outcome == Outcome(alice, EndReason.IMMEDIATE_WIN)
    assert game.game_over is True
    assert game.current_player is alice
    assert game.current_player_index == 0
    with pytest.raises(ValueError):
        game.place_tile(0, (4, 4))


@pytest.mark.parametrize("player", ["Alice", None, 42])
def test_has_legal_action_rejects_non_player(player):
    game = Game(Board(), make_players(), 0)
    with pytest.raises(TypeError):
        game.has_legal_action(player)


def test_has_legal_action_rejects_player_outside_roster_by_identity():
    alice = Player("Alice")
    game = Game(Board(), [alice, Player("Bob")], 0)
    with pytest.raises(ValueError):
        game.has_legal_action(Player("Alice"))
    with pytest.raises(ValueError):
        game.has_legal_action(Player("Bob"))


def test_has_legal_action_empty_rack_with_pool_only_is_false():
    alice = Player("Alice", pool=[WIND_TILE], rack=[])
    game = Game(Board(), [alice, Player("Bob")], 0)
    assert game.has_legal_action(alice) is False


def test_has_legal_action_wind_only_rack_with_pool_is_true():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[WIND_TILE], rack=[WIND_TILE])
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.has_legal_action(alice) is True


def test_has_legal_action_placement_is_true():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[RED_TURTLE])
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.has_legal_action(alice) is True


def test_has_legal_action_wind_only_with_empty_pool_and_legal_shift_is_true():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[WIND_TILE])
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.board.can_shift((4, 4), (4, 5)) is True
    assert game.has_legal_action(alice) is True


def test_has_legal_action_wind_play_counts_for_non_current_player_without_stones_or_pool():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    bob = Player("Bob", pool=[], rack=[WIND_TILE], sunstones=0, halfstones=0)
    game = Game(board, [Player("Alice"), bob], 0)
    assert game.current_player is not bob
    assert game.has_legal_action(bob) is True


def test_has_legal_action_wind_tile_with_no_legal_shift_is_false():
    board = Board()
    board.seed((4, 4), WIND_TILE)
    alice = Player("Alice", rack=[WIND_TILE])
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.has_legal_action(alice) is False


def test_has_legal_action_wind_without_legal_shift_on_full_board_is_false():
    board = Board()
    for row in range(9):
        for col in range(9):
            board.seed((row, col), RED_BIRD)
    alice = Player("Alice", rack=[WIND_TILE])
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.has_legal_action(alice) is False


def test_has_legal_action_buy_back_with_legal_shift_is_true():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[NAVY_TURTLE], rack=[WIND_TILE, RED_TURTLE])
    bob = Player("Bob", pool=[], rack=[], sunstones=5)
    game = Game(board, [alice, bob], 0)
    game.play_wind_tile(0, (4, 4), (4, 5))
    game.end_turn()
    assert game.current_player is bob
    assert bob.rack == [] and bob.pool == []
    assert game.wind_discard_pile == [WIND_TILE]
    assert game.can_buy_back_wind() is True
    assert game.has_legal_action(bob) is True


def test_has_legal_action_exchange_only_is_true():
    alice = Player("Alice", pool=[WIND_TILE, WIND_TILE], rack=[WIND_TILE] * 4)
    game = Game(Board(), [alice, Player("Bob")], 0)
    assert game.has_legal_action(alice) is True


def test_has_legal_action_empty_rack_with_placeable_pool_tile_is_true_and_unchanged():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[NAVY_TURTLE, RED_TURTLE], rack=[])
    game = Game(board, [alice, Player("Bob")], 0)
    before = snapshot(game)
    assert game.has_legal_action(alice) is True
    assert alice.rack == []
    assert alice.pool == [NAVY_TURTLE, RED_TURTLE]
    assert snapshot(game) == before


def test_has_legal_action_buy_back_without_legal_shift_is_false():
    board = Board()
    for row in range(9):
        for col in range(9):
            if (row, col) not in ((0, 0), (0, 1)):
                board.seed((row, col), RED_BIRD)
    board.seed((0, 0), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE],
        rack=[WIND_TILE, RED_TURTLE],
        sunstones=3,
    )
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.play_wind_tile(0, (0, 0), (0, 1)) is None
    game.place_tile(0, (0, 0))
    assert game.board.tile_at((0, 0)) is RED_TURTLE
    assert game.wind_discard_pile == [WIND_TILE]
    assert game.can_buy_back_wind() is True
    assert game.has_legal_action(alice) is False


def test_has_legal_action_buy_back_with_insufficient_sunstones_is_false():
    game = _wind_played_game(sunstones=2)
    alice = game.current_player
    assert game.wind_discard_pile == [WIND_TILE]
    assert alice.sunstones == 2
    assert game.has_legal_action(alice) is False


def test_has_legal_action_without_discard_is_false():
    alice = Player("Alice", pool=[], rack=[], sunstones=5)
    game = Game(Board(), [alice, Player("Bob")], 0)
    assert game.wind_discard_pile == []
    assert game.has_legal_action(alice) is False


def test_has_legal_action_buy_back_with_full_rack_is_false():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE],
        rack=[WIND_TILE, NAVY_TURTLE, NAVY_TURTLE, NAVY_TURTLE, NAVY_TURTLE],
        sunstones=5,
    )
    bob = Player("Bob", pool=[WIND_TILE], rack=[RED_BIRD])
    game = Game(board, [alice, bob], 0)
    assert game.play_wind_tile(0, (4, 4), (4, 5)) is None
    game.end_turn()
    assert game.current_player is bob
    assert alice.rack == [NAVY_TURTLE] * 5
    assert alice.pool == []
    assert alice.sunstones == 3
    assert game.wind_discard_pile == [WIND_TILE]
    assert game.has_legal_action(alice) is False


def test_end_turn_does_not_force_pass_while_other_passes_after_simulated_refill():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_TURTLE])
    bob = Player("Bob", pool=[RED_TURTLE], rack=[])
    game = Game(board, [alice, bob], 0)
    assert game.has_legal_action(alice) is False
    assert game.has_legal_action(bob) is True
    bob_before = (list(bob.rack), list(bob.pool))
    assert game.end_turn() is None
    assert game.outcome is None
    assert game.current_player is bob
    assert (bob.rack, bob.pool) == bob_before
    assert alice.rack == [NAVY_TURTLE]
    assert alice.pool == []


def test_has_legal_action_shifts_do_not_count():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_TURTLE])
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.board.can_shift((4, 4), (4, 5)) is True
    assert game.has_legal_action(alice) is False


def test_has_legal_action_opening_board():
    alice = Player("Alice", rack=[RED_BIRD])
    game = Game(Board(), [alice, Player("Bob")], 0)
    assert game.has_legal_action(alice) is True
    wind_only = Player("Carol", rack=[WIND_TILE])
    wind_game = Game(Board(), [wind_only, Player("Bob")], 0)
    assert wind_game.has_legal_action(wind_only) is False


@pytest.mark.parametrize("action", ["end_turn", "pass_turn"])
def test_turn_end_refills_from_pool_end(action):
    board = Board()
    alice = Player("Alice", pool=[RED_BIRD, NAVY_TURTLE], rack=[RED_TURTLE])
    bob = Player("Bob", pool=[WIND_TILE], rack=[])
    game = Game(board, [alice, bob], 0)
    assert getattr(game, action)() is None
    assert alice.rack == [RED_TURTLE, NAVY_TURTLE, RED_BIRD]
    assert alice.pool == []
    assert game.current_player is bob


@pytest.mark.parametrize("action", ["end_turn", "pass_turn"])
def test_turn_end_refill_with_full_pool_caps_at_five(action):
    rack = [RED_BIRD, NAVY_BIRD, RED_TURTLE, NAVY_TURTLE, WIND_TILE]
    pool = [RED_BIRD, NAVY_BIRD, RED_TURTLE, NAVY_TURTLE, WIND_TILE]
    alice = Player("Alice", pool=list(pool), rack=list(rack))
    bob = Player("Bob", pool=[WIND_TILE], rack=[])
    game = Game(Board(), [alice, bob], 0)
    getattr(game, action)()
    assert len(alice.rack) == 5
    assert alice.pool == pool
    assert game.current_player is bob


@pytest.mark.parametrize("action", ["end_turn", "pass_turn"])
def test_turn_end_refill_short_pool(action):
    alice = Player("Alice", pool=[RED_BIRD, NAVY_TURTLE], rack=[RED_TURTLE])
    bob = Player("Bob", pool=[WIND_TILE], rack=[])
    game = Game(Board(), [alice, bob], 0)
    getattr(game, action)()
    assert alice.rack == [RED_TURTLE, NAVY_TURTLE, RED_BIRD]
    assert alice.pool == []


@pytest.mark.parametrize("action", ["end_turn", "pass_turn"])
def test_turn_end_refill_empty_pool_leaves_rack(action):
    alice = Player("Alice", pool=[], rack=[RED_TURTLE, WIND_TILE])
    bob = Player("Bob", pool=[WIND_TILE], rack=[])
    game = Game(Board(), [alice, bob], 0)
    getattr(game, action)()
    assert alice.rack == [RED_TURTLE, WIND_TILE]
    assert alice.pool == []
    assert game.current_player is bob


def test_rotation_wraps_from_last_player_to_first():
    players = [
        Player("Alice", pool=[RED_BIRD], rack=[RED_BIRD]),
        Player("Bob", pool=[RED_BIRD], rack=[RED_BIRD]),
        Player("Carol", pool=[RED_BIRD], rack=[RED_BIRD]),
    ]
    game = Game(Board(), players, 2)
    assert game.end_turn() is None
    assert game.current_player is players[0]
    assert game.current_player_index == 0


def test_next_player_gets_free_first_placement_after_rotation():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[WIND_TILE], rack=[RED_TURTLE, RED_BIRD])
    bob = Player("Bob", pool=[WIND_TILE], rack=[RED_TURTLE, RED_BIRD])
    game = Game(board, [alice, bob], 0)
    game.place_tile(0, (4, 5))
    game.end_turn()
    assert game.current_player is bob
    game.place_tile(0, (4, 6))
    game.end_turn()
    assert game.current_player is alice
    assert game.place_tile(0, (4, 7)) == Award(0, 0)
    assert alice.sunstones == 0


def test_opening_pass_makes_next_player_face_empty_board_rule():
    board = Board()
    alice = Player("Alice", pool=[NAVY_TURTLE], rack=[RED_BIRD])
    bob = Player("Bob", pool=[RED_BIRD], rack=[NAVY_TURTLE, WIND_TILE])
    game = Game(board, [alice, bob], 0)
    game.pass_turn()
    assert game.current_player is bob
    assert game.is_opening_move is True
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (4, 5))
    assert snapshot(game) == before
    with pytest.raises(ValueError):
        game.place_tile(1, (4, 4))
    assert snapshot(game) == before
    game.place_tile(0, (4, 4))
    assert game.board.tile_at((4, 4)) is NAVY_TURTLE


def test_voluntary_turn_end_before_and_after_placement_with_legal_moves():
    board = Board()
    alice = Player("Alice", pool=[WIND_TILE], rack=[RED_BIRD])
    bob = Player("Bob", pool=[WIND_TILE], rack=[NAVY_TURTLE])
    game = Game(board, [alice, bob], 0)
    game.pass_turn()
    assert game.current_player is bob
    assert game.outcome is None
    board.seed((4, 4), RED_BIRD)
    game.end_turn()
    assert game.current_player is alice
    assert game.outcome is None
    assert game.has_legal_action(alice) is True
    game.end_turn()
    assert game.outcome is None
    assert game.current_player is bob


def test_resign_two_player_ends_at_once_with_opponent_win():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[NAVY_BIRD], rack=[RED_BIRD, NAVY_TURTLE])
    bob = Player("Bob")
    game = Game(board, [alice, bob], 0)
    game.place_tile(0, (4, 5))
    assert game.can_undo is True

    game.resign()

    assert alice.resigned is True
    assert game.outcome == Outcome(bob, EndReason.RESIGN)
    assert game.game_over is True
    assert game.board.tile_at((4, 5)) is RED_BIRD
    assert game.can_undo is False
    assert game.undo() is False


@pytest.mark.parametrize("player_count", [3, 4])
def test_resign_multiplayer_skips_player_preserves_tiles_and_ends_when_one_remains(
    player_count,
):
    names = ["Alice", "Bob", "Carol", "Dave"][:player_count]
    board = Board()
    board.seed((4, 4), RED_BIRD)
    players = [
        Player(
            names[0],
            pool=[PURPLE_BIRD],
            rack=[NAVY_BIRD, YELLOW_BIRD],
        )
    ] + [
        Player(name, pool=[NAVY_BIRD], rack=[NAVY_TURTLE])
        for name in names[1:]
    ]
    alice = players[0]
    game = Game(board, players, 0)
    game.place_tile(0, (4, 5))

    game.resign()

    assert alice.resigned is True
    assert game.outcome is None
    assert game.current_player is players[1]
    assert game.board.tile_at((4, 5)) is NAVY_BIRD
    assert game.has_legal_action(alice) is False
    game.place_tile(0, (4, 6))
    assert game.board.tile_at((4, 6)) is NAVY_TURTLE
    game.end_turn()
    seen = [game.current_player_index]
    for _ in range(player_count - 2):
        game.end_turn()
        seen.append(game.current_player_index)
    assert 0 not in seen
    assert game.current_player is players[1]

    game.resign()

    if player_count == 3:
        assert game.outcome == Outcome(players[2], EndReason.RESIGN)
    else:
        assert game.outcome is None
        assert game.current_player is players[2]
        game.resign()
        assert game.outcome == Outcome(players[3], EndReason.RESIGN)
        assert players[3].resigned is False


def test_resign_no_legal_moves_excludes_resigned_player_from_fewest_tiles():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_TURTLE])
    bob = Player("Bob", rack=[NAVY_TURTLE, NAVY_TURTLE], sunstones=5)
    carol = Player("Carol", rack=[NAVY_TURTLE])
    game = Game(board, [alice, bob, carol], 0)

    game.resign()

    assert game.outcome == Outcome(carol, EndReason.RESIGN)
    assert bob.sunstones == 3


def test_resign_no_legal_moves_allows_tie_among_remaining_players():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice")
    bob = Player("Bob", rack=[NAVY_TURTLE])
    carol = Player("Carol", rack=[NAVY_TURTLE])
    game = Game(board, [alice, bob, carol], 0)

    game.resign()

    assert game.outcome == Outcome(None, EndReason.RESIGN)


def test_resign_with_accumulated_no_progress_continues_when_legal_moves_remain():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_TURTLE])
    bob = Player("Bob", rack=[NAVY_BIRD], kind=PlayerKind.COMPUTER)
    carol = Player("Carol", rack=[NAVY_BIRD], kind=PlayerKind.COMPUTER)
    game = Game(board, [alice, bob, carol], 0)
    game._no_progress_turns = 1

    game.resign()

    assert game.outcome is None
    assert game.current_player is bob


def test_resign_then_no_progress_turn_continues_when_legal_moves_remain():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_BIRD])
    bob = Player("Bob", rack=[NAVY_BIRD], kind=PlayerKind.COMPUTER)
    carol = Player("Carol", rack=[NAVY_BIRD], kind=PlayerKind.COMPUTER)
    game = Game(board, [alice, bob, carol], 0)

    game.end_turn()
    game.end_turn()
    game.resign()
    assert game.outcome is None
    assert game.current_player is alice

    game.end_turn()

    assert game.outcome is None
    assert game.current_player is bob


def test_resign_undo_stops_at_resignation_and_undoes_later_actions():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[PURPLE_BIRD], rack=[NAVY_BIRD, YELLOW_BIRD])
    bob = Player("Bob", pool=[NAVY_BIRD], rack=[NAVY_TURTLE])
    carol = Player("Carol", pool=[NAVY_BIRD], rack=[NAVY_TURTLE])
    game = Game(board, [alice, bob, carol], 0)
    game.place_tile(0, (4, 5))
    game.resign()
    assert game.can_undo is False
    assert game.undo() is False
    assert alice.resigned is True
    assert game.board.tile_at((4, 5)) is NAVY_BIRD

    game.place_tile(0, (4, 6))
    assert game.board.tile_at((4, 6)) is NAVY_TURTLE
    assert game.can_undo is True
    assert game.undo() is True
    assert game.board.tile_at((4, 6)) is None
    assert game.board.tile_at((4, 5)) is NAVY_BIRD
    assert alice.resigned is True
    assert game.current_player is bob
    assert game.can_undo is False
    assert game.undo() is False


def test_resign_settles_turn_timer_and_advances_to_next_active():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    source = FakeTimeSource()
    alice = Player("Alice", pool=[NAVY_BIRD], rack=[NAVY_TURTLE])
    bob = Player("Bob", pool=[NAVY_BIRD], rack=[NAVY_TURTLE])
    carol = Player("Carol", pool=[NAVY_BIRD], rack=[NAVY_TURTLE])
    game = Game(
        board,
        [alice, bob, carol],
        0,
        clock=TurnTimer(),
        time_source=source,
    )
    source.advance(10)

    game.resign()

    assert game.current_player is bob
    assert game.clock.is_running is True
    assert game.clock.active_player is bob
    assert game.clock.remaining_seconds == 60.0
    source.advance(60)
    assert game.update_clock() is True
    assert game.current_player is carol
    source.advance(60)
    assert game.update_clock() is True
    assert game.current_player is bob


def test_resign_chess_clock_stops_without_settling_resigning_turn():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    source = FakeTimeSource()
    alice = Player("Alice", pool=[NAVY_BIRD], rack=[NAVY_TURTLE])
    bob = Player("Bob")
    game = Game(
        board,
        [alice, bob],
        0,
        clock=ChessClock(ChessPreset.REGULATION),
        time_source=source,
    )
    source.advance(10)

    game.resign()

    assert game.outcome == Outcome(bob, EndReason.RESIGN)
    assert game.clock.is_running is False
    assert game.clock.remaining_seconds == (290.0, 300.0)
    source.advance(1000)
    assert game.update_clock() is False
    assert game.outcome == Outcome(bob, EndReason.RESIGN)


def test_resign_raises_after_game_over():
    alice = Player("Alice", pool=[], rack=[RED_BIRD])
    game = Game(Board(), [alice, Player("Bob")], 0)
    game.place_tile(0, (4, 4))
    with pytest.raises(ValueError, match="game is over"):
        game.resign()


def test_forced_pass_unique_fewest_remaining_tiles_wins():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_TURTLE])
    bob = Player("Bob", rack=[NAVY_TURTLE, NAVY_TURTLE])
    game = Game(board, [alice, bob], 0)
    assert game.end_turn() is None
    assert game.outcome == Outcome(alice, EndReason.FORCED_PASS)
    assert game.game_over is True
    assert game.current_player is alice
    assert game.current_player_index == 0
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (4, 4))
    with pytest.raises(ValueError):
        game.end_turn()
    with pytest.raises(ValueError):
        game.pass_turn()
    assert snapshot(game) == before


def test_forced_pass_tie():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_TURTLE])
    bob = Player("Bob", rack=[NAVY_TURTLE])
    game = Game(board, [alice, bob], 0)
    game.pass_turn()
    assert game.outcome == Outcome(None, EndReason.FORCED_PASS)
    assert game.game_over is True
    assert game.current_player is alice
    assert game.current_player_index == 0


def test_forced_pass_after_exchange_only_round_with_computer():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Computer 1",
        pool=[WIND_TILE],
        rack=[WIND_TILE],
        kind=PlayerKind.COMPUTER,
    )
    bob = Player("Bob", pool=[WIND_TILE], rack=[WIND_TILE])
    game = Game(board, [alice, bob], 0, rng=FixedShuffleRandom())

    game.exchange_tiles([0])
    game.end_turn()
    assert game.outcome is None

    game.exchange_tiles([0])
    game.end_turn()
    assert game.outcome == Outcome(None, EndReason.FORCED_PASS)


def test_non_empty_pool_blocks_forced_pass():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_TURTLE])
    bob = Player("Bob", pool=[WIND_TILE], rack=[NAVY_TURTLE])
    game = Game(board, [alice, bob], 0)
    game.end_turn()
    assert game.outcome is None
    assert game.current_player is bob
    assert game.current_player_index == 1


def test_forced_pass_runs_after_refill():
    board = Board()
    board.seed((4, 4), WIND_TILE)
    alice = Player("Alice", pool=[WIND_TILE], rack=[])
    bob = Player("Bob", rack=[NAVY_TURTLE])
    game = Game(board, [alice, bob], 0)
    game.end_turn()
    assert alice.rack == [WIND_TILE]
    assert alice.pool == []
    assert game.outcome == Outcome(None, EndReason.FORCED_PASS)
    assert game.current_player is alice


def test_grant_free_move_stacks_and_extra_placements_consume_grants():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[WIND_TILE],
        rack=[NAVY_BIRD] * 5,
        sunstones=2,
        halfstones=2,
    )
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    assert game.board.tile_at((4, 5)) is NAVY_BIRD
    assert game.current_player.rack == [NAVY_BIRD] * 4
    assert game.grant_free_move() is None
    assert game.grant_free_move() is None
    assert game.place_tile(0, (4, 6), payment=Payment.SUNSTONE) == Award(0, 0)
    assert game.board.tile_at((4, 6)) is NAVY_BIRD
    assert game.current_player.rack == [NAVY_BIRD] * 3
    assert game.place_tile(0, (4, 7), payment=Payment.HALFSTONES) == Award(0, 0)
    assert game.board.tile_at((4, 7)) is NAVY_BIRD
    assert game.current_player.rack == [NAVY_BIRD] * 2
    assert game.current_player.sunstones == 2
    assert game.current_player.halfstones == 2
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (3, 7))
    assert snapshot(game) == before
    assert game.place_tile(0, (3, 7), payment=Payment.SUNSTONE) == Award(0, 0)
    assert game.board.tile_at((3, 7)) is NAVY_BIRD
    assert game.current_player.rack == [NAVY_BIRD]
    assert game.current_player.sunstones == 1


def test_grants_before_first_placement_stack_and_failures_preserve_them():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[WIND_TILE],
        rack=[NAVY_BIRD] * 4,
        sunstones=1,
        halfstones=2,
    )
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.grant_free_move() is None
    assert game.grant_free_move() is None
    assert game.place_tile(0, (4, 5), payment=Payment.SUNSTONE) == Award(0, 0)
    assert game.board.tile_at((4, 5)) is NAVY_BIRD
    assert alice.rack == [NAVY_BIRD] * 3
    assert alice.sunstones == 1
    before = snapshot(game)
    with pytest.raises(TypeError):
        game.place_tile(0, (4, 6), payment="sunstone")
    assert snapshot(game) == before
    with pytest.raises(ValueError):
        game.place_tile(0, (6, 6))
    assert snapshot(game) == before
    assert game.place_tile(0, (4, 6), payment=Payment.SUNSTONE) == Award(0, 0)
    assert game.board.tile_at((4, 6)) is NAVY_BIRD
    assert alice.rack == [NAVY_BIRD] * 2
    assert game.place_tile(0, (4, 7), payment=Payment.HALFSTONES) == Award(0, 0)
    assert game.board.tile_at((4, 7)) is NAVY_BIRD
    assert alice.rack == [NAVY_BIRD]
    assert alice.sunstones == 1
    assert alice.halfstones == 2
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (3, 7))
    assert snapshot(game) == before


@pytest.mark.parametrize("action", ["end_turn", "pass_turn"])
def test_turn_end_clears_unused_grants(action):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[WIND_TILE], rack=[NAVY_BIRD] * 3)
    bob = Player("Bob", pool=[WIND_TILE], rack=[NAVY_BIRD] * 2)
    game = Game(board, [alice, bob], 0)
    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    game.grant_free_move()
    getattr(game, action)()
    assert game.current_player is bob
    assert game.place_tile(0, (4, 6)) == Award(0, 0)
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (4, 7))
    assert snapshot(game) == before
    game.end_turn()
    assert game.current_player is alice
    assert game.place_tile(0, (4, 7)) == Award(0, 0)
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (4, 8))
    assert snapshot(game) == before


def test_forced_pass_ends_game_with_unused_grant():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_TURTLE])
    bob = Player("Bob", rack=[NAVY_TURTLE, NAVY_TURTLE])
    game = Game(board, [alice, bob], 0)
    game.grant_free_move()
    game.end_turn()
    assert game.outcome == Outcome(alice, EndReason.FORCED_PASS)


def test_free_moves_remaining_starts_zero_tracks_grants_and_resets_on_end_turn():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_BIRD] * 5)
    bob = Player("Bob", rack=[NAVY_BIRD] * 5)
    game = Game(board, [alice, bob], 0)

    assert game.free_moves_remaining == 0
    game.grant_free_move()
    assert game.free_moves_remaining == 1
    game.grant_free_move()
    assert game.free_moves_remaining == 2
    with pytest.raises(AttributeError):
        game.free_moves_remaining = 3
    game.end_turn()
    assert game.current_player is bob
    assert game.free_moves_remaining == 0


def test_is_next_move_free_tracks_first_move_grants_and_game_over():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[WIND_TILE], rack=[NAVY_BIRD, NAVY_BIRD])
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.is_next_move_free is True
    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    assert game.is_next_move_free is False
    game.grant_free_move()
    assert game.is_next_move_free is True

    forced_board = Board()
    forced_board.seed((4, 4), RED_BIRD)
    forced = Game(
        forced_board,
        [Player("Alice", rack=[NAVY_TURTLE]), Player("Bob", rack=[NAVY_TURTLE, NAVY_TURTLE])],
        0,
    )
    forced.end_turn()
    assert forced.game_over is True
    assert forced.is_next_move_free is False

    winner = Player("Alice", pool=[], rack=[RED_BIRD])
    won = Game(Board(), [winner, Player("Bob")], 0)
    won.grant_free_move()
    won.place_tile(0, (4, 4))
    assert won.game_over is True
    assert won.is_next_move_free is False


@pytest.mark.parametrize(
    ("sunstones", "halfstones", "expected"),
    [
        (2, 2, (Payment.SUNSTONE, Payment.HALFSTONES)),
        (1, 0, (Payment.SUNSTONE,)),
        (0, 2, (Payment.HALFSTONES,)),
        (0, 1, ()),
    ],
)
def test_available_payments_lists_affordable_payments_in_enum_order(
    sunstones, halfstones, expected
):
    game = _extra_placement_game(sunstones=sunstones, halfstones=halfstones)
    assert game.available_payments() == expected


def test_available_payments_empty_when_next_move_is_free_or_game_over():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice", pool=[WIND_TILE], rack=[NAVY_BIRD, NAVY_BIRD], sunstones=2, halfstones=2
    )
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.available_payments() == ()
    game.place_tile(0, (4, 5))
    game.grant_free_move()
    assert game.available_payments() == ()

    winner = Player("Alice", pool=[], rack=[RED_BIRD], sunstones=5, halfstones=5)
    won = Game(Board(), [winner, Player("Bob")], 0)
    won.place_tile(0, (4, 4))
    assert won.game_over is True
    assert won.available_payments() == ()


@pytest.mark.parametrize(
    ("sunstones", "halfstones", "sunstone_ok", "halfstones_ok"),
    [
        (1, 2, True, True),
        (1, 1, True, False),
        (0, 2, False, True),
        (0, 1, False, False),
    ],
)
def test_can_pay_reports_affordable_payments_for_extra_placement(
    sunstones, halfstones, sunstone_ok, halfstones_ok
):
    game = _extra_placement_game(sunstones=sunstones, halfstones=halfstones)
    assert game.can_pay(Payment.SUNSTONE) is sunstone_ok
    assert game.can_pay(Payment.HALFSTONES) is halfstones_ok


def test_can_pay_is_false_when_next_move_is_free_or_game_over():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice", pool=[WIND_TILE], rack=[NAVY_BIRD, NAVY_BIRD], sunstones=2, halfstones=2
    )
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.can_pay(Payment.SUNSTONE) is False
    assert game.can_pay(Payment.HALFSTONES) is False
    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    game.grant_free_move()
    assert game.can_pay(Payment.SUNSTONE) is False
    assert game.can_pay(Payment.HALFSTONES) is False

    winner = Player("Alice", pool=[], rack=[RED_BIRD], sunstones=5, halfstones=5)
    won = Game(Board(), [winner, Player("Bob")], 0)
    won.place_tile(0, (4, 4))
    assert won.game_over is True
    assert won.can_pay(Payment.SUNSTONE) is False
    assert won.can_pay(Payment.HALFSTONES) is False


@pytest.mark.parametrize("payment", ["sunstone", 1, None, object()])
def test_can_pay_rejects_non_payment_before_and_after_game_over(payment):
    running = Game(
        Board(),
        [Player("Alice", rack=[RED_BIRD], sunstones=2, halfstones=2), Player("Bob")],
        0,
    )
    with pytest.raises(TypeError):
        running.can_pay(payment)
    winner = Player("Alice", pool=[], rack=[RED_BIRD], sunstones=2, halfstones=2)
    over = Game(Board(), [winner, Player("Bob")], 0)
    over.place_tile(0, (4, 4))
    assert over.game_over is True
    with pytest.raises(TypeError):
        over.can_pay(payment)


def test_grant_free_move_raises_after_game_over():
    alice = Player("Alice", pool=[], rack=[RED_BIRD])
    game = Game(Board(), [alice, Player("Bob")], 0)
    game.place_tile(0, (4, 4))
    with pytest.raises(ValueError):
        game.grant_free_move()


def test_other_players_sunstones_above_three_wait_until_turn_end():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[WIND_TILE], rack=[NAVY_BIRD], sunstones=5)
    bob = Player(
        "Bob", pool=[WIND_TILE], rack=[NAVY_BIRD, NAVY_BIRD], sunstones=4
    )
    game = Game(board, [alice, bob], 1)
    assert game.current_player is bob
    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    assert alice.sunstones == 5
    assert bob.sunstones == 4
    game.end_turn()
    assert alice.sunstones == 3
    assert bob.sunstones == 3


@pytest.mark.parametrize("action", ["end_turn", "pass_turn"])
def test_turn_end_clamps_every_players_sunstones_and_keeps_halfstones(action):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[WIND_TILE],
        rack=[NAVY_BIRD],
        sunstones=5,
        halfstones=4,
    )
    bob = Player(
        "Bob",
        pool=[WIND_TILE],
        rack=[NAVY_BIRD],
        sunstones=7,
        halfstones=6,
    )
    game = Game(board, [alice, bob], 0)
    assert getattr(game, action)() is None
    assert alice.sunstones == 3
    assert bob.sunstones == 3
    assert alice.halfstones == 4
    assert bob.halfstones == 6
    assert game.current_player is bob


def test_forced_pass_clamps_sunstones_and_keeps_halfstones():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice", rack=[NAVY_TURTLE], sunstones=5, halfstones=4
    )
    bob = Player(
        "Bob", rack=[NAVY_TURTLE, NAVY_TURTLE], sunstones=6, halfstones=5
    )
    game = Game(board, [alice, bob], 0)
    game.end_turn()
    assert game.outcome == Outcome(alice, EndReason.FORCED_PASS)
    assert alice.sunstones == 3
    assert bob.sunstones == 3
    assert alice.halfstones == 4
    assert bob.halfstones == 5


def test_mid_turn_sunstones_above_three_can_be_spent_before_clamp():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[WIND_TILE],
        rack=[NAVY_BIRD] * 5,
        sunstones=5,
    )
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    assert game.board.tile_at((4, 5)) is NAVY_BIRD
    assert alice.rack == [NAVY_BIRD] * 4
    for remaining, pos in zip(
        (3, 2, 1, 0), [(4, 6), (4, 7), (3, 7), (2, 7)]
    ):
        assert game.place_tile(0, pos, payment=Payment.SUNSTONE) == Award(0, 0)
        assert game.board.tile_at(pos) is NAVY_BIRD
        assert alice.rack == [NAVY_BIRD] * remaining
    assert alice.sunstones == 1
    game.end_turn()
    assert alice.sunstones == 1


def test_immediate_win_leaves_sunstones_unclamped_and_blocks_end_turn():
    board = Board()
    board.seed((0, 1), RED_BIRD)
    board.seed((1, 0), RED_TURTLE)
    alice = Player(
        "Alice", pool=[], rack=[RED_BIRD], sunstones=5, halfstones=4
    )
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.place_tile(0, (1, 1)) == Award(1, 1)
    assert game.outcome == Outcome(alice, EndReason.IMMEDIATE_WIN)
    assert alice.sunstones == 6
    assert alice.halfstones == 5
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.end_turn()
    with pytest.raises(ValueError):
        game.pass_turn()
    assert snapshot(game) == before
    assert alice.sunstones == 6


def test_actions_raise_after_game_over_but_reads_and_legal_action_still_work():
    alice = Player("Alice", pool=[], rack=[RED_BIRD])
    bob = Player("Bob", pool=[WIND_TILE], rack=[NAVY_TURTLE])
    game = Game(Board(), [alice, bob], 0)
    game.place_tile(0, (4, 4))
    assert game.game_over is True
    assert game.outcome == Outcome(alice, EndReason.IMMEDIATE_WIN)
    assert game.current_player is alice
    assert game.is_opening_move is False
    assert len(game.players) == 2
    assert game.has_legal_action(alice) is False
    assert game.has_legal_action(bob) is True
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (4, 4))
    with pytest.raises(ValueError):
        game.end_turn()
    with pytest.raises(ValueError):
        game.pass_turn()
    assert snapshot(game) == before


def _exchange_game(rack, pool, *, rack_bob=None, pool_bob=None, rng=None):
    alice = Player("Alice", pool=pool, rack=rack)
    bob = Player(
        "Bob",
        pool=list(pool_bob) if pool_bob is not None else [WIND_TILE],
        rack=list(rack_bob) if rack_bob is not None else [RED_BIRD],
    )
    return Game(Board(), [alice, bob], 0, rng=rng)


def test_exchange_one_tile_replaces_from_pool_end_and_shuffles_once():
    rng = FixedShuffleRandom()
    alice_rack = [RED_BIRD, NAVY_TURTLE, NAVY_BIRD]
    alice_pool = [YELLOW_TURTLE, RED_TURTLE, YELLOW_BIRD]
    bob_rack = [PURPLE_BIRD]
    bob_pool = [PURPLE_TURTLE, TEAL_BIRD]
    game = _exchange_game(
        alice_rack, alice_pool, rack_bob=bob_rack, pool_bob=bob_pool, rng=rng
    )
    before_tiles = Counter(game.players[0].rack + game.players[0].pool)
    bob_before = (list(game.players[1].rack), list(game.players[1].pool))

    assert game.exchange_tiles([1]) is None

    assert game.players[0].rack == [RED_BIRD, NAVY_BIRD, YELLOW_BIRD]
    assert game.players[0].pool == [YELLOW_TURTLE, RED_TURTLE, NAVY_TURTLE]
    assert len(game.players[0].rack) == len(alice_rack)
    assert Counter(game.players[0].rack + game.players[0].pool) == before_tiles
    assert rng.calls == 1
    assert (game.players[1].rack, game.players[1].pool) == bob_before


def test_exchange_several_tiles_sorts_indices_and_draws_in_pop_order():
    rng = FixedShuffleRandom()
    alice_rack = [RED_BIRD, RED_TURTLE, NAVY_BIRD, NAVY_TURTLE, YELLOW_BIRD]
    alice_pool = [
        YELLOW_TURTLE,
        PURPLE_BIRD,
        PURPLE_TURTLE,
        TEAL_BIRD,
        TEAL_TURTLE,
        GREEN_BIRD,
        GREEN_TURTLE,
    ]
    game = _exchange_game(alice_rack, alice_pool, rng=rng)
    before_counts = Counter(alice_rack + alice_pool)

    game.exchange_tiles([3, 0])

    assert game.players[0].rack == [
        RED_TURTLE,
        NAVY_BIRD,
        YELLOW_BIRD,
        GREEN_TURTLE,
        GREEN_BIRD,
    ]
    assert game.players[0].pool == [
        YELLOW_TURTLE,
        PURPLE_BIRD,
        PURPLE_TURTLE,
        TEAL_BIRD,
        TEAL_TURTLE,
        RED_BIRD,
        NAVY_TURTLE,
    ]
    assert Counter(game.players[0].rack + game.players[0].pool) == before_counts
    assert rng.calls == 1


def test_exchange_full_small_rack_with_large_pool_preserves_rack_size_and_tiles():
    rng = FixedShuffleRandom()
    alice_rack = [RED_BIRD, RED_TURTLE, NAVY_BIRD]
    alice_pool = [
        NAVY_TURTLE,
        YELLOW_BIRD,
        YELLOW_TURTLE,
        PURPLE_BIRD,
        PURPLE_TURTLE,
        TEAL_BIRD,
    ]
    game = _exchange_game(alice_rack, alice_pool, rng=rng)
    before_counts = Counter(alice_rack + alice_pool)
    bob_before = (list(game.players[1].rack), list(game.players[1].pool))

    game.exchange_tiles([2, 0, 1])

    assert game.players[0].rack == [TEAL_BIRD, PURPLE_TURTLE, PURPLE_BIRD]
    assert game.players[0].pool == [
        NAVY_TURTLE,
        YELLOW_BIRD,
        YELLOW_TURTLE,
        RED_BIRD,
        RED_TURTLE,
        NAVY_BIRD,
    ]
    assert len(game.players[0].rack) == 3
    assert Counter(game.players[0].rack + game.players[0].pool) == before_counts
    assert rng.calls == 1
    assert (game.players[1].rack, game.players[1].pool) == bob_before


def test_exchange_does_not_draw_exchanged_tiles_in_same_exchange():
    exchanged = RED_BIRD
    game = _exchange_game(
        [exchanged, NAVY_BIRD], [YELLOW_TURTLE, TEAL_BIRD, GREEN_TURTLE]
    )

    game.exchange_tiles((0,))

    assert exchanged in game.players[0].pool
    assert exchanged not in game.players[0].rack
    assert game.players[0].rack == [NAVY_BIRD, GREEN_TURTLE]


def test_exchange_allows_wind_tiles():
    wind = Tile(None, None)
    game = _exchange_game([wind, RED_BIRD], [NAVY_TURTLE, WIND_TILE])

    game.exchange_tiles([0])

    assert len(game.players[0].rack) == 2
    assert game.players[0].rack[0] is RED_BIRD
    assert game.players[0].rack[1] == WIND_TILE
    assert Counter(game.players[0].rack + game.players[0].pool) == Counter(
        [wind, RED_BIRD, NAVY_TURTLE, WIND_TILE]
    )
    assert game.outcome is None


def test_exchange_on_opening_board_counts_as_turn_move():
    alice = Player("Alice", pool=[NAVY_TURTLE, YELLOW_BIRD], rack=[RED_BIRD, WIND_TILE])
    game = Game(Board(), [alice, Player("Bob")], 0, rng=FixedShuffleRandom())
    assert game.is_opening_move is True

    game.exchange_tiles([0])

    assert game.is_opening_move is True
    assert all(game.board.tile_at((r, c)) is None for r in range(9) for c in range(9))
    assert alice.rack == [WIND_TILE, YELLOW_BIRD]
    assert alice.pool == [NAVY_TURTLE, RED_BIRD]
    assert game._turn_placements == 1
    assert game.is_next_move_free is False
    assert game.current_player is alice
    assert game.outcome is None


def test_exchange_with_seeded_rng_repeats_pool_order():
    rack = [RED_BIRD, RED_TURTLE, NAVY_BIRD, NAVY_TURTLE, YELLOW_BIRD]
    pool = [
        YELLOW_TURTLE,
        PURPLE_BIRD,
        PURPLE_TURTLE,
        TEAL_BIRD,
        TEAL_TURTLE,
        GREEN_BIRD,
        GREEN_TURTLE,
        WIND_TILE,
    ]
    first = _exchange_game(rack, pool, rng=random.Random(2024))
    second = _exchange_game(rack, pool, rng=random.Random(2024))
    other = _exchange_game(rack, pool, rng=random.Random(2025))

    first.exchange_tiles([0, 4])
    second.exchange_tiles([0, 4])
    other.exchange_tiles([0, 4])

    assert first.players[0].rack == second.players[0].rack
    assert first.players[0].pool == second.players[0].pool
    assert first.players[0].pool != other.players[0].pool


def _placed_exchange_game(sunstones=2, halfstones=2, *, rng=None):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[
            NAVY_TURTLE,
            YELLOW_TURTLE,
            PURPLE_BIRD,
            PURPLE_TURTLE,
            TEAL_BIRD,
            TEAL_TURTLE,
        ],
        rack=[NAVY_BIRD, RED_TURTLE, NAVY_TURTLE],
        sunstones=sunstones,
        halfstones=halfstones,
    )
    game = Game(
        board,
        [alice, Player("Bob")],
        0,
        rng=rng if rng is not None else FixedShuffleRandom(),
    )
    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    return game


@pytest.mark.parametrize("payment", [Payment.SUNSTONE, Payment.HALFSTONES])
def test_payment_on_free_exchange_deducts_nothing(payment):
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE, YELLOW_BIRD],
        rack=[RED_BIRD, NAVY_BIRD],
        sunstones=2,
        halfstones=2,
    )
    game = Game(Board(), [alice, Player("Bob")], 0, rng=FixedShuffleRandom())
    assert game.is_next_move_free is True

    game.exchange_tiles([0], payment=payment)

    assert alice.sunstones == 2
    assert alice.halfstones == 2
    assert game._turn_placements == 1
    assert game.is_next_move_free is False


def test_exchange_after_placement_requires_payment_and_leaves_state_unchanged():
    game = _placed_exchange_game()
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.exchange_tiles([0])
    assert snapshot(game) == before


@pytest.mark.parametrize(
    ("payment", "sunstones", "halfstones", "expected_sunstones", "expected_halfstones"),
    [
        (Payment.SUNSTONE, 2, 3, 1, 3),
        (Payment.HALFSTONES, 2, 2, 2, 0),
    ],
)
def test_paid_exchange_deducts_payment(
    payment, sunstones, halfstones, expected_sunstones, expected_halfstones
):
    game = _placed_exchange_game(sunstones=sunstones, halfstones=halfstones)

    game.exchange_tiles([0], payment=payment)

    assert game.current_player.sunstones == expected_sunstones
    assert game.current_player.halfstones == expected_halfstones
    assert game._turn_placements == 2


def test_exchange_consumes_granted_free_move_without_deduction():
    game = _placed_exchange_game(sunstones=2, halfstones=2)
    game.grant_free_move()

    game.exchange_tiles([0])

    assert game.current_player.sunstones == 2
    assert game.current_player.halfstones == 2
    assert game._free_moves == 0
    assert game._turn_placements == 2


def test_paid_exchange_rng_failure_leaves_state_unchanged():
    rng = MutatingRaisingRandom()
    game = _placed_exchange_game(sunstones=2, halfstones=2, rng=rng)
    before = snapshot(game)
    with pytest.raises(RuntimeError):
        game.exchange_tiles([0], payment=Payment.SUNSTONE)
    assert rng.calls == 1
    assert snapshot(game) == before


def test_free_move_exchange_rng_failure_leaves_state_unchanged():
    rng = MutatingRaisingRandom()
    game = _placed_exchange_game(sunstones=2, halfstones=2, rng=rng)
    game.grant_free_move()
    before = snapshot(game)
    with pytest.raises(RuntimeError):
        game.exchange_tiles([0])
    assert rng.calls == 1
    assert snapshot(game) == before


@pytest.mark.parametrize("mode", ["KIDDIE", None, 42, object()])
def test_game_rejects_non_scoring_mode(mode):
    with pytest.raises(TypeError):
        Game(Board(), make_players(), 0, mode=mode)


def test_kiddie_place_tile_uses_kiddie_awards():
    board = Board()
    board.seed((0, 1), RED_BIRD)
    board.seed((1, 0), RED_TURTLE)
    alice = Player("Alice", pool=[NAVY_BIRD], rack=[RED_BIRD])
    game = Game(board, [alice, Player("Bob")], 0, mode=ScoringMode.KIDDIE)
    assert game.place_tile(0, (1, 1)) == Award(2, 0)
    assert game.board.tile_at((1, 1)) is RED_BIRD
    assert alice.sunstones == 2
    assert alice.halfstones == 0
    assert alice.rack == []
    assert alice.pool == [NAVY_BIRD]


def test_kiddie_place_tile_one_match_awards_halfstone():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[NAVY_TURTLE], rack=[NAVY_BIRD])
    game = Game(board, [alice, Player("Bob")], 0, mode=ScoringMode.KIDDIE)
    assert game.place_tile(0, (4, 5)) == Award(0, 1)
    assert alice.sunstones == 0
    assert alice.halfstones == 1


def _kiddie_placed_game():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE, YELLOW_BIRD],
        rack=[NAVY_BIRD, NAVY_BIRD, NAVY_TURTLE],
        sunstones=2,
        halfstones=2,
    )
    game = Game(
        board,
        [alice, Player("Bob")],
        0,
        rng=FixedShuffleRandom(),
        mode=ScoringMode.KIDDIE,
    )
    assert game.place_tile(0, (4, 5)) == Award(0, 1)
    return game


def _kiddie_exchanged_game():
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE, YELLOW_BIRD, TEAL_BIRD],
        rack=[RED_BIRD, RED_TURTLE],
        sunstones=2,
        halfstones=2,
    )
    bob = Player("Bob", pool=[NAVY_TURTLE], rack=[NAVY_TURTLE])
    game = Game(
        Board(),
        [alice, bob],
        0,
        rng=FixedShuffleRandom(),
        mode=ScoringMode.KIDDIE,
    )
    game.exchange_tiles([0])
    return game


@pytest.mark.parametrize("payment", [Payment.SUNSTONE, Payment.HALFSTONES])
def test_kiddie_first_placement_ignores_payment(payment):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE],
        rack=[NAVY_BIRD],
        sunstones=2,
        halfstones=2,
    )
    game = Game(board, [alice, Player("Bob")], 0, mode=ScoringMode.KIDDIE)
    assert game.place_tile(0, (4, 5), payment=payment) == Award(0, 1)
    assert alice.sunstones == 2
    assert alice.halfstones == 3


@pytest.mark.parametrize("payment", ["sunstone", 1, object()])
def test_kiddie_invalid_payment_type_raises_type_error(payment):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE],
        rack=[NAVY_BIRD],
        sunstones=2,
        halfstones=2,
    )
    game = Game(board, [alice, Player("Bob")], 0, mode=ScoringMode.KIDDIE)
    before = snapshot(game)
    with pytest.raises(TypeError):
        game.place_tile(0, (4, 5), payment=payment)
    assert snapshot(game) == before


def test_kiddie_invalid_payment_type_precedes_one_move_check():
    game = _kiddie_placed_game()
    before = snapshot(game)
    with pytest.raises(TypeError):
        game.place_tile(0, (4, 6), payment="sunstone")
    assert snapshot(game) == before


@pytest.mark.parametrize("payment", [None, Payment.SUNSTONE, Payment.HALFSTONES])
def test_kiddie_second_placement_raises_and_changes_nothing(payment):
    game = _kiddie_placed_game()
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (4, 6), payment=payment)
    assert snapshot(game) == before


@pytest.mark.parametrize("payment", [None, Payment.SUNSTONE, Payment.HALFSTONES])
def test_kiddie_exchange_after_placement_raises_and_changes_nothing(payment):
    game = _kiddie_placed_game()
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.exchange_tiles([0], payment=payment)
    assert snapshot(game) == before


@pytest.mark.parametrize("payment", [None, Payment.SUNSTONE, Payment.HALFSTONES])
def test_kiddie_exchange_counts_as_turn_move_and_end_turn_advances(payment):
    rng = FixedShuffleRandom()
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE, YELLOW_BIRD, TEAL_BIRD],
        rack=[RED_BIRD, RED_TURTLE],
        sunstones=2,
        halfstones=2,
    )
    bob = Player("Bob", pool=[NAVY_TURTLE], rack=[NAVY_TURTLE])
    game = Game(Board(), [alice, bob], 0, rng=rng, mode=ScoringMode.KIDDIE)
    assert game.is_next_move_free is True
    game.exchange_tiles([0], payment=payment)
    assert alice.rack == [RED_TURTLE, TEAL_BIRD]
    assert alice.pool == [NAVY_TURTLE, YELLOW_BIRD, RED_BIRD]
    assert alice.sunstones == 2
    assert alice.halfstones == 2
    assert rng.calls == 1
    assert game._turn_placements == 1
    assert game.is_next_move_free is False
    assert game.current_player is alice
    game.end_turn()
    assert game.current_player is bob
    assert game.outcome is None
    assert game._turn_placements == 0
    assert alice.rack == [
        RED_TURTLE,
        TEAL_BIRD,
        RED_BIRD,
        YELLOW_BIRD,
        NAVY_TURTLE,
    ]
    assert alice.pool == []


@pytest.mark.parametrize("payment", [None, Payment.SUNSTONE, Payment.HALFSTONES])
def test_kiddie_second_exchange_raises_and_changes_nothing(payment):
    game = _kiddie_exchanged_game()
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.exchange_tiles([0], payment=payment)
    assert snapshot(game) == before


def test_kiddie_placement_after_exchange_raises_and_changes_nothing():
    game = _kiddie_exchanged_game()
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (4, 4))
    assert snapshot(game) == before


def _kiddie_wind_game():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE],
        rack=[WIND_TILE, RED_TURTLE],
        sunstones=5,
        halfstones=0,
    )
    game = Game(board, [alice, Player("Bob")], 0, mode=ScoringMode.KIDDIE)
    game._wind_discard.append(WIND_TILE)
    return game


def test_kiddie_play_wind_tile_raises_and_changes_nothing():
    game = _kiddie_wind_game()
    assert game.board.can_shift((4, 4), (4, 5)) is True
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.play_wind_tile(0, (4, 4), (4, 5))
    assert snapshot(game) == before


def test_kiddie_buy_back_wind_raises_without_deduction_or_removal():
    game = _kiddie_wind_game()
    alice = game.current_player
    assert alice.sunstones == 5
    assert game.wind_discard_pile == [WIND_TILE]
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.buy_back_wind()
    assert snapshot(game) == before
    assert alice.sunstones == 5
    assert game.wind_discard_pile == [WIND_TILE]


def test_kiddie_can_buy_back_wind_is_false():
    game = _kiddie_wind_game()
    assert game.can_buy_back_wind() is False


@pytest.mark.parametrize(
    ("sunstones", "discard"),
    [(0, []), (5, [WIND_TILE])],
)
def test_kiddie_has_legal_action_ignores_wind_shifts_and_buy_back(
    sunstones, discard
):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[], rack=[WIND_TILE], sunstones=sunstones)
    game = Game(board, [alice, Player("Bob")], 0, mode=ScoringMode.KIDDIE)
    game._wind_discard.extend(discard)
    assert game.board.can_shift((4, 4), (4, 5)) is True
    assert game.has_legal_action(alice) is False


def test_kiddie_has_legal_action_keeps_placement_and_exchange_checks():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    placeable = Player("Alice", rack=[RED_TURTLE])
    placement_game = Game(
        board, [placeable, Player("Bob")], 0, mode=ScoringMode.KIDDIE
    )
    assert placement_game.has_legal_action(placeable) is True

    exchangeable = Player(
        "Alice", pool=[RED_BIRD], rack=[NAVY_TURTLE] * 5
    )
    exchange_game = Game(
        Board(), [exchangeable, Player("Bob")], 0, mode=ScoringMode.KIDDIE
    )
    assert exchange_game.has_legal_action(exchangeable) is True


def test_kiddie_auxiliary_move_api():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE],
        rack=[NAVY_BIRD, NAVY_BIRD],
        sunstones=5,
        halfstones=5,
    )
    game = Game(board, [alice, Player("Bob")], 0, mode=ScoringMode.KIDDIE)
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.grant_free_move()
    assert snapshot(game) == before
    assert game.free_moves_remaining == 0
    assert game.is_next_move_free is True
    assert game.available_payments() == ()
    assert game.can_pay(Payment.SUNSTONE) is False
    assert game.can_pay(Payment.HALFSTONES) is False
    with pytest.raises(TypeError):
        game.can_pay("sunstone")
    assert game.place_tile(0, (4, 5)) == Award(0, 1)
    assert game.free_moves_remaining == 0
    assert game.is_next_move_free is False
    assert game.available_payments() == ()
    assert game.can_pay(Payment.SUNSTONE) is False


def test_kiddie_immediate_win_on_last_placed_tile():
    alice = Player("Alice", pool=[], rack=[RED_BIRD])
    game = Game(Board(), [alice, Player("Bob")], 0, mode=ScoringMode.KIDDIE)
    assert game.place_tile(0, (4, 4)) == Award(0, 0)
    assert game.outcome == Outcome(alice, EndReason.IMMEDIATE_WIN)
    assert game.game_over is True
    assert game.is_next_move_free is False


def test_kiddie_forced_pass_unique_fewest_remaining_wins():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_TURTLE])
    bob = Player("Bob", rack=[NAVY_TURTLE, NAVY_TURTLE])
    game = Game(board, [alice, bob], 0, mode=ScoringMode.KIDDIE)
    assert game.end_turn() is None
    assert game.outcome == Outcome(alice, EndReason.FORCED_PASS)


def test_kiddie_forced_pass_tie_gives_no_winner():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_TURTLE])
    bob = Player("Bob", rack=[NAVY_TURTLE])
    game = Game(board, [alice, bob], 0, mode=ScoringMode.KIDDIE)
    game.pass_turn()
    assert game.outcome == Outcome(None, EndReason.FORCED_PASS)


def test_kiddie_end_turn_caps_sunstones_and_keeps_halfstones():
    board = Board()
    board.seed((0, 1), RED_BIRD)
    board.seed((1, 0), RED_TURTLE)
    alice = Player("Alice", pool=[WIND_TILE], rack=[RED_BIRD], sunstones=2, halfstones=4)
    bob = Player(
        "Bob",
        pool=[NAVY_TURTLE],
        rack=[NAVY_TURTLE],
        sunstones=5,
        halfstones=5,
    )
    game = Game(board, [alice, bob], 0, mode=ScoringMode.KIDDIE)
    assert game.place_tile(0, (1, 1)) == Award(2, 0)
    assert alice.sunstones == 4
    assert alice.halfstones == 4
    game.end_turn()
    assert game.current_player is bob
    assert game.outcome is None
    assert alice.sunstones == 3
    assert alice.halfstones == 4
    assert bob.sunstones == 3
    assert bob.halfstones == 5


def test_repeat_exchange_is_charged_again():
    game = _placed_exchange_game(sunstones=2, halfstones=2)

    game.exchange_tiles([0], payment=Payment.SUNSTONE)
    assert game.current_player.sunstones == 1
    game.exchange_tiles([0], payment=Payment.SUNSTONE)
    assert game.current_player.sunstones == 0
    assert game._turn_placements == 3


def test_second_exchange_requires_payment_and_leaves_state_unchanged():
    game = _exchange_game(
        [RED_BIRD, RED_TURTLE],
        [NAVY_TURTLE, YELLOW_BIRD, TEAL_BIRD],
        rng=FixedShuffleRandom(),
    )
    game.exchange_tiles([0])
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.exchange_tiles([1])
    assert snapshot(game) == before


def test_placement_after_exchange_requires_payment():
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE, YELLOW_BIRD],
        rack=[WIND_TILE, RED_BIRD],
        sunstones=2,
        halfstones=2,
    )
    game = Game(Board(), [alice, Player("Bob")], 0, rng=FixedShuffleRandom())
    game.exchange_tiles([0])
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.place_tile(0, (4, 4))
    assert snapshot(game) == before
    assert game.place_tile(0, (4, 4), payment=Payment.SUNSTONE) == Award(0, 0)
    assert game.board.tile_at((4, 4)) is RED_BIRD
    assert alice.rack == [YELLOW_BIRD]
    assert alice.sunstones == 1


@pytest.mark.parametrize(
    ("payment", "sunstones", "halfstones"),
    [(Payment.SUNSTONE, 0, 2), (Payment.HALFSTONES, 2, 1)],
)
def test_exchange_unaffordable_payment_raises_and_leaves_state_unchanged(
    payment, sunstones, halfstones
):
    game = _placed_exchange_game(sunstones=sunstones, halfstones=halfstones)
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.exchange_tiles([0], payment=payment)
    assert snapshot(game) == before


@pytest.mark.parametrize("payment", ["sunstone", 1, object()])
def test_exchange_rejects_bad_payment_type_even_when_free(payment):
    alice = Player("Alice", pool=[NAVY_TURTLE, YELLOW_BIRD], rack=[RED_BIRD, NAVY_BIRD])
    game = Game(Board(), [alice, Player("Bob")], 0, rng=FixedShuffleRandom())
    before = snapshot(game)
    with pytest.raises(TypeError):
        game.exchange_tiles([0], payment=payment)
    assert snapshot(game) == before


def test_exchange_bad_payment_preserves_grants_and_turn_counter():
    game = _exchange_validation_game()
    before = snapshot(game)
    with pytest.raises(TypeError):
        game.exchange_tiles([0], payment="sunstone")
    assert snapshot(game) == before


def _exchange_validation_game():
    alice = Player(
        "Alice",
        pool=[YELLOW_TURTLE, PURPLE_BIRD],
        rack=[RED_BIRD, RED_TURTLE, NAVY_BIRD, NAVY_TURTLE],
        sunstones=2,
        halfstones=2,
    )
    game = Game(Board(), [alice, Player("Bob")], 0, rng=FixedShuffleRandom())
    game.exchange_tiles([0])
    game.grant_free_move()
    assert game._turn_placements == 1
    assert game._free_moves == 1
    return game


@pytest.mark.parametrize(
    "indices",
    [
        range(1),
        {0},
        {0: 0},
        (i for i in range(1)),
        "0",
        0,
        None,
        b"\x00",
    ],
)
def test_exchange_rejects_non_list_or_tuple_indices(indices):
    game = _exchange_validation_game()
    before = snapshot(game)
    with pytest.raises(TypeError):
        game.exchange_tiles(indices)
    assert snapshot(game) == before


@pytest.mark.parametrize(
    "indices",
    [[True], [False], [1.0], ["0"], [None], [[0]], [0, True], (0, "1")],
)
def test_exchange_rejects_non_int_or_bool_elements(indices):
    game = _exchange_validation_game()
    before = snapshot(game)
    with pytest.raises(TypeError):
        game.exchange_tiles(indices)
    assert snapshot(game) == before


@pytest.mark.parametrize(
    "indices",
    [[], (), [0, 0], (1, 1), [-1], [4], [0, 5], [0, 1, 2]],
)
def test_exchange_rejects_invalid_selections_unchanged(indices):
    game = _exchange_validation_game()
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.exchange_tiles(indices)
    assert snapshot(game) == before


def test_exchange_rejects_selection_larger_than_empty_pool():
    alice = Player("Alice", pool=[], rack=[RED_BIRD, NAVY_BIRD])
    game = Game(Board(), [alice, Player("Bob")], 0, rng=FixedShuffleRandom())
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.exchange_tiles([0])
    assert snapshot(game) == before


def test_wind_discard_pile_starts_empty_and_returns_a_copy():
    game = Game(Board(), make_players(), 0)
    assert game.wind_discard_pile == []
    returned = game.wind_discard_pile
    returned.append(WIND_TILE)
    assert game.wind_discard_pile == []


@pytest.mark.parametrize(
    ("player_count", "expected"),
    [(2, 3), (3, 3), (4, 2)],
)
def test_wind_buyback_cost_by_player_count(player_count, expected):
    players = [Player(f"P{i}") for i in range(player_count)]
    game = Game(Board(), players, 0)
    assert game.wind_buyback_cost == expected
    assert isinstance(game.wind_buyback_cost, int)


def test_wind_buyback_cost_reported_after_game_over():
    alice = Player("Alice", pool=[], rack=[RED_BIRD])
    game = Game(Board(), [alice, Player("Bob")], 0)
    game.place_tile(0, (4, 4))
    assert game.game_over is True
    assert game.wind_buyback_cost == 3


def test_play_wind_tile_moves_wind_to_discard_and_shifts_board_tile():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[NAVY_TURTLE], rack=[WIND_TILE])
    game = Game(board, [alice, Player("Bob")], 0)

    assert game.play_wind_tile(0, (4, 4), (4, 5)) is None

    assert board.tile_at((4, 5)) is RED_BIRD
    assert board.tile_at((4, 4)) is None
    assert alice.rack == []
    assert game.wind_discard_pile == [WIND_TILE]
    assert game._turn_placements == 1
    assert game._free_moves == 1
    assert alice.sunstones == 0
    assert alice.halfstones == 0


def test_wind_play_removes_selected_wind_at_non_zero_index():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[NAVY_TURTLE], rack=[RED_TURTLE, WIND_TILE, NAVY_BIRD])
    game = Game(board, [alice, Player("Bob")], 0)

    game.play_wind_tile(1, (4, 4), (4, 5))

    assert alice.rack == [RED_TURTLE, NAVY_BIRD]
    assert game.wind_discard_pile == [WIND_TILE]
    assert board.tile_at((4, 5)) is RED_BIRD


@pytest.mark.parametrize("payment", [Payment.SUNSTONE, Payment.HALFSTONES])
def test_first_move_wind_play_is_free_even_with_payment(payment):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice", pool=[NAVY_TURTLE], rack=[WIND_TILE], sunstones=2, halfstones=2
    )
    game = Game(board, [alice, Player("Bob")], 0)

    assert game.play_wind_tile(0, (4, 4), (4, 5), payment=payment) is None

    assert alice.sunstones == 2
    assert alice.halfstones == 2
    assert game._free_moves == 1


def test_wind_shift_allows_mismatched_destination():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    board.seed((4, 6), NAVY_TURTLE)
    alice = Player("Alice", pool=[NAVY_TURTLE], rack=[WIND_TILE])
    game = Game(board, [alice, Player("Bob")], 0)

    game.play_wind_tile(0, (4, 4), (4, 5))

    assert board.tile_at((4, 5)) is RED_BIRD
    assert board.tile_at((4, 4)) is None
    assert board.tile_at((4, 6)) is NAVY_TURTLE


def test_wind_shift_allows_detached_destination():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    board.seed((5, 4), NAVY_TURTLE)
    alice = Player("Alice", pool=[NAVY_TURTLE], rack=[WIND_TILE])
    game = Game(board, [alice, Player("Bob")], 0)

    game.play_wind_tile(0, (4, 4), (4, 3))

    assert board.tile_at((4, 3)) is RED_BIRD
    assert board.tile_at((5, 4)) is NAVY_TURTLE


def test_wind_shift_can_move_a_tile_not_in_current_rack():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[NAVY_TURTLE], rack=[WIND_TILE])
    bob = Player("Bob", rack=[RED_BIRD])
    game = Game(board, [alice, bob], 0)

    game.play_wind_tile(0, (4, 4), (5, 4))

    assert board.tile_at((5, 4)) is RED_BIRD
    assert bob.rack == [RED_BIRD]


@pytest.mark.parametrize(
    ("source", "dest", "tile"),
    [
        ((0, 1), (0, 0), RED_BIRD),
        ((4, 3), (4, 4), RED_BIRD),
        ((0, 0), (0, 1), RED_BIRD),
    ],
)
def test_wind_shift_onto_and_off_sun_and_moon_squares_awards_no_stones(
    source, dest, tile
):
    board = Board()
    board.seed(source, tile)
    alice = Player(
        "Alice", pool=[NAVY_TURTLE], rack=[WIND_TILE], sunstones=2, halfstones=2
    )
    game = Game(board, [alice, Player("Bob")], 0)

    game.play_wind_tile(0, source, dest)

    assert board.tile_at(dest) is tile
    assert board.tile_at(source) is None
    assert alice.sunstones == 2
    assert alice.halfstones == 2


def test_same_tile_can_shift_again_on_later_wind_play():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[NAVY_TURTLE], rack=[WIND_TILE, WIND_TILE])
    game = Game(board, [alice, Player("Bob")], 0)

    game.play_wind_tile(0, (4, 4), (4, 5))
    game.play_wind_tile(0, (4, 5), (4, 6))

    assert board.tile_at((4, 6)) is RED_BIRD
    assert board.tile_at((4, 4)) is None
    assert alice.rack == []
    assert game.wind_discard_pile == [WIND_TILE, WIND_TILE]
    assert game._turn_placements == 2
    assert game._free_moves == 1


@pytest.mark.parametrize(
    ("payment", "sunstones", "halfstones"),
    [
        (Payment.SUNSTONE, 2, 3),
        (Payment.HALFSTONES, 3, 2),
    ],
)
def test_paid_wind_play_deducts_payment_and_grants_free_move(
    payment, sunstones, halfstones
):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE],
        rack=[RED_TURTLE, WIND_TILE],
        sunstones=sunstones,
        halfstones=halfstones,
    )
    game = Game(board, [alice, Player("Bob")], 0)
    game.place_tile(0, (4, 5))

    assert game.play_wind_tile(0, (4, 4), (3, 4), payment=payment) is None

    assert game._turn_placements == 2
    assert game._free_moves == 1
    if payment is Payment.SUNSTONE:
        assert alice.sunstones == sunstones - 1
        assert alice.halfstones == halfstones
    else:
        assert alice.sunstones == sunstones
        assert alice.halfstones == halfstones - 2


def test_later_wind_play_requires_payment_and_unchanged_on_failure():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE],
        rack=[RED_TURTLE, WIND_TILE],
        sunstones=2,
        halfstones=2,
    )
    game = Game(board, [alice, Player("Bob")], 0)
    game.place_tile(0, (4, 5))
    before = snapshot(game)

    with pytest.raises(ValueError):
        game.play_wind_tile(0, (4, 4), (3, 4))

    assert snapshot(game) == before


@pytest.mark.parametrize("payment", [None, Payment.SUNSTONE, Payment.HALFSTONES])
def test_wind_play_consuming_grant_leaves_grant_count_unchanged(payment):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE],
        rack=[RED_TURTLE, WIND_TILE],
        sunstones=2,
        halfstones=2,
    )
    game = Game(board, [alice, Player("Bob")], 0)
    game.place_tile(0, (4, 5))
    game.grant_free_move()
    assert game._free_moves == 1

    assert game.play_wind_tile(0, (4, 4), (3, 4), payment=payment) is None

    assert game._free_moves == 1
    assert alice.sunstones == 2
    assert alice.halfstones == 2


def test_placement_after_wind_play_uses_granted_free_move():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE],
        rack=[WIND_TILE, RED_TURTLE],
        sunstones=2,
        halfstones=2,
    )
    game = Game(board, [alice, Player("Bob")], 0)

    game.play_wind_tile(0, (4, 4), (4, 5))
    assert alice.rack == [RED_TURTLE]
    assert game._free_moves == 1

    assert game.place_tile(0, (4, 6)) == Award(0, 0)
    assert alice.sunstones == 2
    assert alice.halfstones == 2
    assert game._free_moves == 0
    assert game._turn_placements == 2


def test_winning_wind_play_ends_game_and_keeps_grant():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[], rack=[WIND_TILE])
    game = Game(board, [alice, Player("Bob")], 0)

    assert game.play_wind_tile(0, (4, 4), (4, 5)) is None

    assert game.outcome == Outcome(alice, EndReason.IMMEDIATE_WIN)
    assert game.game_over is True
    assert game._free_moves == 1
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.play_wind_tile(0, (4, 5), (4, 6))
    with pytest.raises(ValueError):
        game.place_tile(0, (4, 6))
    assert snapshot(game) == before


def _wind_validation_game(**alice_kwargs):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    defaults = {
        "pool": [NAVY_TURTLE],
        "rack": [WIND_TILE, RED_TURTLE],
        "sunstones": 2,
        "halfstones": 2,
    }
    defaults.update(alice_kwargs)
    alice = Player("Alice", **defaults)
    return Game(board, [alice, Player("Bob")], 0)


def test_play_wind_tile_rejects_game_over_before_other_validation():
    alice = Player("Alice", pool=[], rack=[RED_BIRD])
    game = Game(Board(), [alice, Player("Bob")], 0)
    game.place_tile(0, (4, 4))
    assert game.game_over is True
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.play_wind_tile("bad", None, None, payment="bad")
    with pytest.raises(ValueError):
        game.play_wind_tile(0, (4, 4), (4, 5))
    assert snapshot(game) == before


@pytest.mark.parametrize("index", [True, False, 1.0, "0", None])
def test_play_wind_tile_rejects_non_int_or_bool_index(index):
    game = _wind_validation_game()
    before = snapshot(game)
    with pytest.raises(TypeError):
        game.play_wind_tile(index, (4, 4), (4, 5))
    assert snapshot(game) == before


@pytest.mark.parametrize("index", [-1, 2, 10])
def test_play_wind_tile_rejects_out_of_range_index(index):
    game = _wind_validation_game()
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.play_wind_tile(index, (4, 4), (4, 5))
    assert snapshot(game) == before


@pytest.mark.parametrize(
    ("source", "dest"),
    [
        (None, (4, 5)),
        ((4, 4), None),
        ((4,), (4, 5)),
        ((4, 4), (4, 5, 6)),
        ([4, 4], (4, 5)),
        ((4, "4"), (4, 5)),
        ((True, 4), (4, 5)),
        ((4.0, 4), (4, 5)),
        ((4, 4), (4, "5")),
    ],
)
def test_play_wind_tile_rejects_malformed_positions(source, dest):
    game = _wind_validation_game()
    before = snapshot(game)
    with pytest.raises(TypeError):
        game.play_wind_tile(0, source, dest)
    assert snapshot(game) == before


@pytest.mark.parametrize("payment", ["sunstone", 1, object()])
def test_play_wind_tile_rejects_bad_payment_type_before_tile_and_shift(payment):
    game = _wind_validation_game(rack=[RED_TURTLE, WIND_TILE])
    before = snapshot(game)
    with pytest.raises(TypeError):
        game.play_wind_tile(0, (8, 8), (0, 0), payment=payment)
    assert snapshot(game) == before


def test_play_wind_tile_rejects_out_of_range_index_before_position_validation():
    game = _wind_validation_game()
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.play_wind_tile(5, None, None, payment="bad")
    assert snapshot(game) == before


def test_play_wind_tile_rejects_malformed_positions_before_tile_type():
    game = _wind_validation_game(rack=[RED_TURTLE])
    before = snapshot(game)
    with pytest.raises(TypeError):
        game.play_wind_tile(0, None, None)
    assert snapshot(game) == before


def test_play_wind_tile_rejects_non_wind_board_source_tile():
    board = Board()
    board.seed((4, 4), WIND_TILE)
    alice = Player("Alice", pool=[NAVY_TURTLE], rack=[WIND_TILE])
    game = Game(board, [alice, Player("Bob")], 0)
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.play_wind_tile(0, (4, 4), (4, 5))
    assert snapshot(game) == before


def test_play_wind_tile_rejects_non_wind_tile():
    game = _wind_validation_game()
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.play_wind_tile(1, (4, 4), (4, 5))
    assert snapshot(game) == before


def test_play_wind_tile_rejects_empty_board():
    board = Board()
    game = Game(board, [Player("Alice", rack=[WIND_TILE]), Player("Bob")], 0)
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.play_wind_tile(0, (4, 4), (4, 5))
    assert snapshot(game) == before


@pytest.mark.parametrize(
    ("source", "dest"),
    [
        ((4, 4), (4, 4)),
        ((4, 4), (4, 6)),
        ((4, 4), (5, 5)),
        ((4, 5), (4, 4)),
        ((4, 4), (4, 9)),
        ((4, 4), (-1, 4)),
        ((3, 3), (3, 4)),
    ],
)
def test_play_wind_tile_rejects_illegal_shift(source, dest):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    board.seed((4, 5), NAVY_BIRD)
    alice = Player("Alice", pool=[NAVY_TURTLE], rack=[WIND_TILE])
    game = Game(board, [alice, Player("Bob")], 0)
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.play_wind_tile(0, source, dest)
    assert snapshot(game) == before


@pytest.mark.parametrize(
    ("payment", "sunstones", "halfstones"),
    [
        (Payment.SUNSTONE, 0, 2),
        (Payment.HALFSTONES, 2, 1),
    ],
)
def test_play_wind_tile_rejects_unaffordable_payment_unchanged(
    payment, sunstones, halfstones
):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE],
        rack=[RED_TURTLE, WIND_TILE],
        sunstones=sunstones,
        halfstones=halfstones,
    )
    game = Game(board, [alice, Player("Bob")], 0)
    game.place_tile(0, (4, 5))
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.play_wind_tile(0, (4, 4), (3, 4), payment=payment)
    assert snapshot(game) == before


def _wind_played_game(
    player_count=2, *, sunstones=3, halfstones=0, rack=None, pool=None
):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=list(pool) if pool is not None else [NAVY_TURTLE],
        rack=list(rack) if rack is not None else [WIND_TILE],
        sunstones=sunstones,
        halfstones=halfstones,
    )
    others = [Player(f"P{i}", rack=[RED_TURTLE]) for i in range(1, player_count)]
    game = Game(board, [alice, *others], 0)
    assert game.play_wind_tile(0, (4, 4), (4, 5)) is None
    return game


def _bob_before_first_move_game(*, sunstones=3, bob_rack=None, bob_pool=None):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[NAVY_TURTLE], rack=[WIND_TILE, RED_TURTLE])
    bob = Player(
        "Bob",
        pool=list(bob_pool) if bob_pool is not None else [],
        rack=list(bob_rack) if bob_rack is not None else [RED_TURTLE],
        sunstones=sunstones,
    )
    game = Game(board, [alice, bob], 0)
    assert game.play_wind_tile(0, (4, 4), (4, 5)) is None
    game.end_turn()
    assert game.current_player is bob
    return game


def test_can_buy_back_wind_true_when_conditions_met():
    game = _wind_played_game(sunstones=3)
    assert game.game_over is False
    assert game.wind_discard_pile == [WIND_TILE]
    assert len(game.current_player.rack) < 5
    assert game.current_player.sunstones == 3
    assert game.can_buy_back_wind() is True


def test_can_buy_back_wind_false_when_game_over():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[], rack=[WIND_TILE], sunstones=3)
    game = Game(board, [alice, Player("Bob")], 0)
    game.play_wind_tile(0, (4, 4), (4, 5))
    assert game.game_over is True
    assert game.wind_discard_pile == [WIND_TILE]
    assert len(alice.rack) < 5
    assert alice.sunstones == 3
    assert game.can_buy_back_wind() is False


def test_can_buy_back_wind_false_when_discard_pile_empty():
    alice = Player("Alice", pool=[NAVY_TURTLE], rack=[RED_TURTLE], sunstones=3)
    game = Game(Board(), [alice, Player("Bob")], 0)
    assert game.wind_discard_pile == []
    assert game.can_buy_back_wind() is False


def test_can_buy_back_wind_false_when_rack_is_full():
    game = _bob_before_first_move_game(
        sunstones=3, bob_rack=[RED_TURTLE] * 5, bob_pool=[]
    )
    assert game.wind_discard_pile == [WIND_TILE]
    assert len(game.current_player.rack) == 5
    assert game.current_player.sunstones == 3
    assert game.can_buy_back_wind() is False


def test_can_buy_back_wind_false_when_sunstones_insufficient():
    game = _wind_played_game(sunstones=2)
    assert game.wind_discard_pile == [WIND_TILE]
    assert len(game.current_player.rack) < 5
    assert game.current_player.sunstones == 2
    assert game.can_buy_back_wind() is False


@pytest.mark.parametrize(
    ("player_count", "sunstones", "expected"),
    [(2, 3, True), (2, 2, False), (3, 3, True), (3, 2, False), (4, 2, True), (4, 1, False)],
)
def test_can_buy_back_wind_uses_player_count_cost(player_count, sunstones, expected):
    game = _wind_played_game(player_count=player_count, sunstones=sunstones)
    assert game.can_buy_back_wind() is expected


@pytest.mark.parametrize(
    ("player_count", "expected_cost"),
    [(2, 3), (3, 3), (4, 2)],
)
def test_buy_back_wind_deducts_cost_and_appends_tile(player_count, expected_cost):
    game = _wind_played_game(
        player_count=player_count,
        sunstones=5,
        halfstones=4,
        rack=[WIND_TILE, RED_TURTLE],
    )
    alice = game.current_player
    assert alice.rack == [RED_TURTLE]

    assert game.buy_back_wind() is None

    assert alice.sunstones == 5 - expected_cost
    assert alice.halfstones == 4
    assert alice.rack == [RED_TURTLE, WIND_TILE]
    assert game.wind_discard_pile == []


def test_buy_back_before_first_move_leaves_turn_untouched():
    game = _bob_before_first_move_game(
        sunstones=5, bob_rack=[RED_TURTLE], bob_pool=[]
    )
    bob = game.current_player
    assert bob.sunstones == 3
    before_placements = game._turn_placements
    before_free = game._free_moves
    assert before_placements == 0
    assert game.is_next_move_free is True

    assert game.buy_back_wind() is None

    assert bob.rack == [RED_TURTLE, WIND_TILE]
    assert game.wind_discard_pile == []
    assert bob.sunstones == 0
    assert game._turn_placements == before_placements
    assert game._free_moves == before_free
    assert game.is_next_move_free is True


def test_buy_back_between_moves_and_bought_tile_played_later_in_turn():
    game = _wind_played_game(
        sunstones=3, rack=[WIND_TILE, RED_TURTLE], pool=[NAVY_TURTLE]
    )
    alice = game.current_player
    assert alice.rack == [RED_TURTLE]
    assert game.is_next_move_free is True

    assert game.buy_back_wind() is None
    assert alice.rack == [RED_TURTLE, WIND_TILE]
    assert alice.sunstones == 0
    assert game.is_next_move_free is True
    assert game._turn_placements == 1

    assert game.place_tile(0, (4, 6)) == Award(0, 0)
    assert alice.sunstones == 0
    assert game._free_moves == 0
    assert game._turn_placements == 2
    assert game.is_next_move_free is False


def test_buy_back_can_repeat_in_one_turn():
    game = _wind_played_game(
        sunstones=6, rack=[WIND_TILE, WIND_TILE], pool=[NAVY_TURTLE]
    )
    alice = game.current_player
    assert game.play_wind_tile(0, (4, 5), (4, 6)) is None
    assert game.wind_discard_pile == [WIND_TILE, WIND_TILE]
    assert game._turn_placements == 2
    assert game._free_moves == 1

    assert game.buy_back_wind() is None
    assert game.buy_back_wind() is None

    assert alice.sunstones == 0
    assert alice.rack == [WIND_TILE, WIND_TILE]
    assert game.wind_discard_pile == []
    assert game._turn_placements == 2
    assert game._free_moves == 1


def test_buy_back_does_not_consume_or_add_granted_free_move():
    game = _wind_played_game(sunstones=3)
    assert game._free_moves == 1
    assert game.is_next_move_free is True

    assert game.buy_back_wind() is None

    assert game._free_moves == 1
    assert game.is_next_move_free is True
    assert game._turn_placements == 1


def test_buy_back_after_move_keeps_is_next_move_free_false():
    game = _wind_played_game(
        sunstones=3, rack=[WIND_TILE, RED_TURTLE], pool=[NAVY_TURTLE]
    )
    alice = game.current_player
    assert game.place_tile(0, (4, 6)) == Award(0, 0)
    assert game._free_moves == 0
    assert game._turn_placements == 2
    assert game.is_next_move_free is False
    assert game.wind_discard_pile == [WIND_TILE]

    assert game.buy_back_wind() is None

    assert game._free_moves == 0
    assert game._turn_placements == 2
    assert game.is_next_move_free is False
    assert alice.rack == [WIND_TILE]


def test_bought_wind_tile_can_be_played_immediately():
    game = _wind_played_game(sunstones=3)
    alice = game.current_player
    assert game.buy_back_wind() is None
    assert alice.rack == [WIND_TILE]
    assert game.wind_discard_pile == []

    assert game.play_wind_tile(0, (4, 5), (4, 6)) is None

    assert game.board.tile_at((4, 6)) is RED_BIRD
    assert alice.rack == []
    assert game.wind_discard_pile == [WIND_TILE]
    assert game._turn_placements == 2
    assert game._free_moves == 1


def test_bought_wind_tile_saved_across_turn_end_counts_toward_refill_limit():
    game = _wind_played_game(
        sunstones=3,
        rack=[WIND_TILE, RED_TURTLE, NAVY_BIRD, RED_BIRD, NAVY_TURTLE],
        pool=[NAVY_TURTLE],
    )
    alice = game.current_player
    assert game.buy_back_wind() is None
    alice_pool_before = list(alice.pool)
    assert alice.rack == [RED_TURTLE, NAVY_BIRD, RED_BIRD, NAVY_TURTLE, WIND_TILE]
    assert len(alice.rack) == 5

    game.end_turn()

    assert alice.rack == [RED_TURTLE, NAVY_BIRD, RED_BIRD, NAVY_TURTLE, WIND_TILE]
    assert alice.pool == alice_pool_before
    assert WIND_TILE in alice.rack


def test_buy_back_rejects_game_over():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[], rack=[WIND_TILE], sunstones=3)
    game = Game(board, [alice, Player("Bob")], 0)
    game.play_wind_tile(0, (4, 4), (4, 5))
    assert game.game_over is True
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.buy_back_wind()
    assert snapshot(game) == before


def test_buy_back_rejects_empty_discard_pile_unchanged():
    alice = Player("Alice", pool=[NAVY_TURTLE], rack=[RED_TURTLE], sunstones=3)
    game = Game(Board(), [alice, Player("Bob")], 0)
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.buy_back_wind()
    assert snapshot(game) == before


def test_buy_back_rejects_full_rack_unchanged():
    game = _bob_before_first_move_game(
        sunstones=3, bob_rack=[RED_TURTLE] * 5, bob_pool=[]
    )
    bob = game.current_player
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.buy_back_wind()
    assert snapshot(game) == before
    assert len(bob.rack) == 5
    assert bob.sunstones == 3
    assert game.wind_discard_pile == [WIND_TILE]


@pytest.mark.parametrize("player_count,cost", [(2, 3), (3, 3), (4, 2)])
def test_buy_back_rejects_insufficient_sunstones_unchanged(player_count, cost):
    game = _wind_played_game(
        player_count=player_count, sunstones=cost - 1, halfstones=10
    )
    alice = game.current_player
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.buy_back_wind()
    assert snapshot(game) == before
    assert alice.sunstones == cost - 1
    assert alice.halfstones == 10
    assert game.wind_discard_pile == [WIND_TILE]


def test_buy_back_uses_sunstones_only_not_halfstones():
    game = _wind_played_game(sunstones=2, halfstones=10)
    alice = game.current_player
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.buy_back_wind()
    assert snapshot(game) == before
    assert alice.sunstones == 2
    assert alice.halfstones == 10
    assert game.wind_discard_pile == [WIND_TILE]


def test_mid_turn_sunstones_above_three_spent_on_buy_back_before_clamp():
    game = _wind_played_game(sunstones=5, halfstones=0)
    alice = game.current_player
    assert game.buy_back_wind() is None
    assert alice.sunstones == 2
    assert game.wind_discard_pile == []

    game.end_turn()

    assert alice.sunstones == 2


def test_clamped_sunstones_after_turn_end_spent_on_one_buy_back():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice", pool=[NAVY_TURTLE], rack=[WIND_TILE, RED_TURTLE], sunstones=5
    )
    bob = Player("Bob", rack=[RED_TURTLE], sunstones=5)
    game = Game(board, [alice, bob], 0)
    game.play_wind_tile(0, (4, 4), (4, 5))
    game.end_turn()
    assert game.current_player is bob
    assert bob.sunstones == 3
    assert game.buy_back_wind() is None
    assert bob.sunstones == 0
    assert bob.rack == [RED_TURTLE, WIND_TILE]
    before_attempt = snapshot(game)
    with pytest.raises(ValueError):
        game.buy_back_wind()
    assert snapshot(game) == before_attempt


def test_four_player_clamped_sunstones_leaves_one_after_buy_back():
    game = _wind_played_game(player_count=4, sunstones=5, rack=[WIND_TILE])
    game.players[1].sunstones = 5
    game.end_turn()
    player = game.current_player
    assert player is game.players[1]
    assert player.sunstones == 3
    assert game.wind_discard_pile == [WIND_TILE]

    assert game.buy_back_wind() is None

    assert player.sunstones == 1
    assert player.rack == [RED_TURTLE, WIND_TILE]
    assert game.wind_discard_pile == []


def test_exchange_raises_game_over_before_other_validation():
    alice = Player("Alice", pool=[], rack=[RED_BIRD])
    game = Game(Board(), [alice, Player("Bob")], 0, rng=FixedShuffleRandom())
    game.place_tile(0, (4, 4))
    assert game.game_over is True
    before = snapshot(game)
    with pytest.raises(ValueError):
        game.exchange_tiles("bad", payment="sunstone")
    with pytest.raises(ValueError):
        game.exchange_tiles([0])
    assert snapshot(game) == before


def test_undo_placement_restores_board_rack_stones_counters_and_player():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[WIND_TILE],
        rack=[RED_TURTLE, NAVY_TURTLE],
        sunstones=2,
        halfstones=2,
    )
    bob = Player("Bob", pool=[WIND_TILE], rack=[NAVY_BIRD])
    game = Game(board, [alice, bob], 0)
    before = snapshot(game)
    original_board = game.board
    assert game.can_undo is False
    assert game.undo() is False
    assert snapshot(game) == before

    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    assert game.can_undo is True
    assert game.undo() is True
    assert snapshot(game) == before
    assert game.board is original_board
    assert game.players[0] is alice
    assert game.players[1] is bob
    assert game.current_player is alice
    assert game.can_undo is False
    assert game.undo() is False


def test_undo_placement_restores_awarded_stones_and_refunded_payment():
    board = Board()
    board.seed((1, 0), RED_BIRD)
    board.seed((0, 1), RED_TURTLE)
    alice = Player(
        "Alice",
        pool=[WIND_TILE],
        rack=[RED_BIRD, NAVY_BIRD],
        sunstones=2,
    )
    game = Game(board, [alice, Player("Bob")], 0)
    assert game.place_tile(0, (1, 1)) == Award(1, 1)
    assert game.place_tile(0, (1, 2), payment=Payment.SUNSTONE) == Award(0, 0)
    assert alice.sunstones == 2
    assert alice.halfstones == 1
    assert game.undo() is True
    assert alice.rack == [NAVY_BIRD]
    assert alice.sunstones == 3
    assert alice.halfstones == 1
    assert game.board.tile_at((1, 2)) is None
    assert game._turn_placements == 1
    assert game.undo() is True
    assert alice.rack == [RED_BIRD, NAVY_BIRD]
    assert alice.sunstones == 2
    assert alice.halfstones == 0
    assert game.board.tile_at((1, 1)) is None
    assert game._turn_placements == 0


def test_repeated_undo_returns_to_empty_opening_board():
    players = [
        Player("Alice", rack=[RED_BIRD, NAVY_TURTLE], pool=[WIND_TILE]),
        Player("Bob", rack=[NAVY_BIRD, RED_TURTLE], pool=[WIND_TILE]),
    ]
    game = Game(Board(), players, 0)
    game.place_tile(0, (4, 4))
    game.end_turn()
    game.place_tile(0, (4, 5))
    game.end_turn()
    assert game.can_undo is True
    assert game.undo() is True
    assert game.current_player is players[1]
    assert game.board.tile_at((4, 5)) is None
    assert game.board.tile_at((4, 4)) is RED_BIRD
    assert game.undo() is True
    assert game.current_player is players[0]
    assert game.board.tile_at((4, 4)) is None
    assert game.is_opening_move is True
    assert game.can_undo is False


def test_illegal_action_attempt_does_not_change_history():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_BIRD, RED_TURTLE])
    game = Game(board, [alice, Player("Bob")], 0)
    game.place_tile(0, (4, 5))
    with pytest.raises(ValueError):
        game.place_tile(0, (8, 8))
    assert game.undo() is True
    assert game.board.tile_at((4, 5)) is None
    assert alice.rack == [NAVY_BIRD, RED_TURTLE]
    assert game.can_undo is False


def test_grant_free_move_does_not_add_undo_step():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_BIRD, RED_TURTLE])
    game = Game(board, [alice, Player("Bob")], 0)
    game.grant_free_move()
    assert game.can_undo is False
    assert game.undo() is False
    game.place_tile(0, (4, 5))
    game.grant_free_move()
    assert game.undo() is True
    assert game._free_moves == 1
    assert game.board.tile_at((4, 5)) is None
    assert game.can_undo is False


@pytest.mark.parametrize("reason", ["immediate", "forced_pass", "timeout"])
def test_undo_unavailable_after_game_outcome(reason):
    if reason == "immediate":
        alice = Player("Alice", pool=[], rack=[RED_BIRD])
        game = Game(Board(), [alice, Player("Bob")], 0)
        game.place_tile(0, (4, 4))
    elif reason == "forced_pass":
        board = Board()
        board.seed((4, 4), RED_BIRD)
        game = Game(
            board,
            [Player("Alice", rack=[NAVY_TURTLE]),
             Player("Bob", rack=[NAVY_TURTLE, NAVY_TURTLE])],
            0,
        )
        game.end_turn()
    else:
        board = Board()
        board.seed((4, 4), RED_BIRD)
        alice = Player("Alice", rack=[NAVY_TURTLE])
        game = Game(
            board,
            [alice, Player("Bob", rack=[NAVY_TURTLE])],
            0,
            clock=ChessClock(ChessPreset.BULLET),
            time_source=lambda: 1000.0,
        )
        game._clock._anchor = 0.0
        game.update_clock()
    assert game.game_over is True
    before = snapshot(game)
    assert game.can_undo is False
    assert game.undo() is False
    assert snapshot(game) == before


def test_undo_restores_wind_play_and_discard_pile():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE],
        rack=[WIND_TILE, RED_TURTLE],
        sunstones=2,
    )
    game = Game(board, [alice, Player("Bob")], 0)
    game.play_wind_tile(0, (4, 4), (4, 5))
    assert game.board.tile_at((4, 4)) is None
    assert game.board.tile_at((4, 5)) is RED_BIRD
    assert game.wind_discard_pile == [WIND_TILE]
    assert game._free_moves == 1
    assert game.undo() is True
    assert game.board.tile_at((4, 4)) is RED_BIRD
    assert game.board.tile_at((4, 5)) is None
    assert game.wind_discard_pile == []
    assert alice.rack == [WIND_TILE, RED_TURTLE]
    assert game._free_moves == 0
    assert game._turn_placements == 0


def test_undo_exchange_restores_rack_pool_order_and_payment():
    alice = Player(
        "Alice",
        pool=[YELLOW_TURTLE, PURPLE_BIRD, TEAL_BIRD],
        rack=[RED_BIRD, NAVY_TURTLE],
        sunstones=2,
        halfstones=2,
    )
    board = Board()
    board.seed((4, 4), RED_BIRD)
    game = Game(board, [alice, Player("Bob")], 0, rng=random.Random(2024))
    game.place_tile(0, (4, 5))
    before = snapshot(game)
    game.exchange_tiles([0], payment=Payment.SUNSTONE)
    assert game.undo() is True
    assert snapshot(game) == before
    assert alice.rack == [NAVY_TURTLE]
    assert alice.pool == [YELLOW_TURTLE, PURPLE_BIRD, TEAL_BIRD]


def test_undo_buy_back_wind_restores_discard_position_and_sunstones():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[],
        rack=[WIND_TILE, RED_TURTLE],
        sunstones=5,
    )
    game = Game(board, [alice, Player("Bob")], 0)
    game.play_wind_tile(0, (4, 4), (4, 5))
    # Put a second wind tile below the bought one so position matters.
    other_wind = WIND_TILE
    game._wind_discard.insert(0, other_wind)
    game.grant_free_move()
    before_buy = snapshot(game)
    game.buy_back_wind()
    assert game.wind_discard_pile == [other_wind]
    assert game.undo() is True
    assert snapshot(game) == before_buy
    assert game.wind_discard_pile == [other_wind, WIND_TILE]
    assert alice.sunstones == 5


def test_undo_across_end_turn_restores_previous_player_cap_and_refill():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE],
        rack=[RED_TURTLE],
        sunstones=5,
    )
    bob = Player("Bob", pool=[], rack=[RED_BIRD])
    game = Game(board, [alice, bob], 0)
    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    assert alice.sunstones == 5
    game.end_turn()
    assert alice.sunstones == 3
    assert alice.rack == [NAVY_TURTLE]
    assert game.current_player is bob
    assert game.undo() is True
    assert game.current_player is alice
    assert alice.sunstones == 5
    assert alice.rack == [RED_TURTLE]
    assert alice.pool == [NAVY_TURTLE]
    assert game.board.tile_at((4, 5)) is None
    assert game._turn_placements == 0
    assert game._no_progress_turns == 0
    assert game._turn_had_progress is False


def test_pass_with_no_action_adds_no_undo_step():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[RED_TURTLE, NAVY_TURTLE])
    bob = Player("Bob", rack=[NAVY_BIRD])
    game = Game(board, [alice, bob], 0)
    game.place_tile(0, (4, 5))
    game.end_turn()
    game.pass_turn()
    assert game.current_player is alice
    assert game.undo() is True
    assert game.current_player is alice
    assert game.board.tile_at((4, 5)) is None
    assert game.can_undo is False


def test_undo_across_turn_timer_expiry_restores_turn_and_time():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice", pool=[WIND_TILE], rack=[RED_TURTLE], sunstones=5
    )
    bob = Player("Bob", pool=[], rack=[RED_BIRD])
    source = FakeTimeSource()
    game = Game(
        board,
        [alice, bob],
        0,
        clock=TurnTimer(),
        time_source=source,
    )
    source.advance(10)
    game.place_tile(0, (4, 5))
    source.advance(50)
    assert game.update_clock() is True
    assert game.current_player is bob
    assert game.clock.remaining_seconds == 60.0
    assert alice.sunstones == 3
    assert alice.rack == [WIND_TILE]
    assert game.undo() is True
    assert game.current_player is alice
    assert game.clock.remaining_seconds == 50.0
    assert game.clock.active_player is alice
    assert game.board.tile_at((4, 5)) is None
    assert alice.rack == [RED_TURTLE]
    assert alice.pool == [WIND_TILE]
    assert alice.sunstones == 5
    source.advance(5)
    assert game.clock.remaining_seconds == 45.0


def test_undo_restores_chess_clock_banks_and_increment():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[WIND_TILE], rack=[RED_TURTLE])
    bob = Player("Bob", rack=[RED_BIRD])
    source = FakeTimeSource()
    game = Game(
        board,
        [alice, bob],
        0,
        clock=ChessClock(ChessPreset.REGULATION),
        time_source=source,
    )
    source.advance(10)
    game.place_tile(0, (4, 5))
    source.advance(5)
    game.end_turn()
    assert game.current_player is bob
    assert game.clock.remaining_seconds == (291.0, 300.0)
    source.advance(20)
    assert game.undo() is True
    assert game.current_player is alice
    assert game.clock.remaining_seconds == (290.0, 300.0)
    assert game.clock.active_player is alice
    source.advance(3)
    assert game.clock.remaining_seconds == (287.0, 300.0)


def test_undo_exchange_with_seeded_rng_repeats_same_rack_and_pool():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[YELLOW_TURTLE, PURPLE_BIRD, TEAL_BIRD, GREEN_BIRD],
        rack=[RED_TURTLE, NAVY_BIRD, NAVY_TURTLE],
        sunstones=2,
    )
    game = Game(board, [alice, Player("Bob")], 0, rng=random.Random(2024))
    game.exchange_tiles([0])
    first_rack = list(alice.rack)
    first_pool = list(alice.pool)
    assert game.undo() is True
    game.exchange_tiles([0])
    assert alice.rack == first_rack
    assert alice.pool == first_pool


def test_undo_restores_exact_counters_flags_and_identities_after_turns():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE, GREEN_TURTLE],
        rack=[RED_TURTLE, RED_BIRD],
        sunstones=2,
        halfstones=2,
    )
    bob = Player(
        "Bob",
        pool=[],
        rack=[NAVY_TURTLE, RED_BIRD],
        sunstones=5,
    )
    game = Game(board, [alice, bob], 0)
    players_before = [game.players[0], game.players[1]]
    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    assert game.place_tile(0, (4, 6), payment=Payment.HALFSTONES) == Award(0, 0)
    assert game._turn_placements == 2
    assert game._turn_had_progress is True
    assert alice.halfstones == 0

    game.end_turn()
    game.end_turn()
    assert game.current_player is alice
    assert game._no_progress_turns == 1
    assert game._turn_placements == 0
    assert game._turn_had_progress is False

    assert game.undo() is True

    assert game.current_player is alice
    assert game.players[0] is players_before[0]
    assert game.players[1] is players_before[1]
    assert game.board.tile_at((4, 5)) is RED_TURTLE
    assert game.board.tile_at((4, 6)) is None
    assert alice.rack == [RED_BIRD]
    assert alice.pool == [NAVY_TURTLE, GREEN_TURTLE]
    assert alice.sunstones == 2
    assert alice.halfstones == 2
    assert bob.rack == [NAVY_TURTLE, RED_BIRD]
    assert bob.sunstones == 5
    assert game._turn_placements == 1
    assert game._free_moves == 0
    assert game._turn_had_progress is True
    assert game._no_progress_turns == 0


def test_illegal_action_between_completed_actions_adds_no_undo_step():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE],
        rack=[RED_TURTLE, RED_BIRD],
        halfstones=2,
    )
    game = Game(board, [alice, Player("Bob", rack=[NAVY_TURTLE])], 0)
    game.place_tile(0, (4, 5))
    with pytest.raises(ValueError):
        game.place_tile(0, (8, 8))
    game.place_tile(0, (4, 6), payment=Payment.HALFSTONES)
    with pytest.raises(ValueError):
        game.place_tile(0, (8, 7), payment=Payment.HALFSTONES)
    assert game.undo() is True
    assert game.board.tile_at((4, 5)) is RED_TURTLE
    assert game.board.tile_at((4, 6)) is None
    assert alice.rack == [RED_BIRD]
    assert alice.halfstones == 2
    assert game.can_undo is True
    assert game.undo() is True
    assert game.board.tile_at((4, 5)) is None
    assert alice.rack == [RED_TURTLE, RED_BIRD]
    assert game.can_undo is False


def test_unsnapshotable_rng_allows_actions_without_undo():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[RED_TURTLE], pool=[NAVY_TURTLE])
    game = Game(board, [alice, Player("Bob")], 0, rng=random.SystemRandom())
    game.place_tile(0, (4, 5))
    assert game.board.tile_at((4, 5)) is RED_TURTLE
    assert game.can_undo is False
    assert game.undo() is False

    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[WIND_TILE, RED_TURTLE])
    game = Game(board, [alice, Player("Bob")], 0, rng=random.SystemRandom())
    game.play_wind_tile(0, (4, 4), (4, 5))
    assert game.board.tile_at((4, 5)) is RED_BIRD
    assert game.can_undo is False

    alice = Player("Alice", rack=[RED_TURTLE], pool=[NAVY_TURTLE])
    game = Game(
        Board(), [alice, Player("Bob")], 0, rng=random.SystemRandom()
    )
    game.exchange_tiles([0])
    assert alice.rack == [NAVY_TURTLE]
    assert alice.pool == [RED_TURTLE]
    assert game.can_undo is False


def test_unsnapshotable_ai_rng_disables_undo():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[RED_TURTLE])
    game = Game(
        board,
        [alice, Player("Bob")],
        0,
        ai_rng=random.SystemRandom(),
    )
    game.place_tile(0, (4, 5))
    assert game.board.tile_at((4, 5)) is RED_TURTLE
    assert game.can_undo is False
    assert game.undo() is False
