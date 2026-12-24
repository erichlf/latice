import random
from collections.abc import Sequence

from latice.board import Board
from latice.game import Game
from latice.player import standard_setup
from latice.ui import app as ui_app
from latice.ui.screens import GameFactory


def create_game(
    names: Sequence[str], first_player_index: int, seed: int | None = None
) -> Game:
    rng = random.Random(seed)
    players = standard_setup(names, rng)
    return Game(Board(), players, first_player_index, rng)


def main(
    game_factory: GameFactory = create_game, seed: int | None = None
) -> None:
    ui_app.main(game_factory=game_factory, seed=seed)


if __name__ == "__main__":
    main()
