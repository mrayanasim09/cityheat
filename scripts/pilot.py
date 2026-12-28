"""The pilot: Lahore on the 11 days that were seen before the rules were written (DECISIONS.md, first page).

Usage: python scripts/pilot.py > docs/pilot.txt

It is not part of the study. It uses the study's own masks, filters and background range, with these differences:
- only 15 to 25 May 2020, the days that the study leaves out;
- only a square of 220 km around Lahore, the land that was seen. Every pixel outside it is dropped before anything is
  saved or calculated;
- one value from 11 days: the median of the day values. The limits of 10 days and 6 years cannot apply.

False alarms: the shape of each study city is put at rural places in the same square. Each place in turn plays a city
without any effect and is judged against the places within 100 km that do not overlap it and have similar land. No city but Lahore is measured.
"""

import sys
from datetime import timedelta
from functools import partial
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import rasterio

from cityheat import CityHeatError, data
from cityheat import settings as s
from cityheat.analysis import QC_MISSING, TIMES, Image, Site
from cityheat.grid import Grid
from cityheat.masks import Area, Maps, count_separate, find_city, find_places, land_of, similar_land
from cityheat.settings import City
from cityheat.stats import background_range, cell_table, mean_if_covered, to_kelvin
from cityheat.verdict import SATELLITES

LAHORE = City("Lahore", 74.34, 31.55, seen=True)
SQUARE = Grid(LAHORE.lon, LAHORE.lat, 220)
TILE = "h24v05"
DAYS = [s.SEEN_DAYS[0] + timedelta(n) for n in range((s.SEEN_DAYS[1] - s.SEEN_DAYS[0]).days + 1)]
CACHE = Path("cityheat-cache")
MAX_GB = 0.3


def only_square(raw: np.ndarray, qc: np.ndarray, pixels: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The tile with every pixel outside the square marked as missing."""
    keep = np.zeros(raw.size, bool)
    keep[pixels[pixels >= 0]] = True
    keep = keep.reshape(raw.shape)
    return np.where(keep, raw, 0).astype(raw.dtype), np.where(keep, qc, QC_MISSING).astype(qc.dtype)


def fetch(item, pixels: np.ndarray, budget: data.Budget) -> list[Image]:
    path = CACHE / "pilot" / f"{item.id}.npz"
    if not path.exists():
        arrays = {}
        with rasterio.Env(**data.GDAL):
            for lst, qc in data.LAYERS.values():
                arrays[lst], arrays[qc] = only_square(data._read_layer(item, lst, budget), data._read_layer(item, qc, budget), pixels)
        data._save(path, **arrays)
    name = data.read_name(item.id)
    return [Image(name.satellite, time, name.day, name.tile, *data._load(path, *layers)) for time, layers in data.LAYERS.items()]


def find_seen_images(catalog) -> list:
    period = f"{DAYS[0] - timedelta(1)}/{DAYS[-1] + timedelta(1)}"
    found = data._search(catalog, "MODIS, pilot days", collections=[data.COLLECTION], bbox=data._tile_middle(TILE), datetime=period)
    items = data.choose_items(found, TILE, set(DAYS))
    if len(items) != len(DAYS) * len(SATELLITES):
        raise CityHeatError(f"Found {len(items)} images of the pilot days, expected {len(DAYS) * len(SATELLITES)}")
    return items


def place_values(kelvins: list[np.ndarray], places: list[Area]) -> np.ndarray:
    """One value for each place: the median of its day values. NaN if no day counts."""
    size = kelvins[0].size
    city, ring = cell_table([p.city for p in places], size), cell_table([p.ring for p in places], size)
    days = np.array([mean_if_covered(city, k) - mean_if_covered(ring, k) for k in kelvins])
    out = np.full(len(places), np.nan)
    some = np.isfinite(days).any(0)
    out[some] = np.nanmedian(days[:, some], axis=0)
    return out


def false_alarms(places: list[Area], values: np.ndarray, width: int, lands: np.ndarray) -> tuple[int, int]:
    """How many places fall outside the range of the others, and how many could be judged."""
    middles = np.array([(np.mean(p.city // width), np.mean(p.city % width)) for p in places])
    cells = [set(p.city.tolist()) for p in places]
    alarms = judged = 0
    for i in np.flatnonzero(np.isfinite(values)):
        km = np.hypot(*(middles - middles[i]).T)
        similar = similar_land(lands, lands[i])
        others = [j for j in np.argsort(km, kind="stable") if km[j] <= s.PLACE_MAX_KM and similar[j] and np.isfinite(values[j]) and cells[i].isdisjoint(cells[j])]
        if not others:
            continue
        background = background_range(list(values[others]), count_separate([places[j] for j in others]))
        if background.low is not None:
            judged += 1
            alarms += not background.low <= values[i] <= background.high
    return alarms, judged


def to_middle(city: np.ndarray, n: int) -> np.ndarray:
    """The shape of a city, moved to the middle of an empty square."""
    rows, cols = np.nonzero(city)
    out = np.zeros((n, n), bool)
    out[rows - (rows.min() + rows.max()) // 2 + n // 2, cols - (cols.min() + cols.max()) // 2 + n // 2] = True
    return out


def shape_row(city: City, maps: Maps, kelvins: dict) -> str:
    """One line of the false-alarm table."""
    grid = Grid(city.lon, city.lat)
    shape = to_middle(find_city(data.load_maps(None, grid, CACHE, None), grid, s.MIN_CITY_SHARE), SQUARE.n)
    places = find_places(maps, shape, SQUARE.tile_pixels(TILE) >= 0)
    lands = np.array([land_of(maps, p) for p in places])
    line = f"| {city.name} | {shape.sum()} | {len(places)} |"
    for time in reversed(TIMES):
        for sat in SATELLITES:
            alarms, judged = false_alarms(places, place_values(kelvins[sat, time], places), SQUARE.n, lands) if places else (0, 0)
            line += f" {100 * alarms / judged:.0f}% of {judged} |" if judged else " too few places |"
    return line


def main() -> None:
    catalog, budget = data.open_catalog(), data.Budget(MAX_GB)
    maps = data.load_maps(catalog, SQUARE, CACHE, budget)
    site = Site(LAHORE, maps, SQUARE)
    kelvins: dict = {}
    for item in find_seen_images(catalog):
        for image in fetch(item, site.pixels, budget):
            site.series[image.satellite, image.time].add(image)
            kelvins.setdefault((image.satellite, image.time), []).append(to_kelvin(*site.cut_out(image))[0])

    print("Output of: python scripts/pilot.py   (15 to 25 May 2020, a square of 220 km around Lahore, not part of the study)\n")
    print("Lahore minus its countryside, in kelvin. Median of the days that count.\n")
    print("| Satellite, time | Days | Lahore | Rural places, range | Rural places, spread | Places (separate) | Strict filter only | City pixels it keeps |")
    print("|---" * 8 + "|")
    first_place, n_places = len(site.masks.areas), len(site.masks.places)
    for time in reversed(TIMES):
        for sat in SATELLITES:
            days = np.array(list(site.series[sat, time].days.values()))
            places = place_values(kelvins[sat, time], site.masks.places)
            used = [p for p, v in zip(site.masks.places, places) if np.isfinite(v)]
            b = background_range(list(places[np.isfinite(places)]), count_separate(used))
            assert days.shape[1] == first_place + n_places + 2  # areas, places, strict filter, filter effect
            print(f"| {sat}, {time} | {np.isfinite(days[:, 0]).sum()} | {np.nanmedian(days[:, 0]):+.2f} | {b.low:+.2f} to {b.high:+.2f} | "
                  f"{b.sd:.2f} | {b.places} ({b.separate}) | {np.nanmedian(days[:, -2]):+.2f} | {np.median(site.series[sat, time].strict_shares):.0%} |")

    print("\nFalse alarms: rural places judged different from other rural places. The target is 5%.\n")
    print("| Shape of | Cells | Rural places | " + " | ".join(f"{sat}, {time}" for time in reversed(TIMES) for sat in SATELLITES) + " |")
    print("|---" * 7 + "|")
    with Pool() as pool:
        print("\n".join(pool.map(partial(shape_row, maps=maps, kelvins=kelvins), s.load_cities(), chunksize=1)))


if __name__ == "__main__":
    try:
        main()
    except CityHeatError as e:
        sys.exit(f"STOPPED: {e}")
