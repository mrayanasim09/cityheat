"""Which cells are city, countryside and background places (DECISIONS.md sections 2 and 5)."""

from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from . import CityHeatError
from . import settings as s
from .grid import Grid


@dataclass(frozen=True)
class Maps:
    """Share of each class (0-1) and height (m) for each cell. NaN means no map data."""

    built: np.ndarray
    crop: np.ndarray
    water: np.ndarray
    height: np.ndarray


@dataclass(frozen=True)
class Definition:
    label: str
    city: np.ndarray | None
    ring: np.ndarray | None
    problem: str | None = None  # why it cannot be used


@dataclass(frozen=True)
class Masks:
    definitions: list[Definition]  # first is primary
    places: np.ndarray  # one row of flat cell numbers for each background place
    height_removed_pct: float  # share of the primary countryside removed by the height rule


def find_city(maps: Maps, grid: Grid, min_built: float) -> np.ndarray | None:
    groups, count = ndimage.label(maps.built >= min_built, structure=np.ones((3, 3)))
    if not count:
        return None
    ids = range(1, count + 1)
    sizes = ndimage.sum_labels(np.ones(grid.shape), groups, ids)
    distances = ndimage.minimum(grid.km_from_centre, groups, ids)
    near = [(-size, km, i) for size, km, i in zip(sizes, distances, ids) if km <= s.SEARCH_RADIUS_KM]
    return groups == min(near)[2] if near else None


def _height_ok(maps: Maps, city: np.ndarray) -> np.ndarray:
    return np.abs(maps.height - np.nanmedian(maps.height[city])) <= s.MAX_HEIGHT_DIFF_M


def find_ring(maps: Maps, city: np.ndarray, km: tuple[int, int], cropland: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Return the countryside, and the same area before the height rule."""
    distance = ndimage.distance_transform_edt(~city) * s.CELL_M / 1000
    land = maps.crop >= s.MIN_CROP if cropland else maps.built < s.MAX_BUILT
    flat = (distance >= km[0]) & (distance <= km[1]) & land & (maps.water < s.MAX_WATER)
    return flat & _height_ok(maps, city), flat


def split_directions(city: np.ndarray, ring: np.ndarray) -> dict[str, np.ndarray]:
    middle_row, middle_col = (v.mean() for v in np.nonzero(city))
    rows, cols = np.indices(city.shape)
    bearing = np.degrees(np.arctan2(cols - middle_col, middle_row - rows)) % 360
    quarter = ((bearing + 45) // 90).astype(int) % 4
    return {name: ring & (quarter == i) for i, name in enumerate(("north", "east", "south", "west"))}


def find_places(maps: Maps, city: np.ndarray) -> np.ndarray:
    """Move the city's shape to rural places."""
    n_rows, n_cols = city.shape
    rural = (maps.built < s.MAX_BUILT) & (maps.water < s.MAX_WATER) & _height_ok(maps, city)
    rows, cols = np.nonzero(city)
    reach = s.PLACE_MAX_KM * 1000 // s.CELL_M
    step = s.PLACE_STEP_KM * 1000 // s.CELL_M
    places = []
    for dy in range(-reach, reach + 1, step):
        for dx in range(-reach, reach + 1, step):
            r, c = rows + dy, cols + dx
            if dy**2 + dx**2 > reach**2 or r.min() < 0 or c.min() < 0 or r.max() >= n_rows or c.max() >= n_cols:
                continue
            if 100 * rural[r, c].sum() >= s.PLACE_MIN_RURAL_PCT * len(rows):
                places.append(r * n_cols + c)
    return np.array(places, dtype=int).reshape(-1, len(rows))


def count_separate(places: np.ndarray) -> int:
    taken: set[int] = set()
    count = 0
    for place in places.tolist():
        if taken.isdisjoint(place):
            taken.update(place)
            count += 1
    return count


def _define(label: str, city: np.ndarray, ring: np.ndarray) -> Definition:
    problem = None
    if city.sum() < s.MIN_CITY_CELLS:
        problem = f"only {city.sum()} city cells, need {s.MIN_CITY_CELLS}"
    elif ring.sum() < s.MIN_RING_CELLS:
        problem = f"only {ring.sum()} countryside cells, need {s.MIN_RING_CELLS}"
    return Definition(label, city, ring, problem)


def build_masks(maps: Maps, grid: Grid) -> Masks:
    definitions = []
    for share in s.CITY_SHARES:
        name = f"city >={share:.0%} built"
        city = find_city(maps, grid, share)
        if city is None:
            if share == s.CITY_SHARES[0]:
                raise CityHeatError(
                    f"No built-up area within {s.SEARCH_RADIUS_KM} km of lon {grid.lon}, lat {grid.lat}. Check the coordinates."
                )
            definitions += [Definition(f"{name}, {r}", None, None, "no such city area") for r in ("10-30 km", "cropland", "5-20 km")]
            continue
        ring, before_height = find_ring(maps, city, s.RING_KM)
        if share == s.CITY_SHARES[0]:
            primary, primary_ring = city, ring
            removed = 100 * (1 - ring.sum() / before_height.sum()) if before_height.any() else 0.0
        definitions += [
            _define(f"{name}, 10-30 km", city, ring),
            _define(f"{name}, cropland", city, find_ring(maps, city, s.RING_KM, cropland=True)[0]),
            _define(f"{name}, 5-20 km", city, find_ring(maps, city, s.NEAR_RING_KM)[0]),
        ]
    for name, part in split_directions(primary, primary_ring).items():
        definitions.append(_define(f"primary city, {name}", primary, part))

    used = np.any([d.city | d.ring for d in definitions if d.problem is None] or [primary], axis=0)
    tiles = grid.modis_tiles(used)
    if len(tiles) > 1:
        raise CityHeatError(f"City and countryside cross {len(tiles)} satellite tiles ({', '.join(sorted(tiles))}). Not supported yet.")
    return Masks(definitions, find_places(maps, primary), float(removed))
