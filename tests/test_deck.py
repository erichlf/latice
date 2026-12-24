import random
from collections import Counter

import pytest

from latice.tiles import WIND_TILE, Color, Shape, Tile, build_deck, shuffle


def test_build_deck_has_84_tiles():
    assert len(build_deck()) == 84


def test_build_deck_has_two_of_each_color_shape_combination():
    counts = Counter(build_deck())
    color_tiles = [tile for tile in counts if not tile.is_wind]
    assert len(color_tiles) == 36
    for color in Color:
        for shape in Shape:
            assert counts[Tile(color, shape)] == 2


def test_build_deck_has_12_wind_tiles():
    deck = build_deck()
    wind = [tile for tile in deck if tile.is_wind]
    assert len(wind) == 12
    assert all(tile == WIND_TILE for tile in wind)


def test_build_deck_order():
    deck = build_deck()
    expected = [Tile(color, shape) for color in Color for shape in Shape for _ in range(2)]
    assert deck[:72] == expected
    assert all(tile == WIND_TILE for tile in deck[72:])


def test_build_deck_returns_new_list_each_call():
    first = build_deck()
    second = build_deck()
    assert first is not second
    assert first == second


def test_shuffle_returns_none_and_reorders_in_place():
    deck = build_deck()
    original = list(deck)
    result = shuffle(deck, random.Random(1))
    assert result is None
    assert deck != original
    assert Counter(deck) == Counter(original)


def test_shuffle_is_deterministic_for_same_seed():
    first = build_deck()
    second = build_deck()
    shuffle(first, random.Random(42))
    shuffle(second, random.Random(42))
    assert first == second


def test_shuffle_matches_python_random_shuffle_for_same_seed():
    deck = build_deck()
    expected = build_deck()
    random.Random(42).shuffle(expected)
    shuffle(deck, random.Random(42))
    assert deck == expected


def test_shuffle_without_rng_raises_type_error():
    with pytest.raises(TypeError):
        shuffle(build_deck())
