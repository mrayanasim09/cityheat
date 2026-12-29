"""Command line: cityheat run [city ...]"""

import argparse
import json
import platform
import subprocess
import sys
from datetime import date
from importlib.metadata import version
from pathlib import Path
from typing import TextIO

import rasterio

from . import CityHeatError, __version__, data
from .analysis import Site, analyse, describe_masks
from .grid import Grid
from .report import format_masks, format_study
from .settings import YEARS, City, load_cities, pick_cities, season_days
from .verdict import SATELLITES, count_by_land, judge_claims

RESULTS = Path("results")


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


def _made_from() -> dict:
    """What someone else needs to repeat the run, besides the images."""
    versions = {name: version(name) for name in ("numpy", "scipy", "rasterio")}
    return {"date": date.today().isoformat(), "code_commit": code_commit(),
            "versions": {"python": platform.python_version(), "gdal": rasterio.__gdal_version__, **versions}}


def _new_file(path: Path) -> TextIO:
    """Create the result file before the work, so a second run or a bad folder stops at once."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        return path.open("x", encoding="utf-8")
    except OSError as e:
        if isinstance(e, FileExistsError) and path.parent.is_dir():
            raise CityHeatError(f"{path} already exists. Move it, or choose another folder with --out.") from e
        raise CityHeatError(f"Cannot write to {path}: {e}") from e


def _protect_study(args: argparse.Namespace, cities: list[City], commit: str | None) -> None:
    """The study runs once, on code that can be named, and nobody sees one of its cities before that."""
    if not args.city:
        if commit is None or commit.endswith("-dirty"):
            raise CityHeatError("The study needs a git clone without changed files, so that everyone can see which commit ran. Commit or undo your changes first.")
        return
    study = {c.name.lower() for c in load_cities()}
    # A run that was killed leaves an empty file, which is not a result
    if any(path.is_file() and path.stat().st_size for path in (args.out / "study.json", RESULTS / "study.json")):
        return
    if early := [c.name for c in cities if c.name.lower() in study]:
        raise CityHeatError(f"{', '.join(early)}: part of the study, which has not run yet. Nobody should see its temperatures before that. "
                            "Use --masks-only to see the areas.")


def run(args: argparse.Namespace) -> None:
    cities = pick_cities(args.city)
    if args.masks_only:
        _measure(args, cities)
        return
    made_from = _made_from()  # now, because the code can change during a long run
    _protect_study(args, cities, made_from["code_commit"])
    path = args.out / ("study.json" if not args.city else f"{'-'.join(c.name.lower().replace(' ', '-') for c in cities)}.json")
    file = _new_file(path)
    try:
        with file:
            images, results, claims = _measure(args, cities)
            by_land = count_by_land(results) if claims else None
            file.write(json.dumps({"made_from": made_from | {"images": images}, "cities": results, "claims": claims, "claims_by_land": by_land},
                                  indent=1, allow_nan=False) + "\n")
    except BaseException:  # also Ctrl-C: an empty file would block the next run
        path.unlink()
        raise
    print(format_study(results, claims, by_land))
    print(f"\nSaved {path}")


def _measure(args: argparse.Namespace, cities: list[City]) -> tuple[list[str], list[dict], dict | None]:
    """Image names, results and claims. With --masks-only it stops after the maps."""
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
        return [], [], None
    results, used = [], []
    expected = len(SATELLITES) * sum(len(season_days(year)) for year in YEARS)
    for tile in sorted({site.masks.tile for site in sites}):
        items = data.find_images(catalog, tile)
        print(f"Tile {tile}: found {len(items)} of {expected} satellite images", flush=True)
        if not args.city and len(items) < expected:
            raise CityHeatError(f"The study runs once, but only {len(items)} of {expected} images were found. No temperature was opened. Try again later.")
        used += [item.id for item in items]
        results += analyse([site for site in sites if site.masks.tile == tile], data.load_images(items, args.cache, budget))
    return used, results, None if args.city else judge_claims(results)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cityheat", description="Is a city's heat island bigger than what ordinary countryside shows?")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(required=True)
    cmd = commands.add_parser("run", help="measure one city, or the whole study")
    cmd.add_argument("city", nargs="*", help="a city of the study, or a .toml file. Leave out for the whole study")
    cmd.add_argument("--masks-only", action="store_true", help="show the areas only; no temperatures are opened")
    cmd.add_argument("--out", type=Path, default=RESULTS)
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
