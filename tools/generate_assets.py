import os
import shutil
import sys
import tempfile
from pathlib import Path

import cairosvg

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = REPO_ROOT / "src" / "latice" / "assets" / "images"

TILE_BODY_TOKEN = "__TILE_COLOR__"
TILE_ICON_TOKEN = "__ICON_COLOR__"

SHAPES = ["feather", "bird", "turtle", "flower", "gecko", "dolphin"]

PALETTE = {
    "yellow": ("#F2C230", "#263238"),
    "navy": ("#1D3557", "#FFFFFF"),
    "purple": ("#6C3483", "#FFFFFF"),
    "red": ("#C1272D", "#FFFFFF"),
    "green": ("#2E7D32", "#FFFFFF"),
    "teal": ("#008080", "#FFFFFF"),
}

STANDALONE = {
    "wind.svg": "wind.png",
    "sun_square.svg": "sun_square.png",
    "moon_square.svg": "moon_square.png",
    "sunstone.svg": "sunstone.png",
    "halfstone.svg": "halfstone.png",
    "icon.svg": "icon.png",
}


def generate(output_dir: Path) -> None:
    sources = [f"{shape}.svg" for shape in SHAPES] + list(STANDALONE)
    for name in sources:
        if not (SOURCE_DIR / name).is_file():
            print(f"missing source SVG: {SOURCE_DIR / name}", file=sys.stderr)
            raise SystemExit(1)

    # Convert into a staging dir on the same filesystem first; publish
    # with os.replace only after every conversion succeeds, so a failed
    # run leaves any existing artwork in output_dir untouched.
    parent = output_dir.parent
    parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".asset-staging-", dir=parent))
    try:
        for shape in SHAPES:
            template = (SOURCE_DIR / f"{shape}.svg").read_text()
            for color, (body, icon) in PALETTE.items():
                svg = template.replace(TILE_BODY_TOKEN, body).replace(
                    TILE_ICON_TOKEN, icon
                )
                cairosvg.svg2png(
                    bytestring=svg.encode(),
                    write_to=str(staging / f"tile_{color}_{shape}.png"),
                )

        for source, target in STANDALONE.items():
            cairosvg.svg2png(
                url=str(SOURCE_DIR / source),
                write_to=str(staging / target),
            )

        output_dir.mkdir(parents=True, exist_ok=True)
        for generated in sorted(staging.iterdir()):
            os.replace(generated, output_dir / generated.name)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def main() -> None:
    args = sys.argv[1:]
    if len(args) > 1:
        raise SystemExit("usage: generate_assets.py [output_dir]")
    output_dir = Path(args[0]) if args else SOURCE_DIR
    generate(output_dir)


if __name__ == "__main__":
    main()
