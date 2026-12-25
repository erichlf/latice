from latice.ui import app as ui_app
from latice.ui.screens import Starter


def main(starter: Starter | None = None, seed: int | None = None) -> None:
    ui_app.main(starter=starter, seed=seed)


if __name__ == "__main__":
    main()
