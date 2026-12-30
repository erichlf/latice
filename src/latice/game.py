import random
import time
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, replace
from enum import Enum, auto
from typing import NamedTuple

from latice.ai import (
    ComputerPlayer,
    Difficulty,
    PlayerKind,
    _rng_supports_snapshot,
    _RngState,
)
from latice.board import BOARD_SIZE, Board
from latice.clock import (
    ChessClock,
    TurnTimer,
    _ChessClockSnapshot,
    _TurnTimerSnapshot,
)
from latice.player import Player
from latice.scoring import Award, ScoringMode, score_placement
from latice.tiles import Tile, shuffle


class EndReason(Enum):
    IMMEDIATE_WIN = auto()
    FORCED_PASS = auto()
    TIMEOUT = auto()
    RESIGN = auto()


class Payment(Enum):
    SUNSTONE = auto()
    HALFSTONES = auto()


@dataclass(frozen=True)
class Outcome:
    winner: Player | None
    reason: EndReason

    def __post_init__(self) -> None:
        if self.winner is not None and not isinstance(self.winner, Player):
            raise TypeError("winner must be a Player or None")
        if not isinstance(self.reason, EndReason):
            raise TypeError("reason must be an EndReason")
        if self.reason is EndReason.IMMEDIATE_WIN and self.winner is None:
            raise ValueError("immediate win requires a winner")
        if self.reason is EndReason.TIMEOUT and self.winner is None:
            raise ValueError("timeout requires a winner")


class _PlayerSnapshot(NamedTuple):
    rack: tuple[Tile, ...]
    pool: tuple[Tile, ...]
    sunstones: int
    halfstones: int
    resigned: bool


@dataclass(frozen=True)
class _UndoSnapshot:
    board_tiles: dict[tuple[int, int], Tile]
    players: tuple[_PlayerSnapshot, ...]
    wind_discard: tuple[Tile, ...]
    current_index: int
    turn_placements: int
    free_moves: int
    turn_had_progress: bool
    no_progress_turns: int
    outcome: Outcome | None
    rng_state: _RngState
    ai_rng_state: _RngState
    clock_state: _TurnTimerSnapshot | _ChessClockSnapshot | None


class Game:
    def __init__(
        self,
        board: Board,
        players: list[Player],
        first_player_index: int,
        rng: random.Random | None = None,
        mode: ScoringMode = ScoringMode.STANDARD,
        clock: TurnTimer | ChessClock | None = None,
        time_source: Callable[[], float] | None = None,
        difficulty: Difficulty = Difficulty.NORMAL,
        ai_rng: random.Random | None = None,
    ) -> None:
        if not isinstance(board, Board):
            raise TypeError("board must be a Board")
        if rng is not None and not isinstance(rng, random.Random):
            raise TypeError("rng must be a random.Random or None")
        if not isinstance(players, list):
            raise TypeError("players must be a list")
        if len(players) not in (2, 3, 4):
            raise ValueError("player count must be 2, 3, or 4")
        for player in players:
            if not isinstance(player, Player):
                raise TypeError("players must contain only Player objects")
        for i, player in enumerate(players):
            if any(player is other for other in players[i + 1 :]):
                raise ValueError("players must be distinct objects")
        if isinstance(first_player_index, bool) or not isinstance(first_player_index, int):
            raise TypeError("first_player_index must be an int")
        if not 0 <= first_player_index < len(players):
            raise ValueError("first_player_index out of range")
        if not isinstance(mode, ScoringMode):
            raise TypeError("mode must be a ScoringMode")
        if clock is not None and not isinstance(clock, (TurnTimer, ChessClock)):
            raise TypeError("clock must be a TurnTimer, ChessClock, or None")
        if time_source is not None and not callable(time_source):
            raise TypeError("time_source must be callable or None")
        if clock is None and time_source is not None:
            raise ValueError("time_source requires a clock")
        if isinstance(clock, ChessClock) and len(players) != 2:
            raise ValueError("chess clock requires exactly two players")
        if not isinstance(difficulty, Difficulty):
            raise TypeError("difficulty must be a Difficulty")
        if ai_rng is not None and not isinstance(ai_rng, random.Random):
            raise TypeError("ai_rng must be a random.Random or None")
        self._board = board
        self._players = list(players)
        self._current_index = first_player_index
        self._rng = rng if rng is not None else random.Random()
        self._mode = mode
        self._turn_placements = 0
        self._free_moves = 0
        self._turn_had_progress = False
        self._no_progress_turns = 0
        self._outcome: Outcome | None = None
        self._wind_discard: list[Tile] = []
        self._clock = clock
        self._difficulty = difficulty
        self._ai = ComputerPlayer(self, difficulty, ai_rng)
        self._snapshot_supported = (
            _rng_supports_snapshot(self._rng) and self._ai._can_snapshot_rng
        )
        self._history: list[_UndoSnapshot] | None = []
        self._time_source: Callable[[], float] | None = None
        if clock is not None:
            source = time_source if time_source is not None else time.monotonic
            self._time_source = source
            now = source()
            clock._start(
                source,
                self._players[self._current_index],
                self._current_index,
                now,
            )

    @property
    def board(self) -> Board:
        return self._board

    @property
    def clock(self) -> TurnTimer | ChessClock | None:
        return self._clock

    @property
    def difficulty(self) -> Difficulty:
        return self._difficulty

    @property
    def ai(self) -> ComputerPlayer:
        return self._ai

    @property
    def mode(self) -> ScoringMode:
        return self._mode

    @property
    def players(self) -> list[Player]:
        return list(self._players)

    @property
    def current_player(self) -> Player:
        return self._players[self._current_index]

    @property
    def current_player_index(self) -> int:
        return self._current_index

    @property
    def outcome(self) -> Outcome | None:
        return self._outcome

    @property
    def game_over(self) -> bool:
        return self._outcome is not None

    @property
    def is_opening_move(self) -> bool:
        return len(self._board.empty_squares()) == BOARD_SIZE * BOARD_SIZE

    @property
    def is_next_move_free(self) -> bool:
        return self._outcome is None and (
            self._turn_placements == 0 or self._free_moves > 0
        )

    @property
    def free_moves_remaining(self) -> int:
        if self._mode is ScoringMode.KIDDIE:
            return 0
        return self._free_moves

    @property
    def wind_discard_pile(self) -> list[Tile]:
        return list(self._wind_discard)

    @property
    def wind_buyback_cost(self) -> int:
        return 2 if len(self._players) == 4 else 3

    @property
    def can_undo(self) -> bool:
        return bool(self._history) and self._outcome is None

    def undo(self) -> bool:
        if not self.can_undo:
            return False
        assert self._history is not None
        self._restore_snapshot(self._history.pop())
        return True

    def __deepcopy__(self, memo: dict[int, object]) -> "Game":
        clone = self.__class__.__new__(self.__class__)
        memo[id(self)] = clone
        attrs = {
            attr: value
            for attr, value in self.__dict__.items()
            if attr != "_history"
        }
        clone.__dict__.update(deepcopy(attrs, memo))
        clone._history = None
        return clone

    def _capture_snapshot(self) -> _UndoSnapshot | None:
        if self._history is None or not self._snapshot_supported:
            return None
        ai_rng_state = self._ai._snapshot_rng_state(
            consume_checkpoint=(
                self.current_player.kind is PlayerKind.COMPUTER
            )
        )
        return _UndoSnapshot(
            board_tiles=dict(self._board._tiles),
            players=tuple(
                _PlayerSnapshot(
                    rack=tuple(member.rack),
                    pool=tuple(member.pool),
                    sunstones=member.sunstones,
                    halfstones=member.halfstones,
                    resigned=member.resigned,
                )
                for member in self._players
            ),
            wind_discard=tuple(self._wind_discard),
            current_index=self._current_index,
            turn_placements=self._turn_placements,
            free_moves=self._free_moves,
            turn_had_progress=self._turn_had_progress,
            no_progress_turns=self._no_progress_turns,
            outcome=self._outcome,
            rng_state=self._rng.getstate(),
            ai_rng_state=ai_rng_state,
            clock_state=None,
        )

    def _record_snapshot(self, snapshot: _UndoSnapshot | None) -> None:
        if snapshot is not None and self._history is not None:
            if self._outcome is None and self._clock is not None:
                snapshot = replace(snapshot, clock_state=self._clock._snapshot())
            self._history.append(snapshot)

    def _restore_snapshot(self, snapshot: _UndoSnapshot) -> None:
        self._board._tiles.clear()
        self._board._tiles.update(snapshot.board_tiles)
        for player, saved in zip(self._players, snapshot.players):
            player.rack = list(saved.rack)
            player.pool = list(saved.pool)
            player.sunstones = saved.sunstones
            player.halfstones = saved.halfstones
            player.resigned = saved.resigned
        self._wind_discard[:] = snapshot.wind_discard
        self._current_index = snapshot.current_index
        self._turn_placements = snapshot.turn_placements
        self._free_moves = snapshot.free_moves
        self._turn_had_progress = snapshot.turn_had_progress
        self._no_progress_turns = snapshot.no_progress_turns
        self._outcome = snapshot.outcome
        self._rng.setstate(snapshot.rng_state)
        self._ai._restore_rng_state(snapshot.ai_rng_state)
        clock = self._clock
        if clock is not None and snapshot.clock_state is not None:
            now = (
                self._time_source()
                if self._time_source is not None
                else time.monotonic()
            )
            clock._restore(snapshot.clock_state, now, self._players)

    def can_buy_back_wind(self) -> bool:
        player = self.current_player
        return (
            self._mode is not ScoringMode.KIDDIE
            and self._outcome is None
            and bool(self._wind_discard)
            and len(player.rack) < 5
            and player.sunstones >= self.wind_buyback_cost
        )

    def place_tile(
        self, index: int, pos: tuple[int, int], payment: Payment | None = None
    ) -> Award:
        if self._outcome is not None:
            raise ValueError("game is over")
        if isinstance(index, bool) or not isinstance(index, int):
            raise TypeError("index must be an int")
        player = self.current_player
        tile, can_place = self._placement_tile(player, index, pos)
        if payment is not None and not isinstance(payment, Payment):
            raise TypeError("payment must be a Payment or None")
        if not can_place:
            raise ValueError("illegal placement")
        if self._mode is ScoringMode.KIDDIE and self._turn_placements >= 1:
            raise ValueError("kiddie mode allows one move per turn")
        plan = self._validate_move_payment(payment)
        _, can_place = self._placement_tile(player, index, pos, tile)
        if not can_place:
            raise ValueError("illegal placement")
        snapshot = self._capture_snapshot()
        self._apply_move_payment(plan)
        player.rack.pop(index)
        self._board.place(tile, pos)
        award = score_placement(self._board, pos, self._mode)
        player.sunstones += award.sunstones
        player.halfstones += award.halfstones
        self._turn_placements += 1
        self._turn_had_progress = True
        if not player.pool and not player.rack:
            self._outcome = Outcome(player, EndReason.IMMEDIATE_WIN)
            self._stop_clock_at_win()
        self._record_snapshot(snapshot)
        return award

    def play_wind_tile(
        self,
        index: int,
        source: tuple[int, int],
        dest: tuple[int, int],
        payment: Payment | None = None,
    ) -> None:
        if self._outcome is not None:
            raise ValueError("game is over")
        if isinstance(index, bool) or not isinstance(index, int):
            raise TypeError("index must be an int")
        player = self.current_player
        tile, can_shift = self._wind_tile_shift(player, index, source, dest)
        if payment is not None and not isinstance(payment, Payment):
            raise TypeError("payment must be a Payment or None")
        if not tile.is_wind:
            raise ValueError("tile must be a wind tile")
        if not can_shift:
            raise ValueError("illegal shift")
        if self._mode is ScoringMode.KIDDIE:
            raise ValueError("wind tiles are banned in kiddie mode")
        plan = self._validate_move_payment(payment)
        _, can_shift = self._wind_tile_shift(player, index, source, dest, tile)
        if not tile.is_wind:
            raise ValueError("tile must be a wind tile")
        if not can_shift:
            raise ValueError("illegal shift")
        snapshot = self._capture_snapshot()
        self._apply_move_payment(plan)
        player.rack.pop(index)
        self._wind_discard.append(tile)
        self._board.shift(source, dest)
        self._turn_placements += 1
        self._free_moves += 1
        self._turn_had_progress = True
        if not player.pool and not player.rack:
            self._outcome = Outcome(player, EndReason.IMMEDIATE_WIN)
            self._stop_clock_at_win()
        self._record_snapshot(snapshot)

    def exchange_tiles(
        self, indices: list[int] | tuple[int, ...], payment: Payment | None = None
    ) -> None:
        if self._outcome is not None:
            raise ValueError("game is over")
        if not isinstance(indices, (list, tuple)):
            raise TypeError("indices must be a list or tuple")
        for index in indices:
            if isinstance(index, bool) or not isinstance(index, int):
                raise TypeError("indices must contain only ints")
        if payment is not None and not isinstance(payment, Payment):
            raise TypeError("payment must be a Payment or None")
        player = self.current_player
        if not indices:
            raise ValueError("indices must not be empty")
        if len(set(indices)) != len(indices):
            raise ValueError("indices must be unique")
        if any(not 0 <= index < len(player.rack) for index in indices):
            raise ValueError("index out of range")
        if len(indices) > len(player.pool):
            raise ValueError("not enough tiles in pool")
        if self._mode is ScoringMode.KIDDIE and self._turn_placements >= 1:
            raise ValueError("kiddie mode allows one move per turn")
        plan = self._validate_move_payment(payment)
        snapshot = self._capture_snapshot()
        selected = sorted(indices)
        exchanged = [player.rack[index] for index in selected]
        chosen = set(selected)
        new_rack = [
            tile for index, tile in enumerate(player.rack) if index not in chosen
        ]
        new_pool = list(player.pool)
        for _ in selected:
            new_rack.append(new_pool.pop())
        new_pool.extend(exchanged)
        shuffle(new_pool, self._rng)
        self._apply_move_payment(plan)
        player.rack[:] = new_rack
        player.pool[:] = new_pool
        self._turn_placements += 1
        self._record_snapshot(snapshot)

    def buy_back_wind(self) -> None:
        if self._outcome is not None:
            raise ValueError("game is over")
        if self._mode is ScoringMode.KIDDIE:
            raise ValueError("wind tiles are banned in kiddie mode")
        if not self._wind_discard:
            raise ValueError("discard pile is empty")
        player = self.current_player
        if len(player.rack) >= 5:
            raise ValueError("rack is full")
        cost = self.wind_buyback_cost
        if player.sunstones < cost:
            raise ValueError("insufficient sunstones")
        snapshot = self._capture_snapshot()
        player.sunstones -= cost
        player.rack.append(self._wind_discard.pop())
        self._turn_had_progress = True
        self._record_snapshot(snapshot)

    def _placement_tile(
        self,
        player: Player,
        index: int,
        pos: tuple[int, int],
        tile: Tile | None = None,
    ) -> tuple[Tile, bool]:
        if not (0 <= index < len(player.rack)) or (
            tile is not None and player.rack[index] is not tile
        ):
            raise ValueError("index out of range")
        if tile is None:
            tile = player.rack[index]
        return tile, self._board.can_place(tile, pos)

    def _wind_tile_shift(
        self,
        player: Player,
        index: int,
        source: tuple[int, int],
        dest: tuple[int, int],
        tile: Tile | None = None,
    ) -> tuple[Tile, bool]:
        if not (0 <= index < len(player.rack)) or (
            tile is not None and player.rack[index] is not tile
        ):
            raise ValueError("index out of range")
        can_shift = self._board.can_shift(source, dest)
        if tile is None:
            tile = player.rack[index]
        return tile, can_shift

    def _payment_cost(self, payment: Payment) -> tuple[str, int]:
        if payment is Payment.SUNSTONE:
            return "sunstones", 1
        if payment is Payment.HALFSTONES:
            return "halfstones", 2
        raise TypeError("payment must be a Payment")

    def _can_afford(self, payment: Payment) -> bool:
        stone, cost = self._payment_cost(payment)
        return getattr(self.current_player, stone) >= cost

    def _validate_move_payment(
        self, payment: Payment | None
    ) -> tuple[str, int] | None:
        if self._turn_placements == 0:
            return None
        if self._free_moves > 0:
            return ("free", 1)
        if payment is None:
            raise ValueError("extra move requires payment")
        stone, cost = self._payment_cost(payment)
        if getattr(self.current_player, stone) < cost:
            raise ValueError(f"insufficient {stone}")
        return (stone, cost)

    def _apply_move_payment(self, plan: tuple[str, int] | None) -> None:
        if plan is None:
            return
        stone, cost = plan
        if stone == "free":
            self._free_moves -= cost
            return
        player = self.current_player
        setattr(player, stone, getattr(player, stone) - cost)

    def grant_free_move(self) -> None:
        if self._outcome is not None:
            raise ValueError("game is over")
        if self._mode is ScoringMode.KIDDIE:
            raise ValueError("free moves are unavailable in kiddie mode")
        self._free_moves += 1

    def available_payments(self) -> tuple[Payment, ...]:
        if (
            self._mode is ScoringMode.KIDDIE
            or self._outcome is not None
            or self.is_next_move_free
        ):
            return ()
        return tuple(payment for payment in Payment if self._can_afford(payment))

    def can_pay(self, payment: Payment) -> bool:
        if not isinstance(payment, Payment):
            raise TypeError("payment must be a Payment")
        return payment in self.available_payments()

    @staticmethod
    def payment_preference(payment: Payment) -> int:
        if not isinstance(payment, Payment):
            raise TypeError("payment must be a Payment")
        return 0 if payment is Payment.HALFSTONES else 1

    def has_legal_action(self, player: Player) -> bool:
        if not isinstance(player, Player):
            raise TypeError("player must be a Player")
        if not any(member is player for member in self._players):
            raise ValueError("player is not in this game")
        if player.resigned:
            return False
        sim_rack = list(player.rack)
        sim_pool = list(player.pool)
        while len(sim_rack) < 5 and sim_pool:
            sim_rack.append(sim_pool.pop())
        empty_squares = self._board.empty_squares()
        for tile in sim_rack:
            if tile.is_wind:
                continue
            if any(self._board.can_place(tile, pos) for pos in empty_squares):
                return True
        if (
            self._mode is not ScoringMode.KIDDIE
            and any(tile.is_wind for tile in sim_rack)
            and self._has_legal_shift()
        ):
            return True
        if sim_rack and sim_pool:
            return True
        if self._mode is ScoringMode.KIDDIE:
            return False
        return (
            player.sunstones >= self.wind_buyback_cost
            and len(sim_rack) < 5
            and bool(self._wind_discard)
            and self._has_legal_shift()
        )

    def _has_legal_shift(self) -> bool:
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                source = (row, col)
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    if self._board.can_shift(source, (row + dr, col + dc)):
                        return True
        return False

    def _active_players(self) -> list[Player]:
        return [member for member in self._players if not member.resigned]

    def _next_active_index(self) -> int:
        index = self._current_index
        for _ in range(len(self._players)):
            index = (index + 1) % len(self._players)
            if not self._players[index].resigned:
                return index
        return index

    def resign(self) -> None:
        if self._outcome is not None:
            raise ValueError("game is over")
        self.current_player.resigned = True
        if self._history is not None:
            self._history.clear()
        active = self._active_players()
        if len(active) == 1:
            self._outcome = Outcome(active[0], EndReason.RESIGN)
            self._stop_clock_at_win()
            return
        clock = self._clock
        now = None
        if clock is not None and clock.is_running:
            now = self._time_source()
        self._finish_turn(now, EndReason.RESIGN)

    def end_turn(self) -> None:
        if self._outcome is not None:
            raise ValueError("game is over")
        clock = self._clock
        now = None
        if clock is not None and clock.is_running:
            now = self._time_source()
        self._finish_turn(now)

    def _finish_turn(
        self, now: float | None, end_reason: EndReason = EndReason.FORCED_PASS
    ) -> None:
        # now is None when no running clock needs settlement.
        for member in self._players:
            member.sunstones = min(member.sunstones, 3)
        self._turn_placements = 0
        self._free_moves = 0
        # Resigning changes the active set, so start a fresh no-progress round.
        if end_reason is EndReason.RESIGN or self._turn_had_progress:
            self._no_progress_turns = 0
        else:
            self._no_progress_turns += 1
        self._turn_had_progress = False
        player = self.current_player
        while len(player.rack) < 5 and player.pool:
            player.rack.append(player.pool.pop())
        active = self._active_players()
        # Exchanges and passes do not count as progress; computer players
        # decline wind shifts that do not enable a placement, so a full round
        # without a placement, wind play, or wind purchase would repeat forever.
        stalled = (
            self._no_progress_turns >= len(active)
            and any(
                member.kind is PlayerKind.COMPUTER for member in active
            )
        )
        if stalled or all(not self.has_legal_action(member) for member in active):
            counts = [member.remaining_tiles for member in active]
            lowest = min(counts)
            lowest_players = [
                member for member, count in zip(active, counts) if count == lowest
            ]
            winner = lowest_players[0] if len(lowest_players) == 1 else None
            self._outcome = Outcome(winner, end_reason)
            if self._clock is not None and now is not None:
                self._clock._stop_settled(now)
            return
        self._current_index = self._next_active_index()
        if self._clock is not None and now is not None:
            self._clock._settle_turn(
                now, self.current_player, self._current_index
            )

    def pass_turn(self) -> None:
        self.end_turn()

    def _stop_clock_at_win(self) -> None:
        clock = self._clock
        if clock is not None and clock.is_running:
            clock._stop_at_win(self._time_source())

    def update_clock(self) -> bool:
        clock = self._clock
        if clock is None or not clock.is_running:
            return False
        now = self._time_source()
        if not clock._is_expired(now):
            return False
        if isinstance(clock, TurnTimer):
            self._finish_turn(now)
        elif isinstance(clock, ChessClock):
            other = self._players[1 - clock.active_player_index]
            clock._expire()
            self._outcome = Outcome(other, EndReason.TIMEOUT)
        return True
