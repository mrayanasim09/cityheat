"""A fake city with a known answer. Images are made as raw satellite numbers, so the whole path is tested."""

from datetime import timedelta

import numpy as np

from cityheat import settings as s
from cityheat.analysis import Image, analyse
from cityheat.grid import Grid
from cityheat.masks import Maps, find_city
from cityheat.settings import City

GOOD, ERROR_2K, BAD = 0, 81, 2  # QC flags
N = 120
GRID = Grid(74.34, 31.55, N)
YEARS = 8
CITY = City("Fake", 74.34, 31.55, 2016, 2016 + YEARS - 1)
ROWS, COLS = np.indices((N, N))
FROM_MIDDLE = np.hypot(ROWS - N // 2, COLS - N // 2)


def maps(radius: float = 5) -> Maps:
    """Dense core (90%), a 60% belt, a 30% belt, and farmland."""
    built = np.select([FROM_MIDDLE <= radius, FROM_MIDDLE <= radius + 1.5, FROM_MIDDLE <= radius + 3], [0.9, 0.6, 0.3], 0.02)
    return Maps(built=built, crop=np.where(built < 0.1, 0.9, 0.0), water=np.zeros((N, N)), height=np.full((N, N), 200.0))


def raw_image(difference: float, hot: np.ndarray, rng: np.random.Generator, base: float = 300.0) -> np.ndarray:
    kelvin = base + difference * hot + rng.normal(0, 0.3, (N, N))
    return np.round(kelvin / 0.02).astype(np.uint16)


def images(difference=2.0, days=12, series=(("Terra", "day"),), land=None, city=CITY, change=None, seed=0):
    """Every built-up cell above 25% is warmer by `difference`. Years differ by +0.1 and -0.1, which averages to zero."""
    rng = np.random.default_rng(seed)
    land = land or maps()
    hot = land.built >= 0.25
    for satellite, time in series:
        for i, year in enumerate(city.years):
            for day in city.days(year)[:days]:
                wobble = 0.1 if i % 2 else -0.1
                raw = raw_image(difference + wobble, hot, rng, base=300 + rng.normal(0, 3))
                image = Image(satellite, time, day, raw, np.zeros((N, N), np.uint8))
                yield change(image) if change else image


def run(land=None, city=CITY, **kwargs) -> dict:
    land = land or maps()
    return analyse(city, land, GRID, images(land=land, city=city, **kwargs))


def terra_day(results: dict) -> dict:
    return results["satellites"]["Terra"]["day"]


CORE = find_city(maps(), GRID, s.CITY_SHARES[0])
ALL = tuple((sat, time) for sat in ("Terra", "Aqua") for time in ("day", "night"))
ONE_DAY = timedelta(1)
