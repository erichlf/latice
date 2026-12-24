from dataclasses import dataclass

import pygame

MARGIN = 24
GAP = 16
TITLE_HEIGHT = 64
BOARD_DIMENSION = 9


@dataclass(frozen=True)
class Layout:
    window_size: tuple[int, int]
    content_rect: pygame.Rect
    title_rect: pygame.Rect
    board_rect: pygame.Rect
    rack_rect: pygame.Rect
    panel_rect: pygame.Rect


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
    rack_rect = pygame.Rect(
        board_rect.x,
        board_rect.bottom + GAP,
        board_side,
        rack_height,
    )
    return Layout(
        window_size, content_rect, title_rect, board_rect, rack_rect, panel_rect
    )
