# Latice

[![CI](https://github.com/erichlf/latice/actions/workflows/ci.yml/badge.svg)](https://github.com/erichlf/latice/actions/workflows/ci.yml)

Pygame-ce implementation of the Latice board game for 2 to 4 local players on one computer. The [Latice how-to-play page](https://latice.com/how-to-play) is further reading on the game's matching, stones, and wind tiles.

## Requirements and installation

uv is required. `pyproject.toml` requires Python >= 3.12, and `.python-version` pins 3.14 so uv uses Python 3.14. Install the project and its dependencies, including the pygame-ce runtime dependency from `uv.lock`, with:

```sh
uv sync
```

## Run the game

Start the game with `uv run latice` or `uv run python -m latice`. Both commands open the setup screen.

## Modes

| Group | Option | Details |
| --- | --- | --- |
| Board setup | Standard | Empty board. |
| Board setup | Tournament-style | Empty board, with color and wind tiles dealt evenly. |
| Board setup | Kiddie | No wind tiles, one move per turn. |
| Board setup | Fast Start | 9 pre-placed tiles and 1 sunstone each. |
| Board setup | Spike | 21 pre-placed tiles, 1 sunstone and 1 halfstone each. |
| Board setup | Endgame | 33 pre-placed tiles and 2 sunstones each. |
| Timed mode | No timer | No timer. |
| Timed mode | 1-minute turn timer | 60 seconds per turn. |
| Timed mode | Regulation chess clock | 300 seconds plus a 6 second increment. |
| Timed mode | Blitz chess clock | 180 seconds plus a 5 second increment. |
| Timed mode | Bullet chess clock | 90 seconds plus a 4 second increment. |
| Match type | Single game | 1 win. |
| Match type | Normal match | 2 wins. |
| Match type | Championship match | 3 wins. |

Chess clocks require exactly 2 players.

## Controls

On the setup screen, Tab and Shift+Tab move focus, and the arrow keys change the focused player count, starting player, or mode group. Enter and Space advance focus or press Start. Keys 2, 3, and 4 set the player count when the count control has focus. Backspace edits the focused name field, and typed text goes to that field.

In a game, click a rack tile and then click a board square, or drag a rack tile onto a board square. Legal squares highlight. Use End Turn, Exchange, and Buy Wind from the action panel. Right-click or Esc cancels the current selection, exchange mode, wind mode, or pending payment. Losing window focus also cancels.

See [PLAYER_GUIDE.md](PLAYER_GUIDE.md) for how to play and all controls.

## Development

```sh
uv run pytest
uv run pytest tests/test_smoke.py
uv run ruff check .
uv run python tools/generate_assets.py
```

`uv run pytest` runs the test suite, and `uv run pytest tests/test_smoke.py` runs only the smoke test. `uv run ruff check .` runs lint. `uv run python tools/generate_assets.py` regenerates the tile and icon PNGs from the SVG sources. It accepts an optional output directory argument, and without one it writes PNG files into `src/latice/assets/images` next to the source SVG files.

CI runs `uv sync --locked`, `uv run ruff check .`, and `uv run pytest` on Ubuntu.

Project layout:

- `src/latice/` holds the engine modules.
- `src/latice/ui/` holds the Pygame screens and layout code.
- `src/latice/assets/images/` holds the image assets.
- `tests/` holds the test suite.
- `tools/generate_assets.py` converts the source SVGs into PNGs.

Gotchas:

- The runtime dependency is `pygame-ce`. Imports stay `import pygame`.
- Under `SDL_VIDEODRIVER=dummy`, `main()` creates the display and returns without entering the event loop, so the smoke test exits.

For the full rules summary and controls, see [PLAYER_GUIDE.md](PLAYER_GUIDE.md).
