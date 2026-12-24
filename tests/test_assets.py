import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pygame
import pytest

from latice.assets import AssetLoader
from latice.tiles import WIND_TILE, Color, Shape, Tile

REPO_ROOT = Path(__file__).resolve().parent.parent
IMAGES_DIR = REPO_ROOT / "src" / "latice" / "assets" / "images"

TILE_BACKGROUNDS = {
    Color.YELLOW: (0xF2, 0xC2, 0x30),
    Color.NAVY: (0x1D, 0x35, 0x57),
    Color.PURPLE: (0x6C, 0x34, 0x83),
    Color.RED: (0xC1, 0x27, 0x2D),
    Color.GREEN: (0x2E, 0x7D, 0x32),
    Color.TEAL: (0x00, 0x80, 0x80),
}

TILE_ICONS = {
    Color.YELLOW: (0x26, 0x32, 0x38),
    Color.NAVY: (0xFF, 0xFF, 0xFF),
    Color.PURPLE: (0xFF, 0xFF, 0xFF),
    Color.RED: (0xFF, 0xFF, 0xFF),
    Color.GREEN: (0xFF, 0xFF, 0xFF),
    Color.TEAL: (0xFF, 0xFF, 0xFF),
}

SAND = (0xF1, 0xE3, 0xC3)
SLATE = (0x3F, 0x5B, 0x8A)
NAVY = (0x1D, 0x35, 0x57)
WIND_BACKGROUND = (0xED, 0xED, 0xED)
WIND_ICON = (0x37, 0x47, 0x4F)

TILE_FILES = [
    f"tile_{color.name.lower()}_{shape.name.lower()}.png"
    for color in Color
    for shape in Shape
]
ALL_FILES = [
    *TILE_FILES,
    "wind.png",
    "sun_square.png",
    "moon_square.png",
    "sunstone.png",
    "halfstone.png",
    "icon.png",
]


@pytest.fixture(scope="module", autouse=True)
def display():
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield
    pygame.quit()


def _rgb(surface: pygame.Surface, x: int, y: int) -> tuple[int, int, int]:
    color = surface.get_at((x, y))
    return (color.r, color.g, color.b)


def _rgba(surface: pygame.Surface, x: int, y: int) -> tuple[int, int, int, int]:
    color = surface.get_at((x, y))
    return (color.r, color.g, color.b, color.a)


def _pixels(surface: pygame.Surface) -> bytes:
    return pygame.image.tobytes(surface, "RGBA")


def _colors(surface: pygame.Surface) -> set[tuple[int, int, int]]:
    return {
        (pixel.r, pixel.g, pixel.b)
        for pixel in (
            surface.get_at((x, y))
            for x in range(surface.get_width())
            for y in range(surface.get_height())
        )
        if pixel.a > 0
    }


def test_all_images_exist_and_load_at_native_size(display):
    assert sorted(p.name for p in IMAGES_DIR.glob("*.png")) == sorted(ALL_FILES)
    for name in ALL_FILES:
        surface = pygame.image.load(str(IMAGES_DIR / name))
        expected = (512, 512) if name == "icon.png" else (128, 128)
        assert surface.get_size() == expected, name


def test_every_tile_pair_loads_as_distinct_surface(display):
    loader = AssetLoader()
    surfaces = {}
    for color in Color:
        for shape in Shape:
            surface = loader.tile(Tile(color, shape))
            assert surface.get_size() == (128, 128)
            surfaces[(color, shape)] = surface

    distinct_pixels = {_pixels(surface) for surface in surfaces.values()}
    assert len(distinct_pixels) == len(surfaces) == 36
    assert len({id(surface) for surface in surfaces.values()}) == 36


def test_wind_tile_loads_and_differs_from_every_color_tile(display):
    loader = AssetLoader()
    wind = loader.tile(WIND_TILE)
    assert wind.get_size() == (128, 128)
    wind_pixels = _pixels(wind)
    for color in Color:
        for shape in Shape:
            assert wind_pixels != _pixels(loader.tile(Tile(color, shape)))


def test_tile_and_wind_corners_are_transparent(display):
    loader = AssetLoader()
    surfaces = [
        loader.tile(Tile(color, shape)) for color in Color for shape in Shape
    ] + [loader.tile(WIND_TILE)]
    for surface in surfaces:
        for point in ((0, 0), (127, 0), (0, 127), (127, 127)):
            assert surface.get_at(point).a == 0


def test_marker_corners_are_opaque_sand(display):
    loader = AssetLoader()
    for surface in (loader.sun_square(), loader.moon_square()):
        assert surface.get_size() == (128, 128)
        for point in ((0, 0), (127, 0), (0, 127), (127, 127)):
            assert _rgba(surface, *point) == (*SAND, 255)


def test_moon_marker_has_crescent_silhouette(display):
    surface = AssetLoader().moon_square()
    assert _rgba(surface, 64, 64) == (*SAND, 255)
    assert _rgba(surface, 40, 64) == (*SLATE, 255)
    # Sampled 16x16 slate mask of the committed crescent (plus its star):
    # a disc/square with the same SAND/SLATE colours would fail this, as
    # would a crescent facing the other way.
    expected_slate = {
        (4, 6),
        (4, 7),
        (4, 8),
        (4, 9),
        (5, 5),
        (5, 6),
        (5, 7),
        (5, 8),
        (5, 9),
        (5, 10),
        (6, 9),
        (6, 10),
        (7, 10),
        (8, 10),
        (11, 8),
        (11, 9),
    }
    actual_slate = {
        (gx, gy)
        for gy in range(16)
        for gx in range(16)
        if _rgb(surface, gx * 8 + 4, gy * 8 + 4) == SLATE
    }
    assert actual_slate == expected_slate
    # Centre/right of the outer disc is inside the crescent notch: SAND.
    assert _rgba(surface, 80, 64) == (*SAND, 255)
    assert _rgba(surface, 64, 44) == (*SAND, 255)


def test_stone_corners_are_transparent(display):
    loader = AssetLoader()
    for surface in (loader.sunstone(), loader.halfstone()):
        assert surface.get_size() == (128, 128)
        for point in ((0, 0), (127, 0), (0, 127), (127, 127)):
            assert surface.get_at(point).a == 0


def test_icon_corners_are_opaque_navy(display):
    surface = AssetLoader().app_icon()
    assert surface.get_size() == (512, 512)
    for point in ((0, 0), (511, 0), (0, 511), (511, 511)):
        assert _rgba(surface, *point) == (*NAVY, 255)


def test_tile_palette_spot_checks(display):
    loader = AssetLoader()
    for color in Color:
        for shape in Shape:
            surface = loader.tile(Tile(color, shape))
            assert _rgb(surface, 64, 12) == TILE_BACKGROUNDS[color]
            assert TILE_ICONS[color] in _colors(surface)
    yellow = loader.tile(Tile(Color.YELLOW, Shape.FEATHER))
    assert _rgb(yellow, 64, 12) == TILE_BACKGROUNDS[Color.YELLOW]
    assert (255, 255, 255) not in _colors(yellow)
    non_yellow = loader.tile(Tile(Color.NAVY, Shape.FEATHER))
    assert (255, 255, 255) in _colors(non_yellow)


def test_wind_palette_spot_checks(display):
    surface = AssetLoader().tile(WIND_TILE)
    assert _rgb(surface, 64, 12) == WIND_BACKGROUND
    assert WIND_ICON in _colors(surface)


def test_missing_asset_raises_file_not_found_naming_path(display, tmp_path):
    loader = AssetLoader(tmp_path)
    with pytest.raises(FileNotFoundError) as excinfo:
        loader.tile(WIND_TILE)
    assert str(tmp_path / "wind.png") in str(excinfo.value)


def test_loader_caches_per_instance(display):
    loader = AssetLoader()
    first = loader.sunstone()
    assert loader.sunstone() is first
    assert loader.tile(WIND_TILE) is loader.tile(WIND_TILE)
    assert AssetLoader().sunstone() is not first


def test_tile_rejects_non_tile(display):
    loader = AssetLoader()
    for bad in ("yellow_feather", None, Color.YELLOW):
        with pytest.raises((TypeError, ValueError)):
            loader.tile(bad)


def test_loader_loads_before_any_display_mode_exists():
    code = (
        "from latice.assets import AssetLoader\n"
        "surface = AssetLoader().sunstone()\n"
        "assert surface.get_size() == (128, 128)\n"
        "print('NO_DISPLAY_OK')\n"
    )
    env = {**os.environ, "SDL_VIDEODRIVER": "dummy"}
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "NO_DISPLAY_OK" in result.stdout


def test_loader_loads_with_display_mode_and_caches(display):
    loader = AssetLoader()
    surface = loader.sunstone()
    assert surface.get_size() == (128, 128)
    assert surface.get_at((0, 0)).a == 0
    assert loader.sunstone() is surface


def test_tile_accepts_duck_typed_tile(display):
    loader = AssetLoader()
    duck = SimpleNamespace(
        is_wind=False, color=Color.YELLOW, shape=Shape.FEATHER
    )
    assert loader.tile(duck) is loader.tile(
        Tile(Color.YELLOW, Shape.FEATHER)
    )
    wind_duck = SimpleNamespace(is_wind=True, color=None, shape=None)
    assert loader.tile(wind_duck) is loader.tile(WIND_TILE)
    named = SimpleNamespace(
        is_wind=False,
        color=SimpleNamespace(name="NAVY"),
        shape=SimpleNamespace(name="TURTLE"),
    )
    assert loader.tile(named) is loader.tile(Tile(Color.NAVY, Shape.TURTLE))


@pytest.mark.parametrize(
    "bad",
    [
        SimpleNamespace(is_wind=False, color=Color.YELLOW),
        SimpleNamespace(color=Color.YELLOW, shape=Shape.FEATHER),
        SimpleNamespace(
            is_wind="yes", color=Color.YELLOW, shape=Shape.FEATHER
        ),
        SimpleNamespace(
            is_wind=False, color="yellow", shape=Shape.FEATHER
        ),
        SimpleNamespace(
            is_wind=False, color=Color.YELLOW, shape=None
        ),
        SimpleNamespace(
            is_wind=False,
            color=SimpleNamespace(name=123),
            shape=Shape.FEATHER,
        ),
        SimpleNamespace(
            is_wind=False,
            color=Color.YELLOW,
            shape=SimpleNamespace(name=""),
        ),
        SimpleNamespace(
            is_wind=True, color=Color.YELLOW, shape=Shape.FEATHER
        ),
        SimpleNamespace(is_wind=False, color=None, shape=None),
        SimpleNamespace(is_wind=True, color=None, shape=Shape.FEATHER),
        SimpleNamespace(
            is_wind=False,
            color=SimpleNamespace(name="BOGUS"),
            shape=Shape.FEATHER,
        ),
        SimpleNamespace(
            is_wind=False,
            color=Color.YELLOW,
            shape=SimpleNamespace(name="BOGUS"),
        ),
    ],
)
def test_tile_rejects_invalid_duck_typed_objects(display, bad):
    with pytest.raises((TypeError, ValueError)):
        AssetLoader().tile(bad)


@pytest.mark.parametrize(
    "bad_name",
    [
        "x/../../outside",
        "x\\..\\outside",
        "..",
        "yellow\x00feather",
        "A" * 5000,
        "YELLOW\n",
    ],
)
def test_tile_rejects_unsafe_names_before_filesystem_access(
    display, tmp_path, monkeypatch, bad_name
):
    def fail_load(*_args, **_kwargs):
        raise AssertionError("pygame.image.load must not be called")

    monkeypatch.setattr(pygame.image, "load", fail_load)
    loader = AssetLoader(tmp_path)
    for attr in ("color", "shape"):
        names = {"color": "YELLOW", "shape": "FEATHER"}
        names[attr] = bad_name
        bad = SimpleNamespace(
            is_wind=False,
            color=SimpleNamespace(name=names["color"]),
            shape=SimpleNamespace(name=names["shape"]),
        )
        with pytest.raises((TypeError, ValueError)) as excinfo:
            loader.tile(bad)
        message = str(excinfo.value)
        assert len(message) < 100
        assert "\x00" not in message
        assert "\n" not in message
        assert bad_name not in message


def test_tile_unknown_color_or_shape_error_is_generic(display):
    bogus = SimpleNamespace(
        is_wind=False,
        color=SimpleNamespace(name="BOGUS"),
        shape=SimpleNamespace(name="FEATHER"),
    )
    with pytest.raises(ValueError, match="unknown tile color/shape") as excinfo:
        AssetLoader().tile(bogus)
    assert "BOGUS" not in str(excinfo.value)


def test_tile_cache_hit_does_not_stat_png(display, monkeypatch):
    loader = AssetLoader()
    tile = Tile(Color.YELLOW, Shape.FEATHER)
    first = loader.tile(tile)
    stats = []
    original_is_file = Path.is_file

    def record_is_file(path):
        stats.append(path)
        return original_is_file(path)

    monkeypatch.setattr(Path, "is_file", record_is_file)

    assert loader.tile(tile) is first
    assert stats == []


def test_asset_generation_failure_leaves_existing_artwork_unchanged(
    display, tmp_path, monkeypatch
):
    spec = importlib.util.spec_from_file_location(
        "generate_assets_under_test",
        REPO_ROOT / "tools" / "generate_assets.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    output_dir = tmp_path / "out"
    output_dir.mkdir()
    sentinel = output_dir / "wind.png"
    sentinel.write_bytes(b"sentinel-artwork")
    other = output_dir / "tile_yellow_feather.png"
    other.write_bytes(b"other-artwork")

    calls = []

    def failing_svg2png(url=None, bytestring=None, write_to=None):
        calls.append(write_to)
        Path(write_to).write_bytes(b"partial-png")
        if len(calls) == 2:
            raise RuntimeError("conversion boom")

    monkeypatch.setattr(module.cairosvg, "svg2png", failing_svg2png)

    with pytest.raises(RuntimeError, match="conversion boom"):
        module.generate(output_dir)

    assert sentinel.read_bytes() == b"sentinel-artwork"
    assert other.read_bytes() == b"other-artwork"
    assert sorted(p.name for p in output_dir.iterdir()) == [
        "tile_yellow_feather.png",
        "wind.png",
    ]
    # Staging directory was cleaned up, never published.
    assert [p.name for p in tmp_path.iterdir()] == ["out"]


def test_regeneration_matches_committed_pixels(display, tmp_path):
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "tools" / "generate_assets.py"), str(tmp_path)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert sorted(p.name for p in tmp_path.glob("*.png")) == sorted(ALL_FILES)
    for name in ALL_FILES:
        regenerated = pygame.image.load(str(tmp_path / name))
        committed = pygame.image.load(str(IMAGES_DIR / name))
        assert regenerated.get_size() == committed.get_size(), name
        assert _pixels(regenerated) == _pixels(committed), name
