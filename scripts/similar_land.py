"""What does the similar-land rule (DECISIONS.md section 7, 29 December 2026) remove? Opens maps only, no temperatures.

Usage: python scripts/similar_land.py > docs/similar_land.txt
"""

from pathlib import Path

import numpy as np

from cityheat import data
from cityheat import settings as s
from cityheat.grid import Grid
from cityheat.masks import build_masks, count_separate, find_places, land_of, similar_land

OTHER_LIMITS = (0.10, 0.30)  # cropland limits to compare with the rule


def row(city: s.City, catalog) -> str:
    grid = Grid(city.lon, city.lat)
    maps = data.load_maps(catalog, grid, Path("cityheat-cache"), data.Budget(1))
    masks = build_masks(maps, grid)
    shape = np.zeros(grid.n**2, bool)
    shape[masks.areas[0].city] = True
    every = find_places(maps, shape.reshape(grid.n, grid.n), grid.tile_pixels(masks.tile) >= 0)
    height, crop = home = land_of(maps, masks.areas[0])
    lands = np.array([land_of(maps, p) for p in every]).reshape(-1, 2)
    others = [count_separate([p for p, ok in zip(every, similar_land(lands, home, limit)) if ok]) for limit in OTHER_LIMITS]
    middle = [f"{v:{f}}" for v, f in zip(np.median(lands, axis=0), (".0f", ".0%"))] if every else ["none", "none"]
    return (f"| {city.name} | {height:.0f} m | {middle[0]}{' m' if every else ''} | {crop:.0%} | {middle[1]} "
            f"| {count_separate(every)} | {others[0]} | {count_separate(masks.places)} | {others[1]} |")


def main() -> None:
    catalog = data.open_catalog()
    print("Output of: python scripts/similar_land.py   (maps only)\n")
    print("| City | Height | Middle height of all places | Cropland around the city | Middle cropland around all places "
          "| Separate places, all | Cropland within 10 points | Within 20 points (the rule) | Within 30 points |\n" + "|---" * 9 + "|")
    for city in s.load_cities():
        print(row(city, catalog), flush=True)


if __name__ == "__main__":
    main()
