from __future__ import annotations

import math
import random
from functools import lru_cache

import pygame

Color = tuple[int, int, int]
Fill = tuple[int, int, int, int] | Color

SHADOW_OFFSET = 12


def _lerp(start: Color, end: Color, amount: float) -> Color:
    return tuple(
        round(start[index] + (end[index] - start[index]) * amount)
        for index in range(3)
    )  # type: ignore[return-value]


def _add_glow(
    surface: pygame.Surface,
    center: tuple[int, int],
    radius: int,
    color: Color,
    steps: int = 36,
) -> None:
    if radius <= 0:
        return
    glow = pygame.Surface(surface.get_size())
    glow.fill((0, 0, 0))
    for step in range(steps, 0, -1):
        fraction = 1.0 - step / steps
        ring_radius = max(1, int(radius * step / steps))
        level = fraction**1.8
        ring = tuple(int(channel * level) for channel in color)
        pygame.draw.circle(glow, ring, center, ring_radius)
    surface.blit(glow, (0, 0), special_flags=pygame.BLEND_RGB_ADD)


def _wave_points(
    width: int, base_y: float, amplitude: float, phase: float
) -> list[tuple[int, int]]:
    points = []
    for x in range(-20, width + 41, 20):
        y = base_y + amplitude * math.sin(x / 115.0 + phase)
        y += amplitude * 0.35 * math.sin(x / 53.0 + phase * 1.7)
        points.append((x, round(y)))
    return points


def _draw_jellyfish(surface: pygame.Surface, width: int, height: int) -> None:
    layer = pygame.Surface((width, height), pygame.SRCALPHA)
    cx = int(width * 0.895)
    cy = int(height * 0.052)
    radius = max(24, int(min(width, height) * 0.052))
    dome = pygame.Rect(cx - radius, cy - radius // 2, radius * 2, radius)
    pygame.draw.ellipse(layer, (90, 242, 224, 20), dome)
    pygame.draw.ellipse(layer, (120, 248, 233, 58), dome, width=2)
    for offset, length, sway in (
        (-radius * 0.55, radius * 1.7, -6),
        (-radius * 0.15, radius * 2.0, 5),
        (radius * 0.25, radius * 1.75, -4),
        (radius * 0.58, radius * 1.35, 7),
    ):
        points = []
        for index in range(15):
            t = index / 14
            x = cx + offset + math.sin(t * math.pi * 2 + sway) * 7
            y = dome.bottom - 2 + t * length
            points.append((round(x), round(y)))
        pygame.draw.aalines(layer, (120, 248, 233, 88), False, points)
    surface.blit(layer, (0, 0))


@lru_cache(maxsize=8)
def abyss_background(size: tuple[int, int]) -> pygame.Surface:
    width, height = size
    surface = pygame.Surface(size)
    top = (2, 11, 21)
    middle = (4, 26, 42)
    bottom = (6, 44, 60)
    for y in range(height):
        t = y / max(1, height - 1)
        if t < 0.5:
            color = _lerp(top, middle, t / 0.5)
        else:
            color = _lerp(middle, bottom, (t - 0.5) / 0.5)
        pygame.draw.line(surface, color, (0, y), (width, y))

    _add_glow(
        surface,
        (int(width * 0.84), int(height * -0.04)),
        int(width * 0.44),
        (14, 100, 94),
    )
    _add_glow(
        surface,
        (int(width * 0.02), int(height * 1.08)),
        int(width * 0.46),
        (18, 34, 98),
    )
    _add_glow(
        surface,
        (int(width * 0.5), int(height * 1.02)),
        int(width * 0.36),
        (8, 26, 58),
        28,
    )

    rng = random.Random(17 + width * 3 + height)
    star_colors = [(109, 247, 225), (117, 216, 255), (166, 247, 232), (142, 156, 255)]
    for _ in range(46):
        x = rng.randint(2, width - 3)
        y = rng.randint(2, height - 3)
        radius = rng.choice((1, 1, 2, 2, 2, 3))
        color = rng.choice(star_colors)
        level = rng.uniform(0.22, 0.62)
        pygame.draw.circle(surface, tuple(int(c * level) for c in color), (x, y), radius)
        if radius > 1:
            halo = tuple(int(c * level * 0.28) for c in color)
            pygame.draw.circle(surface, halo, (x, y), radius + 2, width=1)

    for phase, base, amplitude, color in (
        (0.4, 0.88, 14.0, (18, 76, 86)),
        (1.9, 0.925, 10.0, (17, 54, 96)),
    ):
        points = _wave_points(width, height * base, amplitude, phase)
        pygame.draw.aalines(surface, color, False, points)

    _draw_jellyfish(surface, width, height)
    return surface


@lru_cache(maxsize=512)
def _round_surface(
    size: tuple[int, int],
    radius: int,
    fill: Fill,
    border: Fill | None,
    border_width: int,
    accent_top: Fill | None = None,
    accent_margin: int = 0,
) -> pygame.Surface:
    surface = pygame.Surface(size, pygame.SRCALPHA)
    rect = surface.get_rect()
    clamped = min(radius, max(0, min(size) // 2))
    if fill[3] if len(fill) == 4 else 255:
        pygame.draw.rect(surface, fill, rect, border_radius=clamped)
    if border is not None and border_width > 0:
        pygame.draw.rect(
            surface, border, rect, width=border_width, border_radius=clamped
        )
    if accent_top is not None:
        top = 2 if size[1] > 8 else 0
        left = min(accent_margin, max(0, size[0] // 2 - 1))
        right = max(left + 1, size[0] - left)
        pygame.draw.rect(
            surface,
            accent_top,
            pygame.Rect(left, top, right - left, 3),
            border_radius=2,
        )
    return surface


def draw_round_rect(
    surface: pygame.Surface,
    rect: pygame.Rect,
    *,
    radius: int,
    fill: Fill,
    border: Fill | None = None,
    border_width: int = 1,
) -> None:
    if rect.width <= 0 or rect.height <= 0:
        return
    overlay = _round_surface(
        rect.size, radius, tuple(fill), None if border is None else tuple(border), border_width
    )
    surface.blit(overlay, rect.topleft)


@lru_cache(maxsize=128)
def _shadow_surface(
    size: tuple[int, int], radius: int, alpha: int, grow: int
) -> pygame.Surface:
    surface = pygame.Surface((size[0] + 2 * grow, size[1] + 2 * grow), pygame.SRCALPHA)
    outer = pygame.Rect(grow // 2, grow // 2, surface.get_width() - grow, surface.get_height() - grow)
    inner = pygame.Rect(grow, grow, size[0], size[1])
    pygame.draw.rect(
        surface,
        (0, 2, 8, max(0, alpha // 3)),
        outer,
        border_radius=radius + max(1, grow // 2),
    )
    pygame.draw.rect(
        surface,
        (0, 2, 8, max(0, alpha - alpha // 3)),
        inner,
        border_radius=radius,
    )
    return surface


def draw_panel(
    surface: pygame.Surface,
    rect: pygame.Rect,
    *,
    radius: int,
    fill: Fill,
    border: Fill | None = None,
    border_width: int = 1,
    accent_top: Fill | None = None,
    accent_margin: int = 16,
    shadow_alpha: int = 110,
    shadow_grow: int = 8,
    shadow_offset: int = SHADOW_OFFSET,
) -> None:
    if rect.width <= 0 or rect.height <= 0:
        return
    if shadow_alpha > 0:
        grow = max(2, shadow_grow)
        shadow = _shadow_surface(rect.size, radius, shadow_alpha, grow)
        surface.blit(
            shadow,
            (rect.x - grow, rect.y - grow + shadow_offset),
        )
    body = _round_surface(
        rect.size,
        radius,
        tuple(fill),
        None if border is None else tuple(border),
        border_width,
        None if accent_top is None else tuple(accent_top),
        accent_margin,
    )
    surface.blit(body, rect.topleft)


def draw_button(
    surface: pygame.Surface,
    rect: pygame.Rect,
    label: str,
    font: pygame.font.Font,
    *,
    primary: bool,
    enabled: bool,
    radius: int = 11,
    arrow: bool = False,
) -> None:
    if primary and enabled:
        fill: Fill = (65, 232, 206, 255)
        border: Fill = (160, 255, 244, 120)
        text_color: Color = (3, 33, 41)
        shadow_alpha = 70
    elif primary:
        fill = (12, 48, 62, 220)
        border = (98, 178, 188, 48)
        text_color = (100, 143, 154)
        shadow_alpha = 0
    elif enabled:
        fill = (9, 45, 63, 214)
        border = (134, 228, 231, 72)
        text_color = (223, 249, 252)
        shadow_alpha = 28
    else:
        fill = (9, 39, 55, 118)
        border = (108, 168, 178, 30)
        text_color = (100, 137, 148)
        shadow_alpha = 0
    if shadow_alpha:
        draw_round_rect(
            surface,
            rect.move(0, 6),
            radius=radius,
            fill=(0, 3, 9, shadow_alpha),
        )
    draw_round_rect(
        surface,
        rect,
        radius=radius,
        fill=fill,
        border=border,
        border_width=1,
    )
    text = label + ("  →" if arrow and enabled else "")
    rendered = font.render(text, True, text_color)
    surface.blit(rendered, rendered.get_rect(center=rect.center))


def draw_wave_logo(
    surface: pygame.Surface,
    rect: pygame.Rect,
    *,
    fill: Fill,
    border: Fill,
    icon_color: Color,
) -> None:
    draw_round_rect(
        surface,
        rect,
        radius=max(8, rect.width // 4),
        fill=fill,
        border=border,
        border_width=1,
    )
    points_one = []
    points_two = []
    steps = 14
    left = rect.x + rect.width * 0.24
    right = rect.x + rect.width * 0.76
    for index in range(steps + 1):
        t = index / steps
        x = left + (right - left) * t
        wave = math.sin(t * math.pi * 3) * rect.height * 0.075
        points_one.append((x, rect.centery - rect.height * 0.11 + wave))
        points_two.append((x, rect.centery + rect.height * 0.12 - wave))
    width = max(2, round(rect.width * 0.055))
    pygame.draw.aalines(surface, icon_color, False, points_one)
    pygame.draw.aalines(surface, icon_color, False, points_two)
    if width > 2:
        pygame.draw.lines(surface, icon_color, False, points_one, width=width - 1)
        pygame.draw.lines(surface, icon_color, False, points_two, width=width - 1)


@lru_cache(maxsize=32)
def sun_marker(size: int, color: Color = (255, 209, 102)) -> pygame.Surface:
    surface = pygame.Surface((size, size), pygame.SRCALPHA)
    center = size / 2
    core = size * 0.155
    outer = size * 0.43
    inner = size * 0.25
    for index in range(8):
        angle = index * math.pi / 4
        side = angle + math.pi / 2
        tip = (center + math.cos(angle) * outer, center + math.sin(angle) * outer)
        left = (
            center + math.cos(side) * size * 0.065 + math.cos(angle) * inner,
            center + math.sin(side) * size * 0.065 + math.sin(angle) * inner,
        )
        right = (
            center - math.cos(side) * size * 0.065 + math.cos(angle) * inner,
            center - math.sin(side) * size * 0.065 + math.sin(angle) * inner,
        )
        pygame.draw.polygon(surface, color, (tip, left, right))
    pygame.draw.circle(surface, color, (round(center), round(center)), round(core))
    return surface


@lru_cache(maxsize=32)
def moon_marker(size: int, color: Color = (143, 204, 255)) -> pygame.Surface:
    surface = pygame.Surface((size, size), pygame.SRCALPHA)
    radius = size * 0.215
    cx = size * 0.445
    cy = size * 0.545
    pygame.draw.circle(surface, color, (round(cx), round(cy)), round(radius))
    cut_x = size * 0.57
    cut_y = size * 0.43
    pygame.draw.circle(
        surface, (0, 0, 0, 0), (round(cut_x), round(cut_y)), round(radius * 0.9)
    )
    star_center = (size * 0.735, size * 0.31)
    outer = size * 0.085
    inner = size * 0.034
    points = []
    for index in range(8):
        angle = -math.pi / 2 + index * math.pi / 4
        length = outer if index % 2 == 0 else inner
        points.append(
            (
                star_center[0] + math.cos(angle) * length,
                star_center[1] + math.sin(angle) * length,
            )
        )
    pygame.draw.polygon(surface, color, points)
    return surface


def draw_avatar(
    surface: pygame.Surface,
    center: tuple[int, int],
    radius: int,
    number: int | str,
    font: pygame.font.Font,
    *,
    fill: Fill,
    border: Fill | None,
    text_color: Color,
) -> None:
    rect = pygame.Rect(0, 0, radius * 2, radius * 2)
    rect.center = center
    draw_round_rect(
        surface,
        rect,
        radius=radius,
        fill=fill,
        border=border,
        border_width=1 if border is not None else 0,
    )
    label = font.render(str(number), True, text_color)
    surface.blit(label, label.get_rect(center=center))
