import copy
import random

import pytest

from latice.ai import ActionKind, Difficulty, PlayerKind
from latice.board import Board
from latice.game import EndReason, Game, Payment
from latice.game_factory import SetupKind, create_game
from latice.player import Player
from latice.scoring import ScoringMode, score_placement
from latice.tiles import WIND_TILE, Color, Shape, Tile


def feather_tile(color=Color.RED):
    return Tile(color, Shape.FEATHER)


def test_ai_enums_match_spec():
    assert [member.name for member in Difficulty] == ["EASY", "NORMAL", "HARD"]
    assert [member.name for member in PlayerKind] == ["HUMAN", "COMPUTER"]
    assert [member.name for member in ActionKind] == [
        "PLACE",
        "PLAY_WIND",
        "EXCHANGE",
        "BUY_WIND",
        "END_TURN",
    ]


@pytest.mark.parametrize("difficulty", list(Difficulty))
def test_computer_opening_move_goes_on_moon(difficulty):
    player = Player(
        "Computer 1",
        pool=[feather_tile(Color.YELLOW)],
        rack=[feather_tile()],
        kind=PlayerKind.COMPUTER,
    )
    other = Player("Human", pool=[feather_tile()], rack=[feather_tile()])
    game = Game(
        Board(),
        [player, other],
        0,
        difficulty=difficulty,
        ai_rng=random.Random(1),
    )

    action = game.ai.next_action()

    assert action.kind is ActionKind.PLACE
    assert action.pos == (4, 4)
    assert action.index == 0
    action.apply(game)
    assert game.board.tile_at((4, 4)) == feather_tile()
    assert game.current_player.rack == []


def computer_game(
    players,
    board=None,
    *,
    difficulty=Difficulty.NORMAL,
    seed=1,
    mode=ScoringMode.STANDARD,
):
    game = Game(
        Board() if board is None else board,
        players,
        next(
            index
            for index, player in enumerate(players)
            if player.kind is PlayerKind.COMPUTER
        ),
        difficulty=difficulty,
        ai_rng=random.Random(seed),
        mode=mode,
    )
    return game


def drive_turn(game, max_steps=200):
    start_player = game.current_player_index
    actions = []
    while not game.game_over and game.current_player_index == start_player:
        action = game.ai.next_action()
        assert action is not None
        action.apply(game)
        actions.append(action)
        assert len(actions) < max_steps
    return actions


@pytest.mark.parametrize("setup", list(SetupKind))
@pytest.mark.parametrize("difficulty", list(Difficulty))
@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_computer_drives_full_turn_in_every_setup(setup, difficulty, player_count):
    names = [f"Computer {index + 1}" for index in range(player_count)]
    game = create_game(
        names,
        0,
        seed=42,
        setup=setup,
        kinds=[PlayerKind.COMPUTER] * player_count,
        difficulty=difficulty,
    )

    actions = drive_turn(game)

    assert actions
    assert game.game_over or game.current_player_index == 1 % player_count
    assert actions[-1].kind is ActionKind.END_TURN or game.game_over


def paid_placement_fixture(difficulty):
    board = Board()
    board.seed((4, 4), Tile(Color.RED, Shape.FEATHER))
    player = Player(
        "Computer 1",
        pool=[Tile(Color.YELLOW, Shape.TURTLE)],
        rack=[Tile(Color.RED, Shape.BIRD), Tile(Color.RED, Shape.TURTLE)],
        sunstones=1,
        halfstones=2,
        kind=PlayerKind.COMPUTER,
    )
    other = Player("Human", pool=[feather_tile()], rack=[feather_tile()])
    return computer_game([player, other], board, difficulty=difficulty)


@pytest.mark.parametrize("difficulty", [Difficulty.NORMAL, Difficulty.HARD])
def test_computer_pays_for_extra_placement_with_valid_payment(difficulty):
    game = paid_placement_fixture(difficulty)
    first = game.ai.next_action()
    assert first.kind is ActionKind.PLACE
    assert first.payment is None
    first.apply(game)
    before_sun = game.current_player.sunstones
    before_half = game.current_player.halfstones

    paid = game.ai.next_action()

    assert paid.kind is ActionKind.PLACE
    assert isinstance(paid.payment, Payment)
    paid.apply(game)
    award = score_placement(game.board, paid.pos, game.mode)
    if paid.payment is Payment.SUNSTONE:
        assert game.current_player.sunstones == before_sun - 1 + award.sunstones
        assert game.current_player.halfstones == before_half + award.halfstones
    else:
        assert paid.payment is Payment.HALFSTONES
        assert game.current_player.sunstones == before_sun + award.sunstones
        assert game.current_player.halfstones == before_half - 2 + award.halfstones


def wind_enabling_board():
    board = Board()
    board.seed((0, 0), Tile(Color.RED, Shape.FEATHER))
    board.seed((0, 1), Tile(Color.GREEN, Shape.FLOWER))
    board.seed((0, 2), Tile(Color.GREEN, Shape.TURTLE))
    board.seed((1, 1), Tile(Color.GREEN, Shape.TURTLE))
    return board


@pytest.mark.parametrize("difficulty", [Difficulty.NORMAL, Difficulty.HARD])
def test_computer_uses_free_move_after_wind(difficulty):
    player = Player(
        "Computer 1",
        pool=[feather_tile(Color.YELLOW)],
        rack=[WIND_TILE, Tile(Color.RED, Shape.FLOWER)],
        kind=PlayerKind.COMPUTER,
    )
    other = Player("Human", pool=[feather_tile()], rack=[feather_tile()])
    game = computer_game(
        [player, other], wind_enabling_board(), difficulty=difficulty
    )

    wind = game.ai.next_action()

    assert wind.kind is ActionKind.PLAY_WIND
    wind.apply(game)
    assert game.is_next_move_free
    follow_up = game.ai.next_action()
    assert follow_up.kind is ActionKind.PLACE
    assert follow_up.payment is None
    follow_up.apply(game)
    assert game.board.tile_at((0, 0)) == Tile(Color.RED, Shape.FLOWER)


@pytest.mark.parametrize("difficulty", list(Difficulty))
@pytest.mark.parametrize("seed", [0, 1, 31, 56, 86])
def test_computer_exchanges_with_no_placement_capped_by_pool(difficulty, seed):
    board = Board()
    board.seed((0, 0), Tile(Color.RED, Shape.FEATHER))
    player = Player(
        "Computer 1",
        pool=[Tile(Color.NAVY, Shape.BIRD), feather_tile(Color.YELLOW)],
        rack=[Tile(Color.GREEN, Shape.TURTLE)] * 5,
        kind=PlayerKind.COMPUTER,
    )
    other = Player("Human", pool=[feather_tile()], rack=[feather_tile()])
    game = computer_game(
        [player, other], board, difficulty=difficulty, seed=seed
    )

    action = game.ai.next_action()

    assert action.kind is ActionKind.EXCHANGE
    assert len(action.indices) <= len(player.pool)
    action.apply(game)


@pytest.mark.parametrize("difficulty", [Difficulty.NORMAL, Difficulty.HARD])
def test_computer_never_buys_wind_when_it_cannot_enable_placement(difficulty):
    board = Board()
    board.seed((4, 4), Tile(Color.RED, Shape.FEATHER))
    player = Player(
        "Computer 1",
        pool=[],
        rack=[Tile(Color.GREEN, Shape.TURTLE)],
        sunstones=5,
        kind=PlayerKind.COMPUTER,
    )
    other = Player("Human", pool=[feather_tile()], rack=[feather_tile()])
    game = computer_game([player, other], board, difficulty=difficulty)
    game._wind_discard.append(WIND_TILE)

    action = game.ai.next_action()

    assert action.kind is not ActionKind.BUY_WIND


def test_normal_buys_wind_when_purchase_enables_placement():
    player = Player(
        "Computer 1",
        pool=[Tile(Color.GREEN, Shape.TURTLE)],
        rack=[Tile(Color.RED, Shape.FLOWER)],
        sunstones=5,
        kind=PlayerKind.COMPUTER,
    )
    other = Player("Human", pool=[feather_tile()], rack=[feather_tile()])
    game = computer_game(
        [player, other],
        wind_enabling_board(),
        difficulty=Difficulty.NORMAL,
    )
    game._wind_discard.append(WIND_TILE)

    action = game.ai.next_action()

    assert action.kind is ActionKind.BUY_WIND
    action.apply(game)
    wind = game.ai.next_action()
    assert wind.kind is ActionKind.PLAY_WIND
    wind.apply(game)
    place = game.ai.next_action()
    assert place.kind is ActionKind.PLACE


@pytest.mark.parametrize("difficulty", [Difficulty.NORMAL, Difficulty.HARD])
def test_computer_buys_wind_for_immediate_win(difficulty):
    player = Player(
        "Computer 1",
        pool=[],
        rack=[Tile(Color.RED, Shape.FLOWER)],
        sunstones=5,
        kind=PlayerKind.COMPUTER,
    )
    other = Player("Human", pool=[feather_tile()], rack=[feather_tile()])
    game = computer_game(
        [player, other],
        wind_enabling_board(),
        difficulty=difficulty,
    )
    game._wind_discard.append(WIND_TILE)

    action = game.ai.next_action()
    assert action.kind is ActionKind.BUY_WIND
    action.apply(game)
    wind = game.ai.next_action()
    assert wind.kind is ActionKind.PLAY_WIND
    wind.apply(game)
    place = game.ai.next_action()
    assert place.kind is ActionKind.PLACE
    place.apply(game)

    assert game.game_over
    assert game.outcome is not None
    assert game.outcome.winner is player
    assert game.outcome.reason is EndReason.IMMEDIATE_WIN


def test_easy_never_buys_wind_even_when_purchase_enables_placement():
    player = Player(
        "Computer 1",
        pool=[],
        rack=[Tile(Color.RED, Shape.FLOWER)],
        sunstones=5,
        kind=PlayerKind.COMPUTER,
    )
    other = Player("Human", pool=[feather_tile()], rack=[feather_tile()])
    game = computer_game(
        [player, other],
        wind_enabling_board(),
        difficulty=Difficulty.EASY,
    )
    game._wind_discard.append(WIND_TILE)

    action = game.ai.next_action()

    assert action.kind is ActionKind.END_TURN


@pytest.mark.parametrize("difficulty", [Difficulty.NORMAL, Difficulty.HARD])
def test_computer_never_plays_wind_when_no_placement_enabled(difficulty):
    board = Board()
    board.seed((4, 4), Tile(Color.RED, Shape.FEATHER))
    player = Player(
        "Computer 1",
        pool=[Tile(Color.YELLOW, Shape.TURTLE)],
        rack=[WIND_TILE, Tile(Color.GREEN, Shape.TURTLE)],
        kind=PlayerKind.COMPUTER,
    )
    other = Player("Human", pool=[feather_tile()], rack=[feather_tile()])
    game = computer_game([player, other], board, difficulty=difficulty)

    action = game.ai.next_action()

    assert action.kind is not ActionKind.PLAY_WIND
    assert action.kind is not ActionKind.BUY_WIND


@pytest.mark.parametrize("difficulty", list(Difficulty))
def test_kiddie_computer_makes_one_move_and_never_plays_wind(difficulty):
    board = Board()
    board.seed((4, 4), Tile(Color.RED, Shape.FEATHER))
    player = Player(
        "Computer 1",
        pool=[Tile(Color.RED, Shape.BIRD), Tile(Color.GREEN, Shape.TURTLE)],
        rack=[WIND_TILE, Tile(Color.RED, Shape.BIRD)],
        kind=PlayerKind.COMPUTER,
    )
    other = Player("Human", pool=[feather_tile()], rack=[feather_tile()])
    game = computer_game(
        [player, other],
        board,
        difficulty=difficulty,
        mode=ScoringMode.KIDDIE,
    )

    actions = drive_turn(game)

    moves = [action for action in actions if action.kind is not ActionKind.END_TURN]
    assert len(moves) == 1
    assert all(
        action.kind not in (ActionKind.PLAY_WIND, ActionKind.BUY_WIND)
        for action in actions
    )
    assert game.game_over or game.current_player_index == 1


def test_easy_makes_random_legal_free_placement_without_paying():
    game = paid_placement_fixture(Difficulty.EASY)
    first = game.ai.next_action()

    assert first.kind is ActionKind.PLACE
    assert first.payment is None
    legal = {
        (index, pos)
        for index, tile in enumerate(game.current_player.rack)
        for pos in game.board.empty_squares()
        if game.board.can_place(tile, pos)
    }
    assert (first.index, first.pos) in legal
    first.apply(game)

    next_action = game.ai.next_action()

    assert next_action.kind is ActionKind.END_TURN


def test_normal_takes_best_immediate_award_placement():
    board = Board()
    board.seed((4, 3), Tile(Color.RED, Shape.FEATHER))
    board.seed((4, 5), Tile(Color.RED, Shape.BIRD))
    player = Player(
        "Computer 1",
        pool=[Tile(Color.YELLOW, Shape.TURTLE)],
        rack=[Tile(Color.RED, Shape.TURTLE)],
        kind=PlayerKind.COMPUTER,
    )
    other = Player("Human", pool=[feather_tile()], rack=[feather_tile()])
    game = computer_game([player, other], board, difficulty=Difficulty.NORMAL)

    action = game.ai.next_action()

    assert action.kind is ActionKind.PLACE
    assert action.pos == (4, 4)


def hard_position_fixture():
    board = Board()
    board.seed((1, 1), Tile(Color.YELLOW, Shape.DOLPHIN))
    board.seed((1, 0), Tile(Color.GREEN, Shape.TURTLE))
    player = Player(
        "Computer 1",
        pool=[],
        rack=[
            Tile(Color.TEAL, Shape.FLOWER),
            Tile(Color.GREEN, Shape.FLOWER),
        ],
        sunstones=1,
        halfstones=2,
        kind=PlayerKind.COMPUTER,
    )
    other = Player("Human", pool=[], rack=[Tile(Color.YELLOW, Shape.TURTLE)])
    return [player, other], board


def test_normal_picks_immediate_award_in_hard_fixture():
    players, board = hard_position_fixture()
    game = computer_game(players, board, difficulty=Difficulty.NORMAL)

    action = game.ai.next_action()

    assert action.kind is ActionKind.PLACE
    assert action.index == 1
    assert action.pos == (0, 0)


def test_hard_takes_best_resulting_position_over_immediate_award():
    players, board = hard_position_fixture()
    game = computer_game(players, board, difficulty=Difficulty.HARD, seed=3)

    action = game.ai.next_action()

    assert action.kind is ActionKind.PLACE
    assert action.index == 1
    assert action.pos == (2, 0)


def test_hard_wind_heavy_decision_bounds_deepcopy_work(monkeypatch):
    board = Board()
    red_turtle = Tile(Color.RED, Shape.TURTLE)
    for row in range(1, 6):
        for col in range(8):
            board.seed((row, col), red_turtle)
    unplaceable = [
        Tile(Color.GREEN, Shape.FEATHER),
        Tile(Color.TEAL, Shape.DOLPHIN),
    ]
    player = Player(
        "Computer 1",
        pool=list(unplaceable),
        rack=[WIND_TILE, WIND_TILE, WIND_TILE, *unplaceable],
        sunstones=1,
        halfstones=2,
        kind=PlayerKind.COMPUTER,
    )
    other = Player("Human", pool=[feather_tile()], rack=[feather_tile()])
    game = computer_game([player, other], board, difficulty=Difficulty.HARD)
    game._turn_placements = 1
    original_deepcopy = copy.deepcopy
    calls = 0

    def counting_deepcopy(value, *args, **kwargs):
        nonlocal calls
        calls += 1
        return original_deepcopy(value, *args, **kwargs)

    monkeypatch.setattr(copy, "deepcopy", counting_deepcopy)
    rng_state = game._rng.getstate()

    action = game.ai.next_action()

    assert action is not None
    assert calls <= 60
    assert game._rng.getstate() == rng_state


def test_seeded_game_repeats_computer_action_sequence():
    def run(seed):
        game = create_game(
            ["Computer 1", "Computer 2"],
            0,
            seed=seed,
            kinds=[PlayerKind.COMPUTER, PlayerKind.COMPUTER],
            difficulty=Difficulty.HARD,
        )
        actions = []
        while not game.game_over and len(actions) < 12:
            action = game.ai.next_action()
            assert action is not None
            action.apply(game)
            actions.append(action)
        return actions

    assert run(99) == run(99)


def test_undo_restores_computer_rng_and_repeats_choice():
    player = Player(
        "Computer 1",
        pool=[feather_tile(Color.YELLOW)],
        rack=[
            feather_tile(Color.RED),
            Tile(Color.RED, Shape.TURTLE),
        ],
        kind=PlayerKind.COMPUTER,
    )
    other = Player("Human", pool=[feather_tile()], rack=[feather_tile()])
    game = Game(
        Board(),
        [player, other],
        0,
        difficulty=Difficulty.EASY,
        ai_rng=random.Random(7),
    )

    first = game.ai.next_action()
    assert first is not None
    first.apply(game)
    assert game.can_undo is True
    assert game.undo() is True
    assert game.can_undo is False
    assert game.board.empty_squares() == [
        (row, col) for row in range(9) for col in range(9)
    ]

    second = game.ai.next_action()
    assert second == first
    second.apply(game)
    assert game.board.tile_at(first.pos) == Tile(Color.RED, Shape.TURTLE)
    assert player.rack == [feather_tile(Color.RED)]


def test_hard_lookahead_leaves_real_game_state_and_history_unchanged(monkeypatch):
    game = create_game(
        ["Human", "Computer 1"],
        0,
        seed=5,
        kinds=[PlayerKind.HUMAN, PlayerKind.COMPUTER],
        difficulty=Difficulty.HARD,
    )
    human = game.current_player
    index = next(i for i, tile in enumerate(human.rack) if not tile.is_wind)
    game.place_tile(index, (4, 4))
    game.end_turn()
    assert game.current_player.kind is PlayerKind.COMPUTER
    depth = len(game._history)
    board_tiles = dict(game._board._tiles)
    players_state = [
        (list(member.rack), list(member.pool), member.sunstones, member.halfstones)
        for member in game.players
    ]
    counters = (
        game._current_index,
        game._turn_placements,
        game._free_moves,
        game._turn_had_progress,
        game._no_progress_turns,
    )
    original_deepcopy = copy.deepcopy
    calls = 0

    def counting_deepcopy(value, *args, **kwargs):
        nonlocal calls
        calls += 1
        return original_deepcopy(value, *args, **kwargs)

    monkeypatch.setattr(copy, "deepcopy", counting_deepcopy)
    rng_state = game._rng.getstate()

    action = game.ai.next_action()

    assert action is not None
    assert calls > 0
    assert game._rng.getstate() == rng_state
    assert dict(game._board._tiles) == board_tiles
    assert [
        (list(member.rack), list(member.pool), member.sunstones, member.halfstones)
        for member in game.players
    ] == players_state
    assert (
        game._current_index,
        game._turn_placements,
        game._free_moves,
        game._turn_had_progress,
        game._no_progress_turns,
    ) == counters
    assert len(game._history) == depth
    assert game.can_undo is True


def test_deepcopy_has_no_undo_history_and_does_not_share_real_history():
    board = Board()
    board.seed((4, 4), feather_tile(Color.RED))
    player = Player(
        "Computer 1",
        pool=[Tile(Color.YELLOW, Shape.BIRD)],
        rack=[Tile(Color.RED, Shape.BIRD), Tile(Color.RED, Shape.TURTLE)],
        sunstones=1,
    )
    game = Game(board, [player, Player("Human")], 0)
    game.place_tile(0, (4, 5))
    depth = len(game._history)
    assert depth == 1
    assert game.can_undo is True

    rng_state = game._rng.getstate()
    clone = copy.deepcopy(game)
    assert clone._history is None
    assert clone.can_undo is False
    assert clone.undo() is False
    clone.place_tile(0, (4, 6), payment=Payment.SUNSTONE)
    assert clone.can_undo is False
    assert clone.undo() is False
    assert len(game._history) == depth
    assert game.can_undo is True
    assert game.board.tile_at((4, 6)) is None
    assert game._rng.getstate() == rng_state


def test_unsnapshotable_ai_rng_skips_checkpoint_and_still_chooses_action():
    player = Player(
        "Computer 1",
        pool=[feather_tile(Color.YELLOW)],
        rack=[feather_tile()],
        kind=PlayerKind.COMPUTER,
    )
    other = Player("Human", pool=[feather_tile()], rack=[feather_tile()])
    game = Game(
        Board(),
        [player, other],
        0,
        difficulty=Difficulty.EASY,
        ai_rng=random.SystemRandom(),
    )

    action = game.ai.next_action()

    assert action is not None
    assert game.ai._rng_before_decision is None
    action.apply(game)
    assert game.can_undo is False
    assert game.undo() is False
