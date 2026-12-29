"""The cities, and the fixed rules from DECISIONS.md."""

import tomllib
from dataclasses import dataclass
from datetime import date, timedelta
from importlib import resources
from pathlib import Path

from . import CityHeatError

# DECISIONS.md section 1
YEARS = range(2016, 2023)
SEASON = ((5, 1), (6, 30))
SEEN_DAYS = (date(2020, 5, 15), date(2020, 5, 25))  # first and last
GRID_CELLS = 340  # cells of 1 km, so distances in cells are also km
CELL_M = 1000
# Section 2
MIN_CITY_SHARE = 0.50
SEARCH_RADIUS_KM = 15
RING_KM = (10, 30)
MAX_BUILT = 0.10
MAX_WATER = 0.10
MAX_HEIGHT_DIFF_M = 100
MIN_CITY_CELLS = 30
MIN_RING_CELLS = 300
MAX_SHARED_RING_PCT = 50
# Section 3
KELVIN_RANGE = (200.0, 360.0)
MAX_IMPOSSIBLE_PCT = 1
MIN_VALID_PCT = 80
MIN_DAYS = 10
MIN_YEARS = 6
# Section 4, sensitivity
OTHER_CITY_SHARES = (0.25, 0.80)
NEAR_RING_KM = (5, 20)
MIN_CROP = 0.70
MIN_STRICT_CITY_CELLS = 10
# Section 5
PLACE_STEP_KM = 5
PLACE_MAX_KM = 100
PLACE_MIN_RURAL_PCT = 90
PLACE_MIN_RING_PCT = 80
MIN_SEPARATE_PLACES = 10
MAX_CROP_DIFF = 0.20  # section 7, 29 December 2026; the height limit is MAX_HEIGHT_DIFF_M
# Section 6
CHECK_MIN_PCT = 80  # section 7, 29 December 2026
H1_MIN_PCT = 80
H2_MIN_PCT = 75
H3_MIN_PCT = 50
H3_MIN_KELVIN = 1.0
MIN_CITIES = 8
MIN_CLEAR_CITIES = 4


@dataclass(frozen=True)
class City:
    name: str
    lon: float
    lat: float
    seen: bool = False  # looked at before the rules were written, so left out of the claims
    land_seen: bool = False  # not measured before, but some of its city or countryside lies in the pilot square

    def __post_init__(self):
        # The name becomes the name of the result file
        if not isinstance(self.name, str) or not self.name.strip() or not self.name.isprintable() or set(self.name) & set("/\\:"):
            raise CityHeatError(f"City name {self.name!r} must be text without / \\ or :")
        if not (-180 <= self.lon <= 180 and -80 <= self.lat <= 80):
            raise CityHeatError(f"{self.name}: lon {self.lon}, lat {self.lat} is not a usable point")


def is_seen(day: date) -> bool:
    return SEEN_DAYS[0] <= day <= SEEN_DAYS[1]


def season_days(year: int) -> list[date]:
    """Every day of the season that may be used."""
    start, end = date(year, *SEASON[0]), date(year, *SEASON[1])
    days = (start + timedelta(n) for n in range((end - start).days + 1))
    return [d for d in days if not is_seen(d)]


def load_cities(path: Path | None = None) -> list[City]:
    """The cities of the study, or those in the user's own .toml file."""
    path = path or resources.files("cityheat") / "cities.toml"
    if not path.is_file():
        raise CityHeatError(f"No settings file {path}")
    try:
        cities = [City(**raw) for raw in tomllib.loads(path.read_text(encoding="utf-8"))["city"]]
    except (KeyError, TypeError, tomllib.TOMLDecodeError) as e:
        raise CityHeatError(f"{path}: {e}. Each city needs a [[city]] line, then name, lon and lat.") from e
    if not cities:
        raise CityHeatError(f"{path} holds no city")
    return cities


def pick_cities(names: list[str]) -> list[City]:
    """Cities by name or from .toml files. No names means the whole study."""
    study = load_cities()
    picked = [] if names else study
    for name in names:
        if name.endswith(".toml"):
            picked += load_cities(Path(name))
        elif found := [c for c in study if c.name.lower() == name.lower()]:
            picked += found
        else:
            raise CityHeatError(f"No city '{name}'. Known: {', '.join(c.name for c in study)}. For another city, give a .toml file.")
    return picked
