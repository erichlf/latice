import random
from collections import Counter

import pytest
from support import CountingSequence

from latice.player import Player, kiddie_setup, standard_setup, tournament_setup
from latice.tiles import WIND_TILE, Color, Shape, Tile, build_deck

RED_BIRD = Tile(Color.RED, Shape.BIRD)
NAVY_TURTLE = Tile(Color.NAVY, Shape.TURTLE)


def _assignment_player():
    return Player(
        "Alice",
        pool=[RED_BIRD],
        rack=[NAVY_TURTLE],
        sunstones=2,
        halfstones=3,
    )


def test_player_defaults():
    player = Player("Alice")
    assert player.name == "Alice"
    assert player.pool == []
    assert player.rack == []
    assert player.sunstones == 0
    assert player.halfstones == 0
    assert player.resigned is False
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
    assert Player("Alice", resigned=True) != Player("Alice")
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


@pytest.mark.parametrize("value", [0, 1, "yes", None])
def test_player_non_bool_resigned_raises_type_error(value):
    with pytest.raises(TypeError):
        Player("Alice", resigned=value)


def test_player_resigned_assignment_rejects_non_bool_unchanged():
    player = _assignment_player()
    with pytest.raises(TypeError):
        player.resigned = "yes"
    assert player.resigned is False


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


def test_standard_setup_allows_case_distinct_names_and_strips_names():
    players = standard_setup(["Alice", "alice"], random.Random(1))
    assert [player.name for player in players] == ["Alice", "alice"]
    players = standard_setup([" Alice ", "Bob"], random.Random(1))
    assert [player.name for player in players] == ["Alice", "Bob"]


def test_standard_setup_whitespace_duplicate_names_raise_value_error():
    with pytest.raises(ValueError):
        standard_setup(["Alice", " Alice "], random.Random(1))


def test_standard_setup_non_string_duplicates_raise_type_error():
    with pytest.raises(TypeError):
        standard_setup([42, 42], random.Random(1))


@pytest.mark.parametrize(
    ("names", "error"),
    [
        (["Alice", ""], ValueError),
        (["Alice", " Alice "], ValueError),
        (["Alice", "Alice"], ValueError),
        (["Alice", 42], TypeError),
        ([42, 42], TypeError),
    ],
)
def test_standard_setup_failed_validation_does_not_advance_rng(names, error):
    rng = random.Random(9)
    before = rng.getstate()
    with pytest.raises(error):
        standard_setup(names, rng)
    assert rng.getstate() == before


def test_standard_setup_snapshots_names_once_before_building_players():
    names = CountingSequence([" Alice ", "Bob"])
    players = standard_setup(names, random.Random(1))
    assert names.iterations == 1
    assert names.reads == 2
    assert [player.name for player in players] == ["Alice", "Bob"]


@pytest.mark.parametrize("value", [None, 42, b"Bob", ["Bob"]])
def test_player_name_assignment_rejects_non_str_unchanged(value):
    player = _assignment_player()
    with pytest.raises(TypeError):
        player.name = value
    assert player.name == "Alice"


@pytest.mark.parametrize("value", ["", "   ", "\t\n"])
def test_player_name_assignment_rejects_empty_unchanged(value):
    player = _assignment_player()
    with pytest.raises(ValueError):
        player.name = value
    assert player.name == "Alice"


@pytest.mark.parametrize("field_name", ["pool", "rack"])
@pytest.mark.parametrize("container", [(RED_BIRD,), "tiles", {RED_BIRD}, None, 42])
def test_player_list_assignment_rejects_non_list_unchanged(field_name, container):
    player = _assignment_player()
    old_value = getattr(player, field_name)
    with pytest.raises(TypeError):
        setattr(player, field_name, container)
    assert getattr(player, field_name) is old_value


@pytest.mark.parametrize("field_name", ["pool", "rack"])
@pytest.mark.parametrize("element", ["not a tile", None, 42, (Color.RED, Shape.BIRD)])
def test_player_list_assignment_rejects_non_tile_entries_unchanged(field_name, element):
    player = _assignment_player()
    old_value = getattr(player, field_name)
    with pytest.raises(TypeError):
        setattr(player, field_name, [element])
    assert getattr(player, field_name) is old_value


def test_player_rack_assignment_rejects_more_than_five_tiles_unchanged():
    player = _assignment_player()
    old_rack = player.rack
    with pytest.raises(ValueError):
        player.rack = [RED_BIRD] * 6
    assert player.rack is old_rack


@pytest.mark.parametrize("field_name", ["sunstones", "halfstones"])
@pytest.mark.parametrize("value", [True, False, 1.0, "1", None])
def test_player_stone_assignment_rejects_non_int_or_bool_unchanged(field_name, value):
    player = _assignment_player()
    old_value = getattr(player, field_name)
    with pytest.raises(TypeError):
        setattr(player, field_name, value)
    assert getattr(player, field_name) == old_value


@pytest.mark.parametrize("field_name", ["sunstones", "halfstones"])
@pytest.mark.parametrize("value", [-1, -5])
def test_player_stone_assignment_rejects_negative_unchanged(field_name, value):
    player = _assignment_player()
    old_value = getattr(player, field_name)
    with pytest.raises(ValueError):
        setattr(player, field_name, value)
    assert getattr(player, field_name) == old_value


def test_player_valid_assignment_strips_and_copies_lists():
    player = Player("Alice")
    pool = [RED_BIRD]
    rack = [NAVY_TURTLE]
    player.name = "  Bob  "
    player.pool = pool
    player.rack = rack
    player.sunstones = 4
    player.halfstones = 5
    assert player.name == "Bob"
    assert player.pool == pool
    assert player.pool is not pool
    assert player.rack == rack
    assert player.rack is not rack
    assert player.sunstones == 4
    assert player.halfstones == 5
    pool.append(NAVY_TURTLE)
    rack.append(RED_BIRD)
    assert player.pool == [RED_BIRD]
    assert player.rack == [NAVY_TURTLE]


def test_player_in_place_list_mutation_remains_allowed():
    player = Player("Alice")
    player.pool.append(RED_BIRD)
    player.rack.extend([NAVY_TURTLE, WIND_TILE])
    assert player.pool == [RED_BIRD]
    assert player.rack == [NAVY_TURTLE, WIND_TILE]
    player.pool.clear()
    player.rack.pop()
    assert player.pool == []
    assert player.rack == [NAVY_TURTLE]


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


@pytest.mark.parametrize(
    ("player_count", "color_count", "wind_count", "remaining", "pool_size"),
    [
        (2, 36, 6, 42, 37),
        (3, 24, 4, 28, 23),
        (4, 18, 3, 21, 16),
    ],
)
def test_tournament_setup_distributes_evenly(
    player_count, color_count, wind_count, remaining, pool_size
):
    names = [f"Player {i}" for i in range(player_count)]
    players = tournament_setup(names, random.Random(7))
    assert [player.name for player in players] == names
    for player in players:
        tiles = player.pool + player.rack
        assert sum(1 for tile in tiles if tile.is_wind) == wind_count
        assert sum(1 for tile in tiles if not tile.is_wind) == color_count
        assert len(player.rack) == 5
        assert len(player.pool) == pool_size
        assert player.remaining_tiles == remaining
        assert player.sunstones == 0
        assert player.halfstones == 0


def test_tournament_setup_conserves_all_tiles():
    players = tournament_setup(["Alice", "Bob", "Carol", "Dave"], random.Random(3))
    dealt = Counter(tile for player in players for tile in player.pool + player.rack)
    expected = Counter(build_deck())
    assert sum(dealt.values()) == 84
    assert dealt == expected
    assert sum(1 for tile in dealt.elements() if tile.is_wind) == 12


def test_tournament_setup_is_deterministic_for_same_seed():
    names = ["Alice", "Bob", "Carol"]
    first = tournament_setup(names, random.Random(42))
    second = tournament_setup(names, random.Random(42))
    assert first == second


@pytest.mark.parametrize(
    ("names", "error"),
    [
        (["Alice", ""], ValueError),
        (["Alice", " Alice "], ValueError),
        (["Alice", "Alice"], ValueError),
        (["Alice", 42], TypeError),
        ([42, 42], TypeError),
    ],
)
def test_tournament_setup_failed_validation_does_not_advance_rng(names, error):
    rng = random.Random(9)
    before = rng.getstate()
    with pytest.raises(error):
        tournament_setup(names, rng)
    assert rng.getstate() == before


def test_tournament_setup_snapshots_names_once():
    names = CountingSequence([" Alice ", "Bob"])
    players = tournament_setup(names, random.Random(1))
    assert names.iterations == 1
    assert names.reads == 2
    assert [player.name for player in players] == ["Alice", "Bob"]


def test_tournament_setup_requires_rng():
    with pytest.raises(TypeError):
        tournament_setup(["Alice", "Bob"])


@pytest.mark.parametrize("rng", [1, None, "seed", random])
def test_tournament_setup_non_random_rng_raises_type_error(rng):
    with pytest.raises(TypeError):
        tournament_setup(["Alice", "Bob"], rng)


@pytest.mark.parametrize("names", ["Alice", b"Alice", None, 42, iter(["Alice", "Bob"])])
def test_tournament_setup_wrong_names_container_raises_type_error(names):
    with pytest.raises(TypeError):
        tournament_setup(names, random.Random(1))


@pytest.mark.parametrize("names", [["Alice"], ["a", "b", "c", "d", "e"]])
def test_tournament_setup_invalid_player_count_raises_value_error(names):
    with pytest.raises(ValueError):
        tournament_setup(names, random.Random(1))


@pytest.mark.parametrize(
    ("player_count", "remaining", "pool_size"),
    [(2, 36, 31), (3, 24, 19), (4, 18, 13)],
)
def test_kiddie_setup_distributes_color_tiles_evenly(
    player_count, remaining, pool_size
):
    names = [f"Player {i}" for i in range(player_count)]
    players = kiddie_setup(names, random.Random(7))
    assert [player.name for player in players] == names
    for player in players:
        tiles = player.pool + player.rack
        assert len(tiles) == remaining
        assert all(not tile.is_wind for tile in tiles)
        assert len(player.rack) == 5
        assert len(player.pool) == pool_size
        assert player.remaining_tiles == remaining
        assert player.sunstones == 0
        assert player.halfstones == 0


def test_kiddie_setup_conserves_all_color_tiles():
    players = kiddie_setup(["Alice", "Bob", "Carol", "Dave"], random.Random(3))
    dealt = Counter(tile for player in players for tile in player.pool + player.rack)
    expected = Counter(tile for tile in build_deck() if not tile.is_wind)
    assert sum(dealt.values()) == 72
    assert dealt == expected


def test_kiddie_setup_is_deterministic_for_same_seed():
    names = ["Alice", "Bob", "Carol"]
    first = kiddie_setup(names, random.Random(42))
    second = kiddie_setup(names, random.Random(42))
    assert first == second


def test_kiddie_setup_requires_rng():
    with pytest.raises(TypeError):
        kiddie_setup(["Alice", "Bob"])


@pytest.mark.parametrize("rng", [1, None, "seed", random])
def test_kiddie_setup_non_random_rng_raises_type_error(rng):
    with pytest.raises(TypeError):
        kiddie_setup(["Alice", "Bob"], rng)


@pytest.mark.parametrize(
    ("names", "error"),
    [
        (["Alice", ""], ValueError),
        (["Alice", " Alice "], ValueError),
        (["Alice", "Alice"], ValueError),
        (["Alice", 42], TypeError),
        ([42, 42], TypeError),
        (["Alice"], ValueError),
    ],
)
def test_kiddie_setup_failed_validation_does_not_advance_rng(names, error):
    rng = random.Random(9)
    before = rng.getstate()
    with pytest.raises(error):
        kiddie_setup(names, rng)
    assert rng.getstate() == before


def test_kiddie_setup_snapshots_names_once():
    names = CountingSequence([" Alice ", "Bob"])
    players = kiddie_setup(names, random.Random(1))
    assert names.iterations == 1
    assert names.reads == 2
    assert [player.name for player in players] == ["Alice", "Bob"]
