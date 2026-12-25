"""A fake city with a known answer. Images are made as raw satellite numbers, so the whole path is tested."""

import numpy as np

from cityheat import settings as s
from cityheat.analysis import Image, Site, analyse
from cityheat.grid import TILE_PIXELS, Grid
from cityheat.masks import Maps, find_city
from cityheat.settings import City

GOOD, ERROR_2K, BAD = 0, 81, 2  # QC flags
N = 200
GRID = Grid(74.34, 31.55, N)
TILE = "h24v05"
PIXELS = GRID.tile_pixels(TILE)
CITY = City("Fake", 74.34, 31.55)
ROWS, COLS = np.indices((N, N))
FROM_MIDDLE = np.hypot(ROWS - N // 2, COLS - N // 2)
ALL = tuple((sat, time) for sat in ("Terra", "Aqua") for time in ("day", "night"))


def maps(radius: float = 5, n: int = N) -> Maps:
    """Dense core (90%), a 60% belt, a 30% belt, and farmland."""
    rows, cols = np.indices((n, n))
    r = np.hypot(rows - n // 2, cols - n // 2)
    built = np.select([r <= radius, r <= radius + 1.5, r <= radius + 3], [0.9, 0.6, 0.3], 0.02)
    return Maps(built=built, crop=np.where(built < 0.1, 0.9, 0.0), water=np.zeros((n, n)), height=np.full((n, n), 200.0))


def on_tile(values: np.ndarray, fill: int, dtype) -> np.ndarray:
    """Put values of the 1 km grid at their pixels in a whole tile."""
    tile = np.full(TILE_PIXELS**2, fill, dtype)
    tile[PIXELS.ravel()] = values.ravel()
    return tile.reshape(TILE_PIXELS, TILE_PIXELS)


def images(difference=2.0, days=12, series=(("Terra", "day"),), land=None, years=s.YEARS, change=None, seed=0, field=0.0):
    """Every built-up cell above 25% is warmer by `difference`. The yearly differences vary but average exactly to it.
    `change(kelvin, qc, day)` may edit the grid before it becomes a tile. `field` is added everywhere."""
    rng = np.random.default_rng(seed)
    hot = (land or maps()).built >= 0.25
    wobble = np.linspace(-0.15, 0.15, len(years))
    for satellite, time in series:
        for extra, year in zip(wobble, years):
            for day in s.season_days(year)[:days]:
                kelvin = 300 + rng.normal(0, 3) + (difference + extra) * hot + rng.normal(0, 0.3, (N, N)) + field
                qc = np.zeros((N, N), np.uint8)
                if change:
                    change(kelvin, qc, day)
                raw = np.round(kelvin / 0.02).astype(np.uint16)
                yield Image(satellite, time, day, TILE, on_tile(raw, 0, np.uint16), on_tile(qc, 255, np.uint8))


def run(land=None, city=CITY, **kwargs) -> dict:
    land = land or maps()
    return analyse([Site(city, land, GRID)], images(land=land, **kwargs))[0]


def terra_day(result: dict) -> dict:
    return result["satellites"]["Terra"]["day"]


CORE = find_city(maps(), GRID, s.MIN_CITY_SHARE)
