from enum import Enum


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
        self._source = None
        self._anchor = 0.0
        self._frozen = 60.0

    @property
    def active_player(self):
        return self._active_player

    @property
    def active_player_index(self):
        return self._active_player_index

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def expired_player(self):
        return None

    @property
    def remaining_seconds(self) -> float:
        if not self._running:
            return self._frozen
        now = self._source()
        return max(0.0, self.duration_seconds - self._elapsed(now))

    def _start(self, source, player, index, now) -> None:
        self._source = source
        self._active_player = player
        self._active_player_index = index
        self._anchor = now
        self._running = True

    def _elapsed(self, now) -> float:
        return max(0.0, float(now - self._anchor))

    def _is_expired(self, now) -> bool:
        return self._running and self._elapsed(now) >= self.duration_seconds

    def _settle_turn(self, now, player, index) -> None:
        self._anchor = now
        self._active_player = player
        self._active_player_index = index

    def _stop_settled(self, now) -> None:
        self._stop_at_win(now)

    def _stop_at_win(self, now) -> None:
        self._frozen = max(0.0, self.duration_seconds - self._elapsed(now))
        self._running = False


class ChessClock:
    def __init__(self, preset: ChessPreset) -> None:
        if not isinstance(preset, ChessPreset):
            raise TypeError("preset must be a ChessPreset")
        self._preset = preset
        self._banks = [float(preset.initial_seconds), float(preset.initial_seconds)]
        self._active_player = None
        self._active_player_index = None
        self._running = False
        self._source = None
        self._anchor = 0.0
        self._expired_player = None

    @property
    def preset(self) -> ChessPreset:
        return self._preset

    @property
    def active_player(self):
        return self._active_player

    @property
    def active_player_index(self):
        return self._active_player_index

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def expired_player(self):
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

    def _start(self, source, player, index, now) -> None:
        initial = float(self._preset.initial_seconds)
        self._banks = [initial, initial]
        self._expired_player = None
        self._source = source
        self._active_player = player
        self._active_player_index = index
        self._anchor = now
        self._running = True

    def _elapsed(self, now) -> float:
        return max(0.0, float(now - self._anchor))

    def _is_expired(self, now) -> bool:
        return self._running and self._elapsed(now) >= self._banks[
            self._active_player_index
        ]

    def _settle_turn(self, now, player, index) -> None:
        self._apply_increment(now)
        self._anchor = now
        self._active_player = player
        self._active_player_index = index

    def _stop_settled(self, now) -> None:
        self._apply_increment(now)
        self._running = False

    def _stop_at_win(self, now) -> None:
        self._buck_elapsed(now)
        self._running = False

    def _expire(self) -> None:
        index = self._active_player_index
        self._banks[index] = 0.0
        self._expired_player = self._active_player
        self._running = False

    def _apply_increment(self, now) -> None:
        self._buck_elapsed(now)
        index = self._active_player_index
        self._banks[index] += self.increment_seconds

    def _buck_elapsed(self, now) -> None:
        index = self._active_player_index
        self._banks[index] = max(0.0, self._banks[index] - self._elapsed(now))
