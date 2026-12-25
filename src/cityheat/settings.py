"""City settings (one TOML file per city) and the fixed rules from DECISIONS.md."""

import tomllib
from dataclasses import dataclass
from datetime import date, timedelta
from importlib import resources
from pathlib import Path

from . import CityHeatError

# DECISIONS.md section 1
SEASON = ((5, 1), (6, 30))
GRID_CELLS = 220
CELL_M = 1000
# Section 2
CITY_SHARES = (0.50, 0.25, 0.80)  # first is primary
SEARCH_RADIUS_KM = 15
RING_KM = (10, 30)
NEAR_RING_KM = (5, 20)
MAX_BUILT = 0.10
MAX_WATER = 0.10
MIN_CROP = 0.70
MAX_HEIGHT_DIFF_M = 100
MIN_CITY_CELLS = 30
MIN_RING_CELLS = 300
# Section 3
KELVIN_RANGE = (200.0, 360.0)
MAX_IMPOSSIBLE_PCT = 1
MIN_VALID_PCT = 80
MIN_DAYS = 10
MIN_YEARS = 8
# Section 5
PLACE_STEP_KM = 5
PLACE_MAX_KM = 100
PLACE_MIN_RURAL_PCT = 90
MIN_SEPARATE_PLACES = 10
MIN_RESULTS = 7
DEPENDS_PCT = 20


@dataclass(frozen=True)
class City:
    name: str
    lon: float
    lat: float
    first_year: int
    last_year: int
    excluded: tuple[tuple[date, date], ...] = ()

    def __post_init__(self):
        if not (-180 <= self.lon <= 180 and -80 <= self.lat <= 80):
            raise CityHeatError(f"{self.name}: lon {self.lon}, lat {self.lat} is not a usable point")
        if self.first_year > self.last_year:
            raise CityHeatError(f"{self.name}: first_year is after last_year")

    @property
    def years(self) -> range:
        return range(self.first_year, self.last_year + 1)

    def is_excluded(self, day: date) -> bool:
        return any(a <= day <= b for a, b in self.excluded)

    def days(self, year: int) -> list[date]:
        """Every day of the season that may be used."""
        start, end = date(year, *SEASON[0]), date(year, *SEASON[1])
        days = (start + timedelta(n) for n in range((end - start).days + 1))
        return [d for d in days if not self.is_excluded(d)]


def load_city(name_or_path: str) -> City:
    """Load a built-in city by name, or a city from a .toml file."""
    if name_or_path.endswith(".toml"):
        path = Path(name_or_path)
    else:
        path = resources.files("cityheat") / "cities" / f"{name_or_path.lower()}.toml"
    if not path.is_file():
        raise CityHeatError(f"No settings file for '{name_or_path}'")
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    raw["excluded"] = tuple(tuple(pair) for pair in raw.get("excluded", []))
    try:
        return City(**raw)
    except TypeError as e:
        raise CityHeatError(f"{path.name}: {e}") from e
