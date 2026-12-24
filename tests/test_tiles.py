from dataclasses import FrozenInstanceError

import pytest

from latice.tiles import Color, Shape, Tile, WIND_TILE


def test_color_members_in_declared_order():
    assert [c.name for c in Color] == [
        "YELLOW",
        "NAVY",
        "PURPLE",
        "RED",
        "GREEN",
        "TEAL",
    ]


def test_shape_members_in_declared_order():
    assert [s.name for s in Shape] == [
        "FEATHER",
        "BIRD",
        "TURTLE",
        "FLOWER",
        "GECKO",
        "DOLPHIN",
    ]


def test_equal_copies_compare_equal_and_hash_equal():
    a = Tile(Color.YELLOW, Shape.BIRD)
    b = Tile(Color.YELLOW, Shape.BIRD)
    assert a == b
    assert hash(a) == hash(b)


def test_different_tiles_do_not_compare_equal():
    assert Tile(Color.YELLOW, Shape.BIRD) != Tile(Color.NAVY, Shape.BIRD)
    assert Tile(Color.YELLOW, Shape.BIRD) != Tile(Color.YELLOW, Shape.TURTLE)
    assert Tile(Color.YELLOW, Shape.BIRD) != Tile(None, None)


def test_tile_is_immutable():
    tile = Tile(Color.YELLOW, Shape.BIRD)
    with pytest.raises(FrozenInstanceError):
        tile.color = Color.NAVY
    with pytest.raises(FrozenInstanceError):
        tile.shape = Shape.TURTLE


def test_wind_tile_with_both_none_is_valid():
    tile = Tile(None, None)
    assert tile.color is None
    assert tile.shape is None


@pytest.mark.parametrize(("color", "shape"), [(Color.YELLOW, None), (None, Shape.BIRD)])
def test_tile_with_only_one_none_field_raises_value_error(color, shape):
    with pytest.raises(ValueError):
        Tile(color, shape)


@pytest.mark.parametrize(("color", "shape"), [("yellow", Shape.BIRD), (Color.YELLOW, "bird")])
def test_tile_with_wrong_field_type_raises_type_error(color, shape):
    with pytest.raises(TypeError):
        Tile(color, shape)


def test_wind_tile_and_is_wind():
    assert WIND_TILE.color is None
    assert WIND_TILE.shape is None
    assert WIND_TILE.is_wind is True
    assert Tile(Color.YELLOW, Shape.BIRD).is_wind is False
    assert Tile(None, None) == WIND_TILE


def test_wind_tiles_compare_equal_and_hash_equal():
    a = Tile(None, None)
    b = Tile(None, None)
    assert a == b
    assert hash(a) == hash(b)
    assert a == WIND_TILE
    assert hash(a) == hash(WIND_TILE)


def test_matches_shared_color():
    a = Tile(Color.YELLOW, Shape.BIRD)
    b = Tile(Color.YELLOW, Shape.TURTLE)
    assert a.matches(b) is True
    assert b.matches(a) is True
    assert a != b


def test_matches_shared_shape():
    a = Tile(Color.YELLOW, Shape.BIRD)
    b = Tile(Color.NAVY, Shape.BIRD)
    assert a.matches(b) is True
    assert b.matches(a) is True
    assert a != b


def test_matches_neither_shared():
    a = Tile(Color.YELLOW, Shape.BIRD)
    b = Tile(Color.NAVY, Shape.TURTLE)
    assert a.matches(b) is False
    assert b.matches(a) is False


def test_matches_identical_tile():
    a = Tile(Color.YELLOW, Shape.BIRD)
    b = Tile(Color.YELLOW, Shape.BIRD)
    assert a.matches(b) is True
    assert b.matches(a) is True


def test_matches_is_symmetric_for_all_color_tile_pairs():
    tiles = [Tile(color, shape) for color in Color for shape in Shape]
    for a in tiles:
        for b in tiles:
            assert a.matches(b) == b.matches(a)


def test_wind_never_matches():
    tiles = [Tile(color, shape) for color in Color for shape in Shape]
    assert WIND_TILE.matches(WIND_TILE) is False
    for tile in tiles:
        assert WIND_TILE.matches(tile) is False
        assert tile.matches(WIND_TILE) is False
