from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from latice.game import Game


def create_game(
    names: Sequence[str], first_player_index: int, seed: int | None = None
) -> Game:
    import random

    from latice.board import Board
    from latice.game import Game
    from latice.player import standard_setup

    rng = random.Random(seed)
    players = standard_setup(names, rng)
    return Game(Board(), players, first_player_index, rng)
