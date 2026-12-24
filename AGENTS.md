# AGENTS.md

## Project

Pygame-ce implementation of the Latice board game. Source is in `src/latice/`
and tests are in `tests/`. `src/latice/__main__.py` holds the placeholder window
entry point `main()`, exposed as both `python -m latice` and the `latice`
console script.

## Commands

Use uv for everything. `.python-version` pins Python 3.14 (`requires-python` is
`>=3.12`), and `uv.lock` is committed.

- `uv sync` installs dependencies locally; CI uses `uv sync --locked`.
- `uv run ruff check .` lints with line length 99 and ruff defaults.
- `uv run pytest` runs the suite; run `uv run pytest tests/test_smoke.py` for
  just the smoke test.
- `uv run latice` or `uv run python -m latice` opens the placeholder window.

CI runs `uv sync --locked`, `uv run ruff check .`, then `uv run pytest` on
Ubuntu with Python 3.14, so regenerate `uv.lock` when dependencies change.

## Gotchas

- The runtime dependency is `pygame-ce`, not `pygame`; `pygame` 2.6.1 has no
  wheel for Python 3.14. Imports stay `import pygame`.
- Under `SDL_VIDEODRIVER=dummy`, `main()` creates the display and returns
  without entering the event loop. The smoke test relies on that to exit; keep
  the early return or the test will hang.
- The console script and module entry share `src/latice/__main__.py:main`.
