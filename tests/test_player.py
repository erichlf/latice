import random
from collections import Counter

import pytest

from latice.player import Player, standard_setup
from latice.tiles import WIND_TILE, Color, Shape, Tile, build_deck

RED_BIRD = Tile(Color.RED, Shape.BIRD)
NAVY_TURTLE = Tile(Color.NAVY, Shape.TURTLE)


def test_player_defaults():
    player = Player("Alice")
    assert player.name == "Alice"
    assert player.pool == []
    assert player.rack == []
    assert player.sunstones == 0
    assert player.halfstones == 0
    assert player.remaining_tiles == 0


def test_player_strips_name_and_accepts_stone_overrides():
    player = Player("  Alice  ", sunstones=3, halfstones=2)
    assert player.name == "Alice"
    assert player.sunstones == 3
    assert player.halfstones == 2


def test_player_copies_pool_and_rack_in_both_directions():
    pool = [RED_BIRD, NAVY_TURTLE]
    rack = [WIND_TILE]
    player = Player("Alice", pool, rack)
    assert player.pool == pool
    assert player.rack == rack
    assert player.pool is not pool
    assert player.rack is not rack

    pool.append(WIND_TILE)
    rack.append(RED_BIRD)
    assert player.pool == [RED_BIRD, NAVY_TURTLE]
    assert player.rack == [WIND_TILE]

    player.pool.append(WIND_TILE)
    player.rack.clear()
    assert pool == [RED_BIRD, NAVY_TURTLE, WIND_TILE]
    assert rack == [WIND_TILE, RED_BIRD]


def test_player_equality_and_unhashable():
    assert Player("Alice", [RED_BIRD], [WIND_TILE]) == Player(
        "Alice", [RED_BIRD], [WIND_TILE]
    )
    assert Player("Alice") != Player("Bob")
    assert Player("Alice", sunstones=1) != Player("Alice", sunstones=2)
    with pytest.raises(TypeError):
        hash(Player("Alice"))


def test_remaining_tiles_tracks_list_mutation():
    player = Player("Alice", [RED_BIRD], [NAVY_TURTLE])
    assert player.remaining_tiles == 2
    player.pool.append(WIND_TILE)
    assert player.remaining_tiles == 3
    player.rack.clear()
    assert player.remaining_tiles == 2


def test_player_accepts_wind_and_any_pool_size():
    pool = [WIND_TILE] * 80
    player = Player("Alice", pool, [WIND_TILE] * 5)
    assert player.remaining_tiles == 85


@pytest.mark.parametrize("name", [None, 42, b"Alice", ["Alice"]])
def test_player_non_str_name_raises_type_error(name):
    with pytest.raises(TypeError):
        Player(name)


@pytest.mark.parametrize("name", ["", "   ", "\t\n"])
def test_player_empty_name_raises_value_error(name):
    with pytest.raises(ValueError):
        Player(name)


@pytest.mark.parametrize("container", [(RED_BIRD,), "tiles", {RED_BIRD}, None, 42])
def test_player_non_list_pool_or_rack_raises_type_error(container):
    with pytest.raises(TypeError):
        Player("Alice", pool=container)
    with pytest.raises(TypeError):
        Player("Alice", rack=container)


@pytest.mark.parametrize("element", ["not a tile", None, 42, (Color.RED, Shape.BIRD)])
def test_player_non_tile_elements_raise_type_error(element):
    with pytest.raises(TypeError):
        Player("Alice", pool=[element])
    with pytest.raises(TypeError):
        Player("Alice", rack=[element])


def test_player_six_tile_rack_raises_value_error():
    with pytest.raises(ValueError):
        Player("Alice", rack=[RED_BIRD] * 6)


@pytest.mark.parametrize("field_name", ["sunstones", "halfstones"])
@pytest.mark.parametrize("value", [True, False, 1.0, "1", None])
def test_player_non_int_or_bool_stones_raise_type_error(field_name, value):
    with pytest.raises(TypeError):
        Player("Alice", **{field_name: value})


@pytest.mark.parametrize("field_name", ["sunstones", "halfstones"])
@pytest.mark.parametrize("value", [-1, -5])
def test_player_negative_stones_raise_value_error(field_name, value):
    with pytest.raises(ValueError):
        Player("Alice", **{field_name: value})


@pytest.mark.parametrize(
    ("player_count", "pool_size", "remaining"),
    [(2, 37, 42), (3, 23, 28), (4, 16, 21)],
)
def test_standard_setup_sizes(player_count, pool_size, remaining):
    names = [f"Player {i}" for i in range(player_count)]
    players = standard_setup(names, random.Random(7))
    assert len(players) == player_count
    for player in players:
        assert len(player.pool) == pool_size
        assert len(player.rack) == 5
        assert player.remaining_tiles == remaining


def test_standard_setup_preserves_order_and_zeroes_stones():
    names = ["Alice", "Bob", "Carol"]
    players = standard_setup(names, random.Random(1))
    assert [player.name for player in players] == names
    assert all(player.sunstones == 0 and player.halfstones == 0 for player in players)


def test_standard_setup_conserves_all_tiles():
    players = standard_setup(["Alice", "Bob", "Carol", "Dave"], random.Random(3))
    dealt = Counter(tile for player in players for tile in player.pool + player.rack)
    expected = Counter(build_deck())
    assert sum(dealt.values()) == 84
    assert dealt == expected
    assert sum(1 for tile in dealt.elements() if tile.is_wind) == 12


def test_standard_setup_is_deterministic_for_same_seed():
    names = ["Alice", "Bob", "Carol"]
    first = standard_setup(names, random.Random(42))
    second = standard_setup(names, random.Random(42))
    assert first == second


def test_standard_setup_accepts_tuple_names():
    players = standard_setup(("Alice", "Bob"), random.Random(1))
    assert [player.name for player in players] == ["Alice", "Bob"]


def test_standard_setup_allows_case_and_whitespace_distinct_names():
    players = standard_setup(["Alice", " Alice "], random.Random(1))
    assert [player.name for player in players] == ["Alice", "Alice"]
    players = standard_setup(["Alice", "alice"], random.Random(1))
    assert [player.name for player in players] == ["Alice", "alice"]


def test_standard_setup_requires_rng():
    with pytest.raises(TypeError):
        standard_setup(["Alice", "Bob"])


@pytest.mark.parametrize("rng", [1, None, "seed", random])
def test_standard_setup_non_random_rng_raises_type_error(rng):
    with pytest.raises(TypeError):
        standard_setup(["Alice", "Bob"], rng)


@pytest.mark.parametrize("names", ["Alice", b"Alice", None, 42, iter(["Alice", "Bob"])])
def test_standard_setup_wrong_names_container_raises_type_error(names):
    with pytest.raises(TypeError):
        standard_setup(names, random.Random(1))


def test_standard_setup_does_not_consume_generator_names():
    names = (name for name in ["Alice", "Bob"])
    with pytest.raises(TypeError):
        standard_setup(names, random.Random(1))
    assert list(names) == ["Alice", "Bob"]


@pytest.mark.parametrize("names", [["Alice"], ["a", "b", "c", "d", "e"]])
def test_standard_setup_invalid_player_count_raises_value_error(names):
    with pytest.raises(ValueError):
        standard_setup(names, random.Random(1))


@pytest.mark.parametrize("names", [["Alice", ""], ["Alice", "   "]])
def test_standard_setup_empty_or_whitespace_name_raises_value_error(names):
    with pytest.raises(ValueError):
        standard_setup(names, random.Random(1))


def test_standard_setup_non_str_name_raises_type_error():
    with pytest.raises(TypeError):
        standard_setup(["Alice", 42], random.Random(1))


def test_standard_setup_exact_duplicate_names_raise_value_error():
    with pytest.raises(ValueError):
        standard_setup(["Alice", "Bob", "Alice"], random.Random(1))
    with pytest.raises(ValueError):
        standard_setup(["Alice", "Alice"], random.Random(1))
