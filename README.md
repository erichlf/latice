# Latice

[![CI](https://github.com/erichlf/latice/actions/workflows/ci.yml/badge.svg)](https://github.com/erichlf/latice/actions/workflows/ci.yml)

Pygame-ce implementation of the Latice board game for 2 to 4 players on one
computer, with any mix of human and computer players. The [Latice how-to-play
page](https://latice.com/how-to-play) is further reading on the game's matching,
stones, and wind tiles.

## Requirements and installation

uv is required. `pyproject.toml` requires Python >= 3.12, and `.python-version`
pins 3.14 so uv uses Python 3.14. Install the project and its dependencies,
including the pygame-ce runtime dependency from `uv.lock`, with:

```sh
uv sync
```

## Run the game

Start the game with `uv run latice` or `uv run python -m latice`. Both commands
open the setup screen.

## Modes

| Group | Option | Details |
| --- | --- | --- |
| Player slot | Human | You control that player slot. |
| Player slot | Computer | The game plays full legal turns for that slot automatically. Computer slots are named Computer 1, Computer 2, and so on in slot order. |
| Computer difficulty | Easy | Random legal placement, with no paid extra moves, wind plays, or wind buys. |
| Computer difficulty | Normal | Best immediate placement, paid extra placements, and wind plays or exchanges when they help. |
| Computer difficulty | Hard | Looks ahead at the resulting position for placements, wind plays, exchanges, and stone spending. |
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

On the setup screen, each player slot has an independent Human or Computer
toggle, so any mix is allowed, including all computer players. Computer slots
show automatic names (Computer 1, Computer 2, and so on) and their name fields
are disabled; switching a slot back to Human restores the human name typed
before. One Difficulty control sets Easy, Normal, or Hard for every computer
player in the game, and defaults to Normal. It has no effect when every slot is
Human.

## Controls

On the setup screen, Tab and Shift+Tab move focus, arrow keys change the
focused setting, and Enter or Space advances focus or presses Start. In a game,
click a rack tile and then a board square, or drag a rack tile onto a board
square. The action panel has End Turn, Undo, Exchange, Buy Wind, and Resign.
Click Undo or press Ctrl+Z to reverse the latest completed action, whichever
player made it, including placements, wind plays, exchanges, and Buy Wind.
Repeated Undo or Ctrl+Z steps back across turns one action at a time; there is
no redo. If a human ends their turn and undoes before the computer acts, the
human's action is reversed and control returns to that human player. Undo is
unavailable while a payment, exchange selection, or wind mode is in progress,
and it is disabled once the game has an outcome. Undo restores the board,
racks, pools, stones, discard pile, turn state, clocks, and random state, and
it remains available during a computer player's turn.

Click Resign on your turn to open a confirmation dialog naming you and stating
whether you will lose the game or be out while play continues. Resign confirms
and Cancel or Esc closes the dialog, leaving the game as it was; clocks keep
running while the dialog is open. Confirming in a 2 player game ends the game
at once with the opponent as winner. In a 3 or 4 player game the resigned
player is out and skipped on later turns, their placed tiles stay on the board,
and the remaining players play on until one of them plays their last tile, only
one player is left, or no remaining player has a legal action. In that last
case the remaining player with the fewest tiles left wins, and a tie is
possible. The panel marks a resigned player as out. A resignation clears the
undo history, so Undo cannot reverse it, but actions taken after the resignation
can still be undone one at a time back to it. Resign is disabled during a
computer turn and when there is no game or the game is over, and it does nothing
during a payment choice, exchange selection, or wind mode.

Right-click or Esc cancels the current selection or mode. During a computer
player's turn, other game mouse and keyboard input is ignored while the
computer plays its legal actions automatically about every 0.6 seconds, but
Undo and Ctrl+Z still work and computer play resumes from the restored state.

See [PLAYER_GUIDE.md](PLAYER_GUIDE.md) for how to play and all controls.

## Development

```sh
uv run pytest
uv run pytest tests/test_smoke.py
uv run ruff check .
uv run python tools/generate_assets.py
```

`uv run pytest` runs the test suite, and `uv run pytest tests/test_smoke.py`
runs only the smoke test. `uv run ruff check .` runs lint.
`uv run python tools/generate_assets.py` regenerates the tile and icon PNGs
from the SVG sources. It accepts an optional output directory argument, and
without one it writes PNG files into `src/latice/assets/images` next to the
source SVG files.

CI runs `uv sync --locked`, `uv run ruff check .`, and `uv run pytest` on
Ubuntu.

Project layout:

- `src/latice/` holds the engine modules.
- `src/latice/ui/` holds the Pygame screens and layout code.
- `src/latice/assets/images/` holds the image assets.
- `tests/` holds the test suite.
- `tools/generate_assets.py` converts the source SVGs into PNGs.

Gotchas:

- The runtime dependency is `pygame-ce`. Imports stay `import pygame`.
- Under `SDL_VIDEODRIVER=dummy`, `main()` creates the display and returns
  without entering the event loop, so the smoke test exits.
