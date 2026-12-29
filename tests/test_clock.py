import pytest

from latice.board import Board
from latice.clock import ChessClock, ChessPreset, TurnTimer
from latice.game import EndReason, Game, Outcome
from latice.player import Player
from latice.scoring import Award, ScoringMode
from latice.tiles import WIND_TILE, Color, Shape, Tile

RED_BIRD = Tile(Color.RED, Shape.BIRD)
RED_TURTLE = Tile(Color.RED, Shape.TURTLE)
NAVY_BIRD = Tile(Color.NAVY, Shape.BIRD)
NAVY_TURTLE = Tile(Color.NAVY, Shape.TURTLE)


class FakeTimeSource:
    def __init__(self, start=0.0):
        self.value = start
        self.reads = 0

    def __call__(self):
        self.reads += 1
        return self.value

    def advance(self, seconds):
        self.value += seconds


def make_players(*names):
    return [Player(name) for name in (names or ("Alice", "Bob"))]


def test_chess_preset_values_and_timer_duration():
    assert [member.name for member in ChessPreset] == [
        "REGULATION",
        "BLITZ",
        "BULLET",
    ]
    assert (
        ChessPreset.REGULATION.initial_seconds,
        ChessPreset.REGULATION.increment_seconds,
    ) == (300, 6)
    assert (
        ChessPreset.BLITZ.initial_seconds,
        ChessPreset.BLITZ.increment_seconds,
    ) == (180, 5)
    assert (
        ChessPreset.BULLET.initial_seconds,
        ChessPreset.BULLET.increment_seconds,
    ) == (90, 4)
    assert TurnTimer().duration_seconds == 60


def test_clocks_before_attachment_expose_full_budget_and_idle_state():
    timer = TurnTimer()
    assert timer.active_player is None
    assert timer.active_player_index is None
    assert timer.is_running is False
    assert timer.expired_player is None
    assert timer.increment_seconds is None
    assert timer.remaining_seconds == 60.0

    chess = ChessClock(ChessPreset.REGULATION)
    assert chess.preset is ChessPreset.REGULATION
    assert chess.active_player is None
    assert chess.active_player_index is None
    assert chess.is_running is False
    assert chess.expired_player is None
    assert chess.increment_seconds == 6
    assert chess.remaining_seconds == (300.0, 300.0)


@pytest.mark.parametrize(
    "preset",
    ["REGULATION", "blitz", 300, (300, 6), None, True, False, object()],
)
def test_chess_clock_rejects_non_enum_preset(preset):
    with pytest.raises(TypeError):
        ChessClock(preset)


@pytest.mark.parametrize(
    "clock", ["clock", 42, object(), True, ChessPreset.REGULATION]
)
def test_game_rejects_invalid_clock_type(clock):
    with pytest.raises(TypeError):
        Game(Board(), make_players(), 0, clock=clock)


@pytest.mark.parametrize("time_source", [0, "clock", object(), True])
def test_game_rejects_non_callable_time_source(time_source):
    with pytest.raises(TypeError):
        Game(
            Board(),
            make_players(),
            0,
            clock=TurnTimer(),
            time_source=time_source,
        )


def test_game_rejects_non_callable_time_source_without_clock():
    with pytest.raises(TypeError):
        Game(Board(), make_players(), 0, time_source=0)


def test_game_rejects_orphan_time_source():
    with pytest.raises(ValueError):
        Game(Board(), make_players(), 0, time_source=FakeTimeSource())


@pytest.mark.parametrize("player_count", [1, 3, 4])
def test_game_rejects_chess_clock_outside_two_players(player_count):
    players = [Player(f"P{i}") for i in range(player_count)]
    with pytest.raises(ValueError):
        Game(Board(), players, 0, clock=ChessClock(ChessPreset.BLITZ))


@pytest.mark.parametrize("player_count", [2, 3, 4])
def test_game_accepts_turn_timer_with_two_to_four_players(player_count):
    players = [Player(f"P{i}") for i in range(player_count)]
    game = Game(Board(), players, 0, clock=TurnTimer(), time_source=FakeTimeSource())
    assert game.clock is not None


def test_game_accepts_clock_and_time_source_positionally_after_mode():
    clock = TurnTimer()
    source = FakeTimeSource()
    game = Game(
        Board(),
        make_players(),
        0,
        None,
        ScoringMode.STANDARD,
        clock,
        source,
    )
    assert game.clock is clock
    assert source.reads == 1


def test_failed_construction_leaves_clock_untouched_and_reads_no_time():
    clock = ChessClock(ChessPreset.REGULATION)
    source = FakeTimeSource()
    before = (
        clock.active_player,
        clock.active_player_index,
        clock.is_running,
        clock.expired_player,
        clock.remaining_seconds,
    )
    with pytest.raises(ValueError):
        Game(
            Board(),
            [Player("P0"), Player("P1"), Player("P2")],
            0,
            clock=clock,
            time_source=source,
        )
    assert source.reads == 0
    assert (
        clock.active_player,
        clock.active_player_index,
        clock.is_running,
        clock.expired_player,
        clock.remaining_seconds,
    ) == before


def test_failed_construction_validation_precedes_time_read():
    clock = TurnTimer()
    source = FakeTimeSource()
    with pytest.raises(ValueError):
        Game(Board(), make_players(), 5, clock=clock, time_source=source)
    assert source.reads == 0
    assert clock.is_running is False
    assert clock.active_player is None


def test_attach_starts_timer_at_first_player_with_one_reading():
    source = FakeTimeSource(1000.0)
    clock = TurnTimer()
    game = Game(Board(), make_players(), 1, clock=clock, time_source=source)
    assert game.clock is clock
    assert source.reads == 1
    assert clock.is_running is True
    assert clock.active_player is game.players[1]
    assert clock.active_player_index == 1
    assert clock.expired_player is None
    assert clock.remaining_seconds == 60.0


def test_attach_starts_chess_clock_with_full_banks_and_integer_reading():
    source = FakeTimeSource(50)
    clock = ChessClock(ChessPreset.BULLET)
    game = Game(Board(), make_players(), 0, clock=clock, time_source=source)
    assert game.clock is clock
    assert source.reads == 1
    assert clock.is_running is True
    assert clock.active_player is game.players[0]
    assert clock.active_player_index == 0
    assert clock.expired_player is None
    assert clock.remaining_seconds == (90.0, 90.0)


def test_untimed_game_has_no_clock_and_polls_false():
    source = FakeTimeSource()
    game = Game(Board(), make_players(), 0)
    assert game.clock is None
    assert game.update_clock() is False
    source.advance(1000)
    assert game.update_clock() is False


def test_turn_timer_live_reads_and_poll_before_deadline():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[WIND_TILE], rack=[NAVY_BIRD])
    bob = Player("Bob", rack=[RED_TURTLE])
    source = FakeTimeSource()
    game = Game(board, [alice, bob], 0, clock=TurnTimer(), time_source=source)
    before = (
        list(alice.rack),
        list(alice.pool),
        alice.sunstones,
        alice.halfstones,
        game.current_player_index,
        game.outcome,
    )
    source.advance(30)
    assert game.clock.remaining_seconds == 30.0
    assert (
        list(alice.rack),
        list(alice.pool),
        alice.sunstones,
        alice.halfstones,
        game.current_player_index,
        game.outcome,
    ) == before
    assert game.clock.active_player is alice
    assert game.clock.active_player_index == 0
    assert game.clock.is_running is True
    source.advance(29)
    assert game.update_clock() is False
    assert game.clock.remaining_seconds == 1.0
    assert game.current_player is alice
    assert game.outcome is None


def test_turn_timer_timeout_at_exactly_60_ends_turn_once():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[NAVY_TURTLE, RED_TURTLE, NAVY_BIRD, RED_BIRD, NAVY_TURTLE],
        rack=[RED_BIRD],
        sunstones=5,
        halfstones=4,
    )
    bob = Player("Bob", rack=[NAVY_TURTLE])
    source = FakeTimeSource()
    game = Game(board, [alice, bob], 0, clock=TurnTimer(), time_source=source)
    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    game.grant_free_move()
    assert game._turn_placements == 1
    assert game._free_moves == 1
    assert alice.rack == []
    source.advance(60)
    reads = source.reads
    assert game.update_clock() is True
    assert source.reads == reads + 1
    assert board.tile_at((4, 5)) is RED_BIRD
    assert len(alice.rack) == 5
    assert alice.pool == []
    assert game._turn_placements == 0
    assert game._free_moves == 0
    assert alice.sunstones == 3
    assert alice.halfstones == 4
    assert game.current_player is bob
    assert game.current_player_index == 1
    assert game.clock.active_player is bob
    assert game.clock.active_player_index == 1
    assert game.clock.remaining_seconds == 60.0
    assert game.clock.is_running is True
    assert game.outcome is None
    assert game.update_clock() is False
    assert game.current_player is bob


def test_turn_timer_overshoot_ends_one_turn_and_discards_excess():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_BIRD])
    bob = Player("Bob", rack=[RED_TURTLE])
    source = FakeTimeSource()
    game = Game(board, [alice, bob], 0, clock=TurnTimer(), time_source=source)
    source.advance(130)
    assert game.update_clock() is True
    assert game.current_player is bob
    assert game.clock.active_player is bob
    assert game.clock.active_player_index == 1
    assert game.clock.remaining_seconds == 60.0
    assert game.outcome is None
    assert game.update_clock() is False
    assert game.current_player is bob


def test_turn_timer_timeout_keeps_tiles_placed_in_timed_out_turn():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[WIND_TILE], rack=[NAVY_BIRD])
    bob = Player("Bob", rack=[RED_TURTLE])
    source = FakeTimeSource()
    game = Game(board, [alice, bob], 0, clock=TurnTimer(), time_source=source)
    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    source.advance(60)
    assert game.update_clock() is True
    assert board.tile_at((4, 5)) is NAVY_BIRD
    assert game.current_player is bob


@pytest.mark.parametrize("action", ["end_turn", "pass_turn"])
def test_turn_timer_turn_end_discards_elapsed_and_anchors_next_turn(action):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_BIRD])
    bob = Player("Bob", rack=[RED_TURTLE])
    source = FakeTimeSource()
    game = Game(board, [alice, bob], 0, clock=TurnTimer(), time_source=source)
    source.advance(10)
    reads = source.reads
    assert getattr(game, action)() is None
    assert source.reads == reads + 1
    assert game.current_player is bob
    assert game.clock.active_player is bob
    assert game.clock.active_player_index == 1
    assert game.clock.remaining_seconds == 60.0
    source.advance(20)
    assert game.clock.remaining_seconds == 40.0


def test_turn_timer_forced_pass_end_freezes_countdown_and_stops():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_TURTLE])
    bob = Player("Bob", rack=[NAVY_TURTLE, NAVY_TURTLE])
    source = FakeTimeSource()
    game = Game(board, [alice, bob], 0, clock=TurnTimer(), time_source=source)
    source.advance(15)
    game.end_turn()
    assert game.outcome == Outcome(alice, EndReason.FORCED_PASS)
    clock = game.clock
    assert clock.is_running is False
    assert clock.remaining_seconds == 45.0
    assert clock.active_player is alice
    assert clock.active_player_index == 0
    assert game.current_player is alice
    reads = source.reads
    assert game.update_clock() is False
    assert source.reads == reads
    source.advance(100)
    assert clock.remaining_seconds == 45.0


@pytest.mark.parametrize("action", ["place_tile", "play_wind_tile"])
def test_turn_timer_immediate_win_freezes_countdown_with_one_reading(action):
    board = Board()
    if action == "place_tile":
        alice = Player("Alice", pool=[], rack=[RED_BIRD])
    else:
        board.seed((4, 4), RED_BIRD)
        alice = Player("Alice", pool=[], rack=[WIND_TILE])
    bob = Player("Bob", rack=[NAVY_TURTLE])
    source = FakeTimeSource()
    game = Game(board, [alice, bob], 0, clock=TurnTimer(), time_source=source)
    source.advance(10)
    reads = source.reads
    if action == "place_tile":
        game.place_tile(0, (4, 4))
    else:
        game.play_wind_tile(0, (4, 4), (4, 5))
    assert source.reads == reads + 1
    assert game.outcome == Outcome(alice, EndReason.IMMEDIATE_WIN)
    clock = game.clock
    assert clock.is_running is False
    assert clock.remaining_seconds == 50.0
    assert clock.expired_player is None
    assert clock.active_player is alice
    reads_after = source.reads
    assert game.update_clock() is False
    assert source.reads == reads_after
    source.advance(100)
    assert clock.remaining_seconds == 50.0


def test_turn_timer_placement_after_deadline_succeeds_before_poll():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[WIND_TILE], rack=[NAVY_BIRD])
    bob = Player("Bob", rack=[RED_TURTLE])
    source = FakeTimeSource()
    game = Game(board, [alice, bob], 0, clock=TurnTimer(), time_source=source)
    source.advance(70)
    reads = source.reads
    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    # One extra read snapshots the clock for undo.
    assert source.reads == reads + 1
    assert board.tile_at((4, 5)) is NAVY_BIRD
    assert game.outcome is None
    assert game.current_player is alice
    assert game.clock.remaining_seconds == 0.0
    assert game.update_clock() is True
    assert game.current_player is bob


def _chess_game(preset=ChessPreset.REGULATION, *, first_player_index=0):
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_BIRD])
    bob = Player("Bob", rack=[RED_TURTLE])
    source = FakeTimeSource()
    clock = ChessClock(preset)
    game = Game(
        board,
        [alice, bob],
        first_player_index,
        clock=clock,
        time_source=source,
    )
    return game, clock, source


def test_chess_clock_live_reads_only_lower_active_bank():
    game, clock, source = _chess_game(first_player_index=1)
    assert clock.remaining_seconds == (300.0, 300.0)
    source.advance(30)
    assert clock.remaining_seconds == (300.0, 270.0)
    source.advance(10)
    assert clock.remaining_seconds == (300.0, 260.0)
    assert clock.active_player is game.players[1]
    assert clock.active_player_index == 1
    assert clock.is_running is True
    assert clock.expired_player is None
    assert game.outcome is None
    assert game.current_player is game.players[1]
    source.advance(259)
    assert game.update_clock() is False
    assert clock.remaining_seconds == (300.0, 1.0)
    assert game.outcome is None


def test_chess_end_turn_adds_increment_to_ending_bank():
    game, clock, source = _chess_game()
    source.advance(10)
    reads = source.reads
    game.end_turn()
    assert source.reads == reads + 1
    assert game.current_player is game.players[1]
    assert clock.active_player is game.players[1]
    assert clock.active_player_index == 1
    assert clock.remaining_seconds == (296.0, 300.0)


def test_chess_short_turn_banks_above_initial_time():
    game, clock, source = _chess_game()
    source.advance(2)
    game.end_turn()
    assert clock.remaining_seconds == (304.0, 300.0)


def test_chess_overrun_end_turn_clamps_then_adds_increment():
    game, clock, source = _chess_game()
    source.advance(400)
    assert clock.remaining_seconds == (0.0, 300.0)
    game.end_turn()
    assert game.outcome is None
    assert game.current_player is game.players[1]
    assert clock.active_player is game.players[1]
    assert clock.expired_player is None
    assert clock.remaining_seconds == (6.0, 300.0)


def test_chess_timeout_at_exactly_zero_ends_game_on_poll():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player(
        "Alice",
        pool=[WIND_TILE],
        rack=[NAVY_BIRD],
        sunstones=5,
        halfstones=4,
    )
    bob = Player("Bob", rack=[RED_TURTLE])
    source = FakeTimeSource()
    clock = ChessClock(ChessPreset.REGULATION)
    game = Game(board, [alice, bob], 0, clock=clock, time_source=source)
    source.advance(300)
    assert clock.remaining_seconds == (0.0, 300.0)
    assert game.current_player is alice
    assert game.outcome is None
    assert clock.expired_player is None
    assert clock.is_running is True
    assert alice.sunstones == 5
    assert alice.rack == [NAVY_BIRD]
    reads = source.reads
    assert game.update_clock() is True
    assert source.reads == reads + 1
    assert game.outcome == Outcome(bob, EndReason.TIMEOUT)
    assert game.game_over is True
    assert game.current_player is alice
    assert game.current_player_index == 0
    assert clock.active_player is alice
    assert clock.active_player_index == 0
    assert clock.expired_player is alice
    assert clock.remaining_seconds == (0.0, 300.0)
    assert clock.is_running is False
    assert alice.sunstones == 5
    assert alice.halfstones == 4
    assert alice.rack == [NAVY_BIRD]
    assert alice.pool == [WIND_TILE]
    reads = source.reads
    assert game.update_clock() is False
    assert source.reads == reads
    source.advance(100)
    assert clock.remaining_seconds == (0.0, 300.0)


def test_chess_forced_pass_end_turn_keeps_incremented_bank_frozen():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_TURTLE])
    bob = Player("Bob", rack=[NAVY_TURTLE, NAVY_TURTLE])
    source = FakeTimeSource()
    clock = ChessClock(ChessPreset.REGULATION)
    game = Game(board, [alice, bob], 0, clock=clock, time_source=source)
    source.advance(10)
    game.end_turn()
    assert game.outcome == Outcome(alice, EndReason.FORCED_PASS)
    assert clock.remaining_seconds == (296.0, 300.0)
    assert clock.is_running is False
    assert clock.active_player is alice
    assert clock.active_player_index == 0
    assert game.current_player is alice
    reads = source.reads
    assert game.update_clock() is False
    assert source.reads == reads
    source.advance(100)
    assert clock.remaining_seconds == (296.0, 300.0)


@pytest.mark.parametrize("action", ["place_tile", "play_wind_tile"])
def test_chess_immediate_win_freezes_deducted_bank_without_increment(action):
    board = Board()
    if action == "place_tile":
        alice = Player("Alice", pool=[], rack=[RED_BIRD])
    else:
        board.seed((4, 4), RED_BIRD)
        alice = Player("Alice", pool=[], rack=[WIND_TILE])
    bob = Player("Bob", rack=[NAVY_TURTLE])
    source = FakeTimeSource()
    clock = ChessClock(ChessPreset.REGULATION)
    game = Game(board, [alice, bob], 0, clock=clock, time_source=source)
    source.advance(10)
    reads = source.reads
    if action == "place_tile":
        game.place_tile(0, (4, 4))
    else:
        game.play_wind_tile(0, (4, 4), (4, 5))
    assert source.reads == reads + 1
    assert game.outcome == Outcome(alice, EndReason.IMMEDIATE_WIN)
    assert clock.remaining_seconds == (290.0, 300.0)
    assert clock.is_running is False
    assert clock.expired_player is None
    assert clock.active_player is alice
    reads = source.reads
    assert game.update_clock() is False
    assert source.reads == reads
    source.advance(100)
    assert clock.remaining_seconds == (290.0, 300.0)


def test_clock_reused_in_second_sequential_game_starts_fresh():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_BIRD])
    bob = Player("Bob", rack=[RED_TURTLE])
    source = FakeTimeSource()
    clock = ChessClock(ChessPreset.REGULATION)
    first = Game(board, [alice, bob], 0, clock=clock, time_source=source)
    source.advance(10)
    first.end_turn()
    assert clock.remaining_seconds == (296.0, 300.0)
    source.advance(400)
    assert first.update_clock() is True
    assert first.outcome == Outcome(alice, EndReason.TIMEOUT)
    assert clock.is_running is False
    assert clock.expired_player is bob
    assert clock.remaining_seconds == (296.0, 0.0)
    second = Game(
        Board(),
        make_players("Carol", "Dave"),
        1,
        clock=clock,
        time_source=source,
    )
    assert second.clock is clock
    assert clock.is_running is True
    assert clock.expired_player is None
    assert clock.active_player is second.players[1]
    assert clock.active_player_index == 1
    assert clock.remaining_seconds == (300.0, 300.0)
    source.advance(20)
    assert clock.remaining_seconds == (300.0, 280.0)


def test_turn_timer_reused_in_second_sequential_game_starts_fresh():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_TURTLE])
    bob = Player("Bob", rack=[NAVY_TURTLE, NAVY_TURTLE])
    source = FakeTimeSource()
    clock = TurnTimer()
    first = Game(board, [alice, bob], 0, clock=clock, time_source=source)
    source.advance(15)
    first.end_turn()
    assert first.outcome == Outcome(alice, EndReason.FORCED_PASS)
    assert clock.is_running is False
    assert clock.remaining_seconds == 45.0
    assert clock.active_player is alice
    second = Game(
        Board(),
        make_players("Carol", "Dave"),
        1,
        clock=clock,
        time_source=source,
    )
    assert second.clock is clock
    assert clock.is_running is True
    assert clock.expired_player is None
    assert clock.active_player is second.players[1]
    assert clock.active_player_index == 1
    assert clock.remaining_seconds == 60.0
    source.advance(20)
    assert clock.remaining_seconds == 40.0


def test_failed_construction_leaves_used_clock_untouched_and_reads_no_time():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", rack=[NAVY_BIRD])
    bob = Player("Bob", rack=[RED_TURTLE])
    source = FakeTimeSource()
    clock = ChessClock(ChessPreset.BLITZ)
    game = Game(board, [alice, bob], 0, clock=clock, time_source=source)
    source.advance(20)
    game.end_turn()
    assert clock.remaining_seconds == (165.0, 180.0)
    source.advance(500)
    assert game.update_clock() is True
    assert clock.is_running is False
    frozen = (
        clock.active_player,
        clock.active_player_index,
        clock.is_running,
        clock.expired_player,
        clock.remaining_seconds,
    )
    failing_source = FakeTimeSource(999.0)
    with pytest.raises(ValueError):
        Game(
            Board(),
            [Player("P0"), Player("P1"), Player("P2")],
            0,
            clock=clock,
            time_source=failing_source,
        )
    assert failing_source.reads == 0
    assert (
        clock.active_player,
        clock.active_player_index,
        clock.is_running,
        clock.expired_player,
        clock.remaining_seconds,
    ) == frozen


def test_chess_placement_after_deadline_succeeds_before_poll():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[WIND_TILE], rack=[NAVY_BIRD])
    bob = Player("Bob", rack=[RED_TURTLE])
    source = FakeTimeSource()
    clock = ChessClock(ChessPreset.REGULATION)
    game = Game(board, [alice, bob], 0, clock=clock, time_source=source)
    source.advance(400)
    reads = source.reads
    assert game.place_tile(0, (4, 5)) == Award(0, 0)
    # One extra read snapshots the clock for undo.
    assert source.reads == reads + 1
    assert board.tile_at((4, 5)) is NAVY_BIRD
    assert game.outcome is None
    assert game.current_player is alice
    assert clock.remaining_seconds == (0.0, 300.0)
    assert clock.expired_player is None
    assert game.update_clock() is True
    assert game.outcome == Outcome(bob, EndReason.TIMEOUT)


def test_failed_action_after_deadline_does_not_read_time_or_expire():
    game, clock, source = _chess_game()
    source.advance(400)
    reads = source.reads
    with pytest.raises(ValueError):
        game.place_tile(0, (0, 0))
    assert source.reads == reads
    assert game.outcome is None
    assert clock.is_running is True
    assert clock.remaining_seconds == (0.0, 300.0)


def test_end_turn_after_game_over_raises_before_clock_reading():
    board = Board()
    board.seed((4, 4), RED_BIRD)
    alice = Player("Alice", pool=[], rack=[RED_BIRD])
    bob = Player("Bob", rack=[NAVY_TURTLE])
    source = FakeTimeSource()
    clock = ChessClock(ChessPreset.REGULATION)
    game = Game(board, [alice, bob], 0, clock=clock, time_source=source)
    source.advance(10)
    game.place_tile(0, (4, 5))
    assert game.outcome == Outcome(alice, EndReason.IMMEDIATE_WIN)
    reads = source.reads
    with pytest.raises(ValueError):
        game.end_turn()
    with pytest.raises(ValueError):
        game.pass_turn()
    assert source.reads == reads
    assert clock.remaining_seconds == (290.0, 300.0)
