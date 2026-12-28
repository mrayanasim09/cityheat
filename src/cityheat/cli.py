"""Command line: cityheat run [city ...]"""

import argparse
import json
import platform
import subprocess
import sys
from datetime import date
from importlib.metadata import version
from pathlib import Path

import rasterio

from . import CityHeatError, __version__, data
from .analysis import Site, analyse, describe_masks
from .grid import Grid
from .report import format_masks, format_study
from .settings import YEARS, pick_cities, season_days
from .verdict import SATELLITES, judge_claims


def code_commit(file: Path = Path(__file__)) -> str | None:
    """The git commit of this code, with -dirty if it was changed since. None if the code is not in git."""
    def git(*command: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", file.parent, *command], capture_output=True, text=True)
    try:
        if git("ls-files", "--error-unmatch", file.name).returncode:
            return None
        return git("describe", "--always", "--exclude=*", "--abbrev=40", "--dirty").stdout.strip() or None
    except FileNotFoundError:  # git is not installed
        return None


def _made_from(images: list) -> dict:
    """What someone else needs to repeat the run."""
    versions = {name: version(name) for name in ("numpy", "scipy", "rasterio")}
    return {"date": date.today().isoformat(), "code_commit": code_commit(),
            "versions": {"python": platform.python_version(), "gdal": rasterio.__gdal_version__, **versions},
            "images": [item.id for item in images]}


def run(args: argparse.Namespace) -> None:
    cities = pick_cities(args.city)
    path = args.out / ("study.json" if not args.city else f"{'-'.join(c.name.lower().replace(' ', '-') for c in cities)}.json")
    if path.exists() and not args.masks_only:
        raise CityHeatError(f"{path} already exists. Move it, or choose another folder with --out.")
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
    results, used = [], []
    expected = len(SATELLITES) * sum(len(season_days(year)) for year in YEARS)
    for tile in sorted({site.masks.tile for site in sites}):
        items = data.find_images(catalog, tile)
        print(f"Tile {tile}: found {len(items)} of {expected} satellite images", flush=True)
        used += items
        results += analyse([site for site in sites if site.masks.tile == tile], data.load_images(items, args.cache, budget))
    claims = None if args.city else judge_claims(results)
    args.out.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"made_from": _made_from(used), "cities": results, "claims": claims}, indent=1, allow_nan=False) + "\n", encoding="utf-8")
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
