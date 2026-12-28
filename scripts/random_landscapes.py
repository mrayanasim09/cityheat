"""How often does the background test call a city different when it has no effect at all? Real maps, made-up temperatures.

Usage: python scripts/random_landscapes.py > docs/random_landscapes.txt

Each random landscape is smooth noise that knows nothing of the city. The city, its countryside and its background places
are the real ones, so this shows whether the range works for the places that each city really has. The target is 5%.
"""

from multiprocessing import Pool
from pathlib import Path

import numpy as np
from scipy import ndimage

from cityheat import data
from cityheat import settings as s
from cityheat.grid import Grid
from cityheat.masks import Masks, build_masks, count_separate
from cityheat.stats import background_range, cell_table

SMOOTH_KM = (8, 20)
RUNS = 1000


def false_alarms(masks: Masks, n: int, smooth_km: float, runs: int, rng: np.random.Generator) -> float:
    """Percent of landscapes in which the city falls outside the range of its places."""
    areas = [masks.areas[0], *masks.places]
    city, ring = cell_table([a.city for a in areas], n * n), cell_table([a.ring for a in areas], n * n)
    n_city, n_ring, separate = np.diff(city.indptr), np.diff(ring.indptr), count_separate(masks.places)
    alarms = 0
    for _ in range(runs):
        land = ndimage.gaussian_filter(rng.normal(size=(n, n)), smooth_km, mode="wrap").ravel()
        values = city @ land / n_city - ring @ land / n_ring
        b = background_range(list(values[1:]), separate)
        alarms += not b.low <= values[0] <= b.high
    return 100 * alarms / runs


def row(city: s.City) -> str | None:
    grid = Grid(city.lon, city.lat)
    masks = build_masks(data.load_maps(data.open_catalog(), grid, Path("cityheat-cache"), data.Budget(1)), grid)
    if count_separate(masks.places) < s.MIN_SEPARATE_PLACES:
        return None
    rng = np.random.default_rng(20261229)
    return f"| {city.name} | " + " | ".join(f"{false_alarms(masks, grid.n, km, RUNS, rng):.0f}%" for km in SMOOTH_KM) + " |"


def main() -> None:
    print(f"Output of: python scripts/random_landscapes.py   (real maps, made-up temperatures, {RUNS} landscapes for each number)\n")
    print("| City | " + " | ".join(f"Smooth over {km} km" for km in SMOOTH_KM) + " |\n|---" + "|---" * len(SMOOTH_KM) + "|")
    with Pool(6) as pool:
        print("\n".join(line for line in pool.map(row, s.load_cities(), chunksize=1) if line))
    print("\nThe target is 5%. Chance alone moves a number by up to about 1.4.")


if __name__ == "__main__":
    main()
