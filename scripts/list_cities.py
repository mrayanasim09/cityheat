"""Find every city of one MODIS tile by the rule in DECISIONS.md section 2. Opens maps only, no temperatures.

First a quick look at the whole tile (land cover at about 160 m) for groups that could be large enough,
then the real rule on the full maps. Prints one line for each group and why it stays or goes.
"""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform, transform_bounds
from rasterio.windows import from_bounds
from scipy import ndimage

from cityheat import CityHeatError, data
from cityheat import settings as s
from cityheat.grid import TILE_M, Grid
from cityheat.masks import build_masks, count_separate

QUICK_MIN_CELLS = 22  # lower than the real limit, because the quick look is rough
PER_DEGREE = 750
SINUSOIDAL = "+proj=sinu +lon_0=0 +R=6371007.181 +units=m +no_defs"


def quick_look(catalog, tile: str) -> list[tuple[float, float]]:
    """Middle points of groups of built-up cells, largest first."""
    left, top = (int(tile[1:3]) - 18) * TILE_M, (9 - int(tile[4:6])) * TILE_M
    west, south, east, north = transform_bounds(SINUSOIDAL, "EPSG:4326", left, top - TILE_M, left + TILE_M, top, densify_pts=101)
    built = np.zeros((round((north - south) * PER_DEGREE), round((east - west) * PER_DEGREE)), np.float32)
    items = data.choose_worldcover(data._search(catalog, "WorldCover", collections=["esa-worldcover"], bbox=(west, south, east, north)))

    def read(item):
        with rasterio.Env(**data.GDAL), data._open(item, "map") as src:
            l, b, r, t = max(src.bounds.left, west), max(src.bounds.bottom, south), min(src.bounds.right, east), min(src.bounds.top, north)
            if l >= r or b >= t:
                return
            shape = round((t - b) * PER_DEGREE), round((r - l) * PER_DEGREE)
            part = src.read(1, window=from_bounds(l, b, r, t, transform=src.transform), out_shape=shape) == data.CLASSES["built"]
            row, col = round((north - t) * PER_DEGREE), round((l - west) * PER_DEGREE)
            target = built[row:row + shape[0], col:col + shape[1]]
            target[:] = part[:target.shape[0], :target.shape[1]]

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(read, items))
    # An equal-area grid of 1 km around the middle of the tile
    crs = f"+proj=laea +lat_0={(south + north) / 2} +lon_0={(west + east) / 2} +units=m"
    x0, y0, x1, y1 = transform_bounds("EPSG:4326", crs, west, south, east, north, densify_pts=101)
    grid = from_origin(x0, y1, 1000, 1000)
    share = np.zeros((int((y1 - y0) / 1000), int((x1 - x0) / 1000)), np.float32)
    reproject(built, share, src_transform=from_origin(west, north, 1 / PER_DEGREE, 1 / PER_DEGREE), src_crs="EPSG:4326",
              dst_transform=grid, dst_crs=crs, resampling=Resampling.average)
    groups, count = ndimage.label(share >= s.MIN_CITY_SHARE, np.ones((3, 3)))
    sizes = ndimage.sum_labels(np.ones(share.shape), groups, range(1, count + 1))
    big = [i + 1 for i in np.argsort(-sizes) if sizes[i] >= QUICK_MIN_CELLS]
    rows, cols = zip(*ndimage.center_of_mass(groups > 0, groups, big))
    lon, lat = transform(crs, "EPSG:4326", *(grid * (np.array(cols) + 0.5, np.array(rows) + 0.5)))
    return [(round(a, 2), round(b, 2)) for a, b in zip(lon, lat)]


def choose(found: list[tuple]) -> list[tuple]:
    """Largest first. A city stays unless it has a problem, was already found, or shares too much countryside with a larger one."""
    kept, rows = [], []
    for size, where, problem, city, ring, separate in sorted(found, key=lambda f: -f[0]):
        for other_where, other_city, other_ring in kept:
            if problem:
                break
            shared = 100 * len(ring & other_ring) / min(len(ring), len(other_ring))
            if city & other_city:
                problem = f"same city as {other_where}"
            elif shared > s.MAX_SHARED_RING_PCT:
                problem = f"shares {shared:.0f}% of the smaller countryside with {other_where}"
        if not problem:
            kept.append((where, city, ring))
        rows.append((where, size, len(ring), separate, problem))
    return rows


def main(tile: str, cache: Path) -> None:
    catalog, budget = data.open_catalog(), data.Budget(2)
    found = []
    for lon, lat in quick_look(catalog, tile):
        grid = Grid(lon, lat)
        where = f"lon = {lon}, lat = {lat}"
        if tile not in grid.modis_tiles(grid.km_from_centre < 1):
            continue
        maps = data.load_maps(catalog, grid, cache, budget)
        try:
            masks = build_masks(maps, grid)
        except CityHeatError as e:
            print(f"OUT   {where}: {e}", flush=True)
            continue
        area = masks.areas[0]
        pixels = grid.tile_pixels(masks.tile).ravel()
        found.append((len(area.city), where, area.problem, set(pixels[area.city]), set(pixels[area.ring]), count_separate(masks.places)))
    chosen = choose(found)
    for where, size, countryside, separate, problem in chosen:
        print(f"{'OUT  ' if problem else 'KEEP '} {where}: {size} city cells, {countryside} countryside, {separate} separate places"
              + (f", {problem}" if problem else ""), flush=True)
    print(f"{sum(not c[-1] for c in chosen)} cities. Map data read: {budget.used / 1e9:.2f} GB")


if __name__ == "__main__":
    main(sys.argv[1], Path("cityheat-cache"))
