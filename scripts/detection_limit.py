"""How large must a difference be before a city stands out from ordinary countryside? Made-up temperatures only.

Usage: python scripts/detection_limit.py > docs/detection_limit.txt

One city, one satellite, one time of day. The range comes from the package's own code. Assumptions:
- rural places differ by 0.27 K at night and 1.65 K by day, as in scripts/claims_sensitivity.py;
- the city has the same landscape luck as a rural place, plus its true effect;
- the background places are independent of each other. The number of separate places is that of real cities: the lowest,
  the middle and the highest in docs/city_list.txt among the 12 cities that can count.
"""

import numpy as np

from cityheat.stats import background_range

SPREADS = {"night": 0.27, "day": 1.65}
SEPARATE = (11, 48, 147)
EFFECTS = {"night": (0.25, 0.5, 0.75, 1, 1.5, 2), "day": (1, 2, 3, 4, 5, 6)}
RUNS = 4000


def chances(spread: float, separate: int, effects: tuple[float, ...], rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """The middle 95% of the limits, and for each effect how often the city is called WARMER."""
    highs = np.array([background_range(list(rng.normal(0, spread, separate)), separate).high for _ in range(RUNS)])
    city = rng.normal(0, spread, RUNS)
    return np.percentile(highs, [2.5, 50, 97.5]), np.array([np.mean(city + e > highs) for e in effects])


def main() -> None:
    print(f"Output of: python scripts/detection_limit.py   (made-up temperatures only, {RUNS} runs for each line)")
    for time, spread in SPREADS.items():
        rng = np.random.default_rng(20261229)
        print(f"\nBy {time}, rural spread {spread} K. Percent of cities called WARMER for each true effect:\n")
        print("| Separate places | Limit, middle (95% of cases) | " + " | ".join(f"{e:g} K" for e in EFFECTS[time]) + " |")
        print("|---" * (len(EFFECTS[time]) + 2) + "|")
        for separate in SEPARATE:
            (low, middle, high), found = chances(spread, separate, EFFECTS[time], rng)
            print(f"| {separate} | {middle:.1f} K ({low:.1f} to {high:.1f}) | " + " | ".join(f"{100 * f:.0f}" for f in found) + " |")


if __name__ == "__main__":
    main()
