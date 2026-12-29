from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum, auto
from typing import TYPE_CHECKING

from latice.ai import Difficulty, PlayerKind
from latice.clock import TimedMode

if TYPE_CHECKING:
    from latice.board import Board
    from latice.game import Game
    from latice.player import Player


class SetupKind(Enum):
    STANDARD = auto()
    TOURNAMENT = auto()
    KIDDIE = auto()
    FAST_START = auto()
    SPIKE = auto()
    ENDGAME = auto()


_FAST_START_COORDS = (
    (2, 2),
    (2, 6),
    (3, 3),
    (3, 5),
    (4, 4),
    (5, 3),
    (5, 5),
    (6, 2),
    (6, 6),
)

_SPIKE_COORDS = (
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
)

_ENDGAME_COORDS = (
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
)


@dataclass(frozen=True)
class _PresetConfig:
    coords: tuple[tuple[int, int], ...]
    sunstones: int
    halfstones: int


_PRESET_CONFIG = {
    SetupKind.FAST_START: _PresetConfig(coords=_FAST_START_COORDS, sunstones=1, halfstones=0),
    SetupKind.SPIKE: _PresetConfig(coords=_SPIKE_COORDS, sunstones=1, halfstones=1),
    SetupKind.ENDGAME: _PresetConfig(coords=_ENDGAME_COORDS, sunstones=2, halfstones=0),
}


def _validate_first_player_index(first_player_index: int, player_count: int) -> None:
    if isinstance(first_player_index, bool) or not isinstance(first_player_index, int):
        raise TypeError("first_player_index must be an int")
    if not 0 <= first_player_index < player_count:
        raise ValueError("first_player_index out of range")


def _preset_setup(
    stripped_names: list[str],
    rng: random.Random,
    first_player_index: int,
    setup: SetupKind,
) -> tuple[Board, list[Player]]:
    # Deferred: UI imports latice.game_factory and its import-boundary test
    # requires no rules modules loaded eagerly.
    from latice.board import Board
    from latice.player import Player
    from latice.tiles import build_deck, shuffle

    config = _PRESET_CONFIG[setup]
    player_count = len(stripped_names)
    deck = build_deck()
    color_tiles = [tile for tile in deck if not tile.is_wind]
    wind_tiles = [tile for tile in deck if tile.is_wind]
    shuffle(color_tiles, rng)
    board = Board()
    board_tile_count = len(config.coords)
    for pos, tile in zip(config.coords, color_tiles[:board_tile_count]):
        board.seed(pos, tile)
    remainder = color_tiles[board_tile_count:] + wind_tiles
    shuffle(remainder, rng)
    players = []
    for index, name in enumerate(stripped_names):
        deal_position = (index - first_player_index) % player_count
        dealt = remainder[deal_position::player_count]
        players.append(
            Player(
                name,
                dealt[5:],
                dealt[:5],
                sunstones=config.sunstones,
                halfstones=config.halfstones,
            )
        )
    return board, players


def create_game(
    names: Sequence[str],
    first_player_index: int,
    seed: int | None = None,
    setup: SetupKind = SetupKind.STANDARD,
    timed: TimedMode = TimedMode.NONE,
    kinds: Sequence[PlayerKind] | None = None,
    difficulty: Difficulty = Difficulty.NORMAL,
) -> Game:
    # Deferred: UI imports latice.game_factory and its import-boundary test
    # requires no rules modules loaded eagerly.
    from latice.board import Board
    from latice.game import Game
    from latice.player import (
        _validate_setup,
        kiddie_setup,
        standard_setup,
        tournament_setup,
    )
    from latice.scoring import ScoringMode

    if not isinstance(setup, SetupKind):
        raise TypeError("setup must be a SetupKind")
    if not isinstance(timed, TimedMode):
        raise TypeError("timed must be a TimedMode")
    if not isinstance(difficulty, Difficulty):
        raise TypeError("difficulty must be a Difficulty")
    rng = random.Random(seed)
    stripped_names = _validate_setup(names, rng)
    _validate_first_player_index(first_player_index, len(stripped_names))
    if kinds is None:
        normalized_kinds = tuple(
            PlayerKind.HUMAN for _ in stripped_names
        )
    else:
        if isinstance(kinds, (str, bytes)) or not isinstance(kinds, Sequence):
            raise TypeError("kinds must be a sequence of PlayerKind")
        normalized_kinds = tuple(kinds)
        if len(normalized_kinds) != len(stripped_names):
            raise ValueError("kinds must match player count")
        if not all(
            isinstance(kind, PlayerKind) for kind in normalized_kinds
        ):
            raise TypeError("kinds must contain only PlayerKind values")
    if (
        timed in (TimedMode.REGULATION, TimedMode.BLITZ, TimedMode.BULLET)
        and len(stripped_names) != 2
    ):
        raise ValueError("chess clock requires exactly two players")
    if setup is SetupKind.STANDARD:
        board = Board()
        players = standard_setup(stripped_names, rng)
        mode = ScoringMode.STANDARD
    elif setup is SetupKind.TOURNAMENT:
        board = Board()
        players = tournament_setup(stripped_names, rng)
        mode = ScoringMode.STANDARD
    elif setup is SetupKind.KIDDIE:
        board = Board()
        players = kiddie_setup(stripped_names, rng)
        mode = ScoringMode.KIDDIE
    else:
        board, players = _preset_setup(stripped_names, rng, first_player_index, setup)
        mode = ScoringMode.STANDARD
    for player, kind in zip(players, normalized_kinds):
        player.kind = kind
    return Game(
        board,
        players,
        first_player_index,
        rng,
        mode,
        timed.make_clock(),
        difficulty=difficulty,
        ai_rng=random.Random(seed),
    )
