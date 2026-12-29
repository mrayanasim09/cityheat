"""How much of each city's land lies in the 220 km square that was seen in the pilot. Maps only, no temperatures.

Usage: python scripts/seen_land.py > docs/seen_land.txt
"""

from multiprocessing import Pool
from pathlib import Path

import numpy as np
from rasterio.warp import transform

from cityheat import data
from cityheat import settings as s
from cityheat.grid import Grid
from cityheat.masks import Area, build_masks

SQUARE = Grid(74.34, 31.55, 220)  # the square of scripts/pilot.py
CACHE = Path("cityheat-cache")


def seen_cells(grid: Grid) -> np.ndarray:
    """For each cell of the grid: does its centre lie in the square?"""
    x, y = transform(grid.crs, SQUARE.crs, *(v.ravel() for v in grid._cell_centres))
    west, south, east, north = SQUARE.bounds
    x, y = np.array(x), np.array(y)
    return (x > west) & (x < east) & (y > south) & (y < north)


def touches(seen: np.ndarray, place: Area) -> bool:
    """The value of a place uses its shape and its countryside, so either one counts."""
    return bool(seen[place.city].any() or seen[place.ring].any())


def row(city: s.City) -> str:
    grid = Grid(city.lon, city.lat)
    masks = build_masks(data.load_maps(data.open_catalog(), grid, CACHE, data.Budget(1)), grid)
    seen, area = seen_cells(grid), masks.areas[0]
    touched = sum(touches(seen, p) for p in masks.places)
    return f"| {city.name} | {100 * seen[area.city].mean():.0f}% | {100 * seen[area.ring].mean():.0f}% | {touched} of {len(masks.places)} |"


def main() -> None:
    print("Output of: python scripts/seen_land.py   (maps only; the square of 220 km around Lahore that was seen in the pilot)\n")
    print("| City | City cells seen | Countryside cells seen | Background places on seen land, shape or countryside |")
    print("|---|---|---|---|")
    with Pool(4) as pool:
        print("\n".join(pool.map(row, s.load_cities(), chunksize=1)))


if __name__ == "__main__":
    main()
