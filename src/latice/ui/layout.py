from collections.abc import Sequence
from dataclasses import FrozenInstanceError

import pygame

MARGIN = 24
GAP = 16
TITLE_HEIGHT = 64
BOARD_DIMENSION = 9


class Layout:
    def __init__(
        self,
        window_size: tuple[int, int],
        content_rect: Sequence[int],
        title_rect: Sequence[int],
        board_rect: Sequence[int],
        panel_rect: Sequence[int],
    ) -> None:
        object.__setattr__(self, "window_size", tuple(window_size))
        object.__setattr__(self, "_content_rect", pygame.Rect(content_rect))
        object.__setattr__(self, "_title_rect", pygame.Rect(title_rect))
        object.__setattr__(self, "_board_rect", pygame.Rect(board_rect))
        object.__setattr__(self, "_panel_rect", pygame.Rect(panel_rect))

    def __setattr__(self, name: str, value: object) -> None:
        raise FrozenInstanceError(f"cannot assign to field {name!r}")

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Layout):
            return NotImplemented
        return (
            self.window_size == other.window_size
            and self._content_rect == other._content_rect
            and self._title_rect == other._title_rect
            and self._board_rect == other._board_rect
            and self._panel_rect == other._panel_rect
        )

    def __repr__(self) -> str:
        return (
            f"Layout({self.window_size!r}, {self._content_rect!r}, "
            f"{self._title_rect!r}, {self._board_rect!r}, "
            f"{self._panel_rect!r})"
        )

    @property
    def content_rect(self) -> pygame.Rect:
        return pygame.Rect(self._content_rect)

    @property
    def title_rect(self) -> pygame.Rect:
        return pygame.Rect(self._title_rect)

    @property
    def board_rect(self) -> pygame.Rect:
        return pygame.Rect(self._board_rect)

    @property
    def rack_rect(self) -> pygame.Rect:
        board = self._board_rect
        return pygame.Rect(
            board.x,
            board.bottom + GAP,
            board.width,
            board.width // BOARD_DIMENSION,
        )

    @property
    def panel_rect(self) -> pygame.Rect:
        return pygame.Rect(self._panel_rect)


def compute_layout(window_size: tuple[int, int]) -> Layout:
    width, height = window_size
    content_rect = pygame.Rect(
        MARGIN, MARGIN, width - 2 * MARGIN, height - 2 * MARGIN
    )
    title_rect = pygame.Rect(
        content_rect.x, content_rect.y, content_rect.width, TITLE_HEIGHT
    )
    body_top = title_rect.bottom + GAP
    body_height = content_rect.height - TITLE_HEIGHT - GAP
    panel_width = int(content_rect.width * 0.25)
    panel_rect = pygame.Rect(
        content_rect.right - panel_width, body_top, panel_width, body_height
    )
    board_area_width = content_rect.width - panel_width - GAP
    board_side = min(board_area_width, body_height - GAP)
    while board_side + GAP + board_side // BOARD_DIMENSION > body_height:
        board_side -= 1
    rack_height = board_side // BOARD_DIMENSION
    group_height = board_side + GAP + rack_height
    board_rect = pygame.Rect(
        content_rect.x + (board_area_width - board_side) // 2,
        body_top + (body_height - group_height) // 2,
        board_side,
        board_side,
    )
    return Layout(window_size, content_rect, title_rect, board_rect, panel_rect)
