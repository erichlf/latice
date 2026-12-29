from __future__ import annotations

from collections.abc import Callable
from enum import Enum, auto
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from latice.player import Player


class _TurnTimerSnapshot(NamedTuple):
    active_index: int | None
    running: bool
    remaining: float


class _ChessClockSnapshot(NamedTuple):
    active_index: int | None
    running: bool
    expired_index: int | None
    banks: tuple[float, float]


class ChessPreset(Enum):
    REGULATION = (300, 6)
    BLITZ = (180, 5)
    BULLET = (90, 4)

    def __init__(self, initial_seconds: int, increment_seconds: int) -> None:
        self.initial_seconds = initial_seconds
        self.increment_seconds = increment_seconds


class TurnTimer:
    duration_seconds = 60
    increment_seconds = None

    def __init__(self) -> None:
        self._active_player = None
        self._active_player_index = None
        self._running = False
        self._source: Callable[[], float] | None = None
        self._anchor = 0.0
        self._frozen = float(self.duration_seconds)

    @property
    def active_player(self) -> Player | None:
        return self._active_player

    @property
    def active_player_index(self) -> int | None:
        return self._active_player_index

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def expired_player(self) -> Player | None:
        return None

    @property
    def remaining_seconds(self) -> float:
        if not self._running:
            return self._frozen
        now = self._source()
        return max(0.0, self.duration_seconds - self._elapsed(now))

    def _start(
        self,
        source: Callable[[], float],
        player: Player,
        index: int,
        now: float,
    ) -> None:
        self._frozen = float(self.duration_seconds)
        self._source = source
        self._active_player = player
        self._active_player_index = index
        self._anchor = now
        self._running = True

    def _elapsed(self, now: float) -> float:
        return max(0.0, float(now - self._anchor))

    def _is_expired(self, now: float) -> bool:
        return self._running and self._elapsed(now) >= self.duration_seconds

    def _settle_turn(self, now: float, player: Player, index: int) -> None:
        self._anchor = now
        self._active_player = player
        self._active_player_index = index

    def _stop_settled(self, now: float) -> None:
        self._stop_at_win(now)

    def _stop_at_win(self, now: float) -> None:
        self._frozen = max(0.0, self.duration_seconds - self._elapsed(now))
        self._running = False

    def _snapshot(self) -> _TurnTimerSnapshot:
        return _TurnTimerSnapshot(
            active_index=self._active_player_index,
            running=self._running,
            remaining=self.remaining_seconds,
        )

    def _restore(
        self,
        snapshot: _TurnTimerSnapshot,
        now: float,
        players: list[Player],
    ) -> None:
        self._active_player_index = snapshot.active_index
        self._active_player = (
            None
            if snapshot.active_index is None
            else players[snapshot.active_index]
        )
        self._running = snapshot.running
        if snapshot.running:
            self._anchor = now - (
                float(self.duration_seconds) - float(snapshot.remaining)
            )
        else:
            self._frozen = float(snapshot.remaining)


class ChessClock:
    def __init__(self, preset: ChessPreset) -> None:
        if not isinstance(preset, ChessPreset):
            raise TypeError("preset must be a ChessPreset")
        self._preset = preset
        self._banks = [float(preset.initial_seconds), float(preset.initial_seconds)]
        self._active_player = None
        self._active_player_index = None
        self._running = False
        self._source: Callable[[], float] | None = None
        self._anchor = 0.0
        self._expired_player: Player | None = None

    @property
    def preset(self) -> ChessPreset:
        return self._preset

    @property
    def active_player(self) -> Player | None:
        return self._active_player

    @property
    def active_player_index(self) -> int | None:
        return self._active_player_index

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def expired_player(self) -> Player | None:
        return self._expired_player

    @property
    def increment_seconds(self) -> int:
        return self._preset.increment_seconds

    @property
    def remaining_seconds(self) -> tuple[float, float]:
        if not self._running:
            return (self._banks[0], self._banks[1])
        now = self._source()
        elapsed = self._elapsed(now)
        banks = list(self._banks)
        index = self._active_player_index
        banks[index] = max(0.0, banks[index] - elapsed)
        return (banks[0], banks[1])

    def _start(
        self,
        source: Callable[[], float],
        player: Player,
        index: int,
        now: float,
    ) -> None:
        initial = float(self._preset.initial_seconds)
        self._banks = [initial, initial]
        self._expired_player = None
        self._source = source
        self._active_player = player
        self._active_player_index = index
        self._anchor = now
        self._running = True

    def _elapsed(self, now: float) -> float:
        return max(0.0, float(now - self._anchor))

    def _is_expired(self, now: float) -> bool:
        return self._running and self._elapsed(now) >= self._banks[
            self._active_player_index
        ]

    def _settle_turn(self, now: float, player: Player, index: int) -> None:
        self._apply_increment(now)
        self._anchor = now
        self._active_player = player
        self._active_player_index = index

    def _stop_settled(self, now: float) -> None:
        self._apply_increment(now)
        self._running = False

    def _stop_at_win(self, now: float) -> None:
        self._deduct_elapsed(now)
        self._running = False

    def _expire(self) -> None:
        index = self._active_player_index
        self._banks[index] = 0.0
        self._expired_player = self._active_player
        self._running = False

    def _apply_increment(self, now: float) -> None:
        self._deduct_elapsed(now)
        index = self._active_player_index
        self._banks[index] += self.increment_seconds

    def _deduct_elapsed(self, now: float) -> None:
        index = self._active_player_index
        self._banks[index] = max(0.0, self._banks[index] - self._elapsed(now))

    def _snapshot(self) -> _ChessClockSnapshot:
        banks = self.remaining_seconds
        expired_index = (
            self._active_player_index
            if self._expired_player is not None
            else None
        )
        return _ChessClockSnapshot(
            active_index=self._active_player_index,
            running=self._running,
            expired_index=expired_index,
            banks=(float(banks[0]), float(banks[1])),
        )

    def _restore(
        self,
        snapshot: _ChessClockSnapshot,
        now: float,
        players: list[Player],
    ) -> None:
        self._active_player_index = snapshot.active_index
        self._active_player = (
            None
            if snapshot.active_index is None
            else players[snapshot.active_index]
        )
        self._running = snapshot.running
        self._expired_player = (
            None
            if snapshot.expired_index is None
            else players[snapshot.expired_index]
        )
        self._banks = [snapshot.banks[0], snapshot.banks[1]]
        self._anchor = now


class TimedMode(Enum):
    NONE = auto()
    TURN_TIMER = auto()
    REGULATION = auto()
    BLITZ = auto()
    BULLET = auto()

    def make_clock(self) -> TurnTimer | ChessClock | None:
        if self is TimedMode.NONE:
            return None
        if self is TimedMode.TURN_TIMER:
            return TurnTimer()
        return ChessClock(ChessPreset[self.name])
