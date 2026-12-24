from latice.game_factory import create_game
from latice.ui import app as ui_app
from latice.ui.screens import GameFactory


def main(
    game_factory: GameFactory = create_game, seed: int | None = None
) -> None:
    ui_app.main(game_factory=game_factory, seed=seed)


if __name__ == "__main__":
    main()
