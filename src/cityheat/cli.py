"""Command line: cityheat run [city ...]"""

import argparse
import json
import sys
from pathlib import Path

from . import CityHeatError, __version__, data
from .analysis import Site, analyse, describe_masks
from .grid import Grid
from .report import format_masks, format_study
from .settings import pick_cities
from .verdict import judge_claims


def run(args: argparse.Namespace) -> None:
    cities = pick_cities(args.city)
    budget = data.Budget(args.max_gb)
    catalog = data.open_catalog()
    sites = []
    for city in cities:
        grid = Grid(city.lon, city.lat)
        site = Site(city, data.load_maps(catalog, grid, args.cache, budget), grid)
        sites.append(site)
        if args.masks_only:
            print(format_masks({"name": city.name}, describe_masks(site.masks)) + "\n")
    if args.masks_only:
        return
    results = []
    for tile in sorted({site.masks.tile for site in sites}):
        images = data.load_images(data.find_images(catalog, tile), args.cache, budget)
        results += analyse([site for site in sites if site.masks.tile == tile], images)
    claims = None if args.city else judge_claims(results)
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / ("study.json" if not args.city else f"{'-'.join(c.name.lower().replace(' ', '-') for c in cities)}.json")
    path.write_text(json.dumps({"cities": results, "claims": claims}, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    print(format_study(results, claims))
    print(f"\nSaved {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cityheat", description="Is a city's heat island bigger than what ordinary countryside shows?")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(required=True)
    cmd = commands.add_parser("run", help="measure one city, or the whole study")
    cmd.add_argument("city", nargs="*", help="a city of the study, or a .toml file. Leave out for the whole study")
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
