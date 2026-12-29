from __future__ import annotations

import random
from enum import Enum, auto
from typing import TYPE_CHECKING

from latice.ai import Difficulty, PlayerKind
from latice.clock import TimedMode
from latice.game_factory import SetupKind, create_game

if TYPE_CHECKING:
    from collections.abc import Sequence

    from latice.game import Game, Outcome


class MatchKind(Enum):
    SINGLE = auto()
    NORMAL = auto()
    CHAMPIONSHIP = auto()


class MatchSeries:
    def __init__(
        self,
        names: Sequence[str],
        first_player_index: int,
        kind: MatchKind,
        seed: int | None = None,
        setup: SetupKind = SetupKind.STANDARD,
        timed: TimedMode = TimedMode.NONE,
        kinds: Sequence[PlayerKind] | None = None,
        difficulty: Difficulty = Difficulty.NORMAL,
    ) -> None:
        if not isinstance(kind, MatchKind):
            raise TypeError("kind must be a MatchKind")
        if not isinstance(timed, TimedMode):
            raise TypeError("timed must be a TimedMode")
        if not isinstance(difficulty, Difficulty):
            raise TypeError("difficulty must be a Difficulty")
        self._kind = kind
        self._master_rng = random.Random(seed) if seed is not None else random.Random()
        self._first_player_index = first_player_index
        self._setup = setup
        self._timed = timed
        self._kinds = tuple(kinds) if kinds is not None else None
        self._difficulty = difficulty
        game = create_game(
            names,
            first_player_index,
            self._master_rng.getrandbits(64),
            setup,
            timed,
            self._kinds,
            difficulty,
        )
        self._names = tuple(player.name for player in game.players)
        self._wins = {name: 0 for name in self._names}
        self._completed: list[Outcome] = []
        self._current_game = game
        self._current_game_number = 1
        self._series_over = False
        self._winner: str | None = None

    def _make_game(self) -> Game:
        derived_seed = self._master_rng.getrandbits(64)
        return create_game(
            self._names,
            self._first_player_index,
            derived_seed,
            self._setup,
            self._timed,
            self._kinds,
            self._difficulty,
        )

    @property
    def kind(self) -> MatchKind:
        return self._kind

    @property
    def wins_needed(self) -> int:
        return {
            MatchKind.SINGLE: 1,
            MatchKind.NORMAL: 2,
            MatchKind.CHAMPIONSHIP: 3,
        }[self._kind]

    @property
    def current_game(self) -> Game | None:
        return self._current_game

    @property
    def current_game_number(self) -> int:
        return self._current_game_number

    @property
    def series_over(self) -> bool:
        return self._series_over

    @property
    def winner(self) -> str | None:
        return self._winner

    @property
    def wins(self) -> dict[str, int]:
        return dict(self._wins)

    @property
    def completed_outcomes(self) -> list[Outcome]:
        return list(self._completed)

    def advance(self) -> None:
        if self._series_over:
            raise ValueError("series is over")
        if self._current_game.outcome is None:
            raise ValueError("current game has no outcome")
        outcome = self._current_game.outcome
        winner_name = outcome.winner.name if outcome.winner is not None else None
        if winner_name is not None and winner_name not in self._wins:
            raise ValueError("winner is not a series player")
        self._completed.append(outcome)
        if winner_name is not None:
            self._wins[winner_name] += 1
        if self._kind is MatchKind.SINGLE or (
            winner_name is not None and self._wins[winner_name] >= self.wins_needed
        ):
            self._series_over = True
            self._winner = winner_name
            self._current_game = None
        else:
            self._current_game_number += 1
            self._current_game = self._make_game()
