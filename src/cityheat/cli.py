"""Command line: cityheat run <city>"""

import argparse
import json
import sys
from pathlib import Path

from . import CityHeatError, __version__, data
from .analysis import analyse, describe_masks
from .grid import Grid
from .masks import build_masks
from .report import format_masks, format_report
from .settings import load_city


def run(args: argparse.Namespace) -> None:
    city = load_city(args.city)
    grid = Grid(city.lon, city.lat)
    folder = data.cache_folder(args.cache, city)
    budget = data.Budget(args.max_gb)
    catalog = data.open_catalog()
    maps = data.load_maps(catalog, city, grid, folder, budget)
    masks = build_masks(maps, grid)
    if args.masks_only:
        print(format_masks(describe_masks(masks)))
        return
    (tile,) = grid.modis_tiles(masks.definitions[0].city)
    images = data.load_images(data.find_images(catalog, city, tile), folder, grid, budget)
    results = analyse(city, maps, grid, images)
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"{folder.name.rsplit('-', 1)[0]}.json"
    path.write_text(json.dumps(results, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    print(format_report(results))
    print(f"\nSaved {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cityheat", description="Does a city's heat-island number survive when you change the method?")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(required=True)
    cmd = commands.add_parser("run", help="measure one city")
    cmd.add_argument("city", help="a built-in city (lahore) or a .toml settings file")
    cmd.add_argument("--masks-only", action="store_true", help="show the areas only; no temperatures are opened")
    cmd.add_argument("--out", type=Path, default=Path("results"))
    cmd.add_argument("--cache", type=Path, default=Path("cityheat-cache"))
    cmd.add_argument("--max-gb", type=float, default=2.0, help="stop before downloading more than this (default 2)")
    cmd.set_defaults(func=run)
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except CityHeatError as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        return 1
    return 0
