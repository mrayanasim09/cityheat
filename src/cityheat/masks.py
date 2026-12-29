"""Which cells are city, countryside and background places (DECISIONS.md sections 2, 4 and 5)."""

from dataclasses import dataclass, replace
from itertools import product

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
class Area:
    """Flat cell numbers of a city (or a city-shaped place) and of its countryside."""

    label: str
    city: np.ndarray
    ring: np.ndarray
    problem: str | None = None  # why it cannot be used


@dataclass(frozen=True)
class Masks:
    tile: str
    areas: list[Area]  # first is primary
    places: list[Area]  # nearest first, only those with land like the city's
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


def _open_land(maps: Maps) -> np.ndarray:
    return (maps.built < s.MAX_BUILT) & (maps.water < s.MAX_WATER)


def _near_height(height: np.ndarray, reference: np.ndarray) -> np.ndarray:
    """Cells within 100 m of the median height of the reference cells."""
    known = reference[np.isfinite(reference)]
    if not known.size:
        return np.zeros(height.shape, bool)
    return np.abs(height - np.median(known)) <= s.MAX_HEIGHT_DIFF_M


def find_ring(maps: Maps, city: np.ndarray, km: tuple[int, int], cropland: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Return the countryside, and the same area before the height rule."""
    distance = ndimage.distance_transform_edt(~city)
    land = (maps.crop >= s.MIN_CROP) & (maps.water < s.MAX_WATER) if cropland else _open_land(maps)
    flat = (distance >= km[0]) & (distance <= km[1]) & land
    return flat & _near_height(maps.height, maps.height[city]), flat


def split_directions(city: np.ndarray, ring: np.ndarray) -> dict[str, np.ndarray]:
    middle_row, middle_col = (v.mean() for v in np.nonzero(city))
    rows, cols = np.indices(city.shape)
    bearing = np.degrees(np.arctan2(cols - middle_col, middle_row - rows)) % 360
    quarter = ((bearing + 45) // 90).astype(int) % 4
    return {name: ring & (quarter == i) for i, name in enumerate(("north", "east", "south", "west"))}


def find_places(maps: Maps, city: np.ndarray, in_tile: np.ndarray) -> list[Area]:
    """Move the city's shape to rural places. Each place gets its own countryside."""
    n_rows, n_cols = city.shape
    rows, cols = np.nonzero(city)
    # Surroundings of the shape, found on a larger canvas so that no edge cuts them.
    edge = s.RING_KM[1] + 1
    top, left = rows.min() - edge, cols.min() - edge
    canvas = np.zeros((np.ptp(rows) + 1 + 2 * edge, np.ptp(cols) + 1 + 2 * edge), bool)
    canvas[rows - top, cols - left] = True
    distance = ndimage.distance_transform_edt(~canvas)
    around_rows, around_cols = np.nonzero((distance >= s.RING_KM[0]) & (distance <= s.RING_KM[1]))
    around_rows, around_cols = around_rows + top, around_cols + left

    open_land = _open_land(maps)
    steps = range(-s.PLACE_MAX_KM, s.PLACE_MAX_KM + 1, s.PLACE_STEP_KM)
    shifts = sorted((dy**2 + dx**2, dy, dx) for dy, dx in product(steps, steps) if dy**2 + dx**2 <= s.PLACE_MAX_KM**2)
    places = []
    for _, dy, dx in shifts:
        r, c = rows + dy, cols + dx
        if r.min() < 0 or c.min() < 0 or r.max() >= n_rows or c.max() >= n_cols or not in_tile[r, c].all():
            continue
        heights = maps.height[r, c]
        rural = open_land[r, c] & _near_height(heights, heights)
        if 100 * rural.sum() < s.PLACE_MIN_RURAL_PCT * len(r):
            continue
        ring_r, ring_c = around_rows + dy, around_cols + dx
        keep = (ring_r >= 0) & (ring_c >= 0) & (ring_r < n_rows) & (ring_c < n_cols)
        keep[keep] = in_tile[ring_r[keep], ring_c[keep]]
        if 100 * keep.sum() < s.PLACE_MIN_RING_PCT * len(keep):
            continue
        ring_r, ring_c = ring_r[keep], ring_c[keep]
        good = open_land[ring_r, ring_c] & _near_height(maps.height[ring_r, ring_c], heights)
        if good.sum() >= s.MIN_RING_CELLS:
            places.append(Area(f"{dy:+d} km, {dx:+d} km", r * n_cols + c, ring_r[good] * n_cols + ring_c[good]))
    return places


def land_of(maps: Maps, area: Area) -> np.ndarray:
    """Median height of the city or place, and mean cropland share of its countryside."""
    heights = maps.height.ravel()[area.city]
    known = heights[np.isfinite(heights)]
    if not known.size or not area.ring.size:
        return np.array([np.nan, np.nan])
    return np.array([np.median(known), maps.crop.ravel()[area.ring].mean()])


def similar_land(lands: np.ndarray, reference: np.ndarray, max_crop_diff: float = s.MAX_CROP_DIFF) -> np.ndarray:
    """Which places have land like the reference: height within 100 m, cropland within 20 points."""
    height, crop = np.abs(np.reshape(lands, (-1, 2)) - reference).T
    return (height <= s.MAX_HEIGHT_DIFF_M) & (crop <= max_crop_diff + 1e-9)


def count_separate(places: list[Area]) -> int:
    """How many places do not overlap, taken in order."""
    taken: set[int] = set()
    count = 0
    for place in places:
        cells = place.city.tolist()
        if taken.isdisjoint(cells):
            taken.update(cells)
            count += 1
    return count


def _area(label: str, city: np.ndarray | None, ring: np.ndarray | None) -> Area:
    if city is None:
        return Area(label, np.array([], int), np.array([], int), "no such city area")
    problem = None
    if city.sum() < s.MIN_CITY_CELLS:
        problem = f"only {city.sum()} city cells, need {s.MIN_CITY_CELLS}"
    elif ring.sum() < s.MIN_RING_CELLS:
        problem = f"only {ring.sum()} countryside cells, need {s.MIN_RING_CELLS}"
    return Area(label, np.flatnonzero(city), np.flatnonzero(ring), problem)


def build_masks(maps: Maps, grid: Grid) -> Masks:
    city = find_city(maps, grid, s.MIN_CITY_SHARE)
    if city is None:
        raise CityHeatError(
            f"No built-up area within {s.SEARCH_RADIUS_KM} km of lon {grid.lon}, lat {grid.lat}. Check the coordinates."
        )
    ring, before_height = find_ring(maps, city, s.RING_KM)
    areas = [_area("primary", city, ring)]
    for share in s.OTHER_CITY_SHARES:
        other = find_city(maps, grid, share)
        areas.append(_area(f"city >={share:.0%} built", other, None if other is None else find_ring(maps, other, s.RING_KM)[0]))
    areas.append(_area("countryside 5-20 km", city, find_ring(maps, city, s.NEAR_RING_KM)[0]))
    areas.append(_area("countryside cropland", city, find_ring(maps, city, s.RING_KM, cropland=True)[0]))
    areas += [_area(f"countryside {name}", city, part) for name, part in split_directions(city, ring).items()]

    tiles = grid.modis_tiles(city | ring)
    if len(tiles) > 1:
        raise CityHeatError(f"City and countryside cross {len(tiles)} satellite tiles ({', '.join(sorted(tiles))}). Not supported yet.")
    (tile,) = tiles
    in_tile = grid.tile_pixels(tile) >= 0
    areas = [replace(a, problem=a.problem or (None if in_tile.ravel()[np.r_[a.city, a.ring]].all() else "crosses into another satellite tile"))
             for a in areas]
    removed = 100 * (1 - ring.sum() / before_height.sum()) if before_height.any() else 0.0
    places = find_places(maps, city, in_tile)
    similar = similar_land(np.array([land_of(maps, p) for p in places]), land_of(maps, areas[0]))
    return Masks(tile, areas, [p for p, ok in zip(places, similar) if ok], float(removed))
