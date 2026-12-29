"""How likely are the check and each claim (H1, H2, H3) to hold for a given true effect? Made-up temperatures only.

Usage: python scripts/claims_sensitivity.py > docs/claims_sensitivity.txt

Every verdict and claim comes from the package's own code. These are the assumptions, all in kelvin:
- 12 cities, each with the number of separate background places in docs/city_list.txt.
- One value for each of the 7 years. Cloud, missing days and missing cities are not simulated.
- Rural places differ by PLACE_SD: 0.27 at night and 1.65 by day, as seen on 11 days near Lahore. Seven years
  and other landscapes may differ, so larger and smaller spreads are tried too.
- A city has the same landscape luck as a rural place, plus its city effect. City effects differ between cities by CITY_SD.
- Terra and Aqua share most of the landscape luck (correlation 0.9) and all of the city effect.
- Years differ by YEAR_SD, separately for each place and satellite.
- Places are independent of each other. Real neighbours are not, so real chances are less certain than these.
CITY_SD, YEAR_SD and the correlation are guesses. No real data supports them.
"""

from dataclasses import asdict
from multiprocessing import Pool

import numpy as np

from cityheat import settings as s
from cityheat.stats import Result, background_range, summarise
from cityheat.verdict import HELD, NOT_INTERPRETED, NOT_TESTED, SATELLITES, decide, judge_claims

SEPARATE_PLACES = (11, 47, 28, 68, 109, 74, 39, 38, 48, 109, 147, 55)  # docs/city_list.txt, without Lahore and cities with fewer than 10
RUNS = 1000
EFFECTS = (0.0, 0.5, 1.0, 1.5, 2.0, 3.0)
CITY_SD, YEAR_SD = 0.7, 0.4
SHARED = 0.9
WARM_NIGHT = 2.0  # average city effect at night in the cases for H2 and H3
NIGHT_SD, DAY_SD = 0.27, 1.65


def result(rng: np.random.Generator, level: float, year_sd: float) -> Result:
    """A result as the package makes it, from 7 made-up years around a level."""
    return summarise("made up", {y: np.full(s.MIN_DAYS, rng.normal(level, year_sd)) for y in s.YEARS})


def fake_study(rng, night: float, day: float, filter_effect: float, night_sd=NIGHT_SD, day_sd=DAY_SD,
               city_night_sd=CITY_SD, city_day_sd=CITY_SD, filter_sd=CITY_SD, year_sd=YEAR_SD) -> dict:
    cities = []
    for m in SEPARATE_PLACES:
        satellites: dict = {sat: {} for sat in SATELLITES}
        for time, mean, city_sd, place_sd in (("night", night, city_night_sd, night_sd), ("day", day, city_day_sd, day_sd)):
            effect, luck = rng.normal(mean, city_sd), rng.normal(0, place_sd, m + 1)
            strict = rng.normal(filter_effect, filter_sd)
            for sat in SATELLITES:
                levels = SHARED**0.5 * luck + (1 - SHARED) ** 0.5 * rng.normal(0, place_sd, m + 1)
                primary = result(rng, effect + levels[0], year_sd)
                # A place value is a mean over 7 years, so its yearly noise shrinks
                background = background_range(list(levels[1:] + rng.normal(0, year_sd / 7**0.5, m)), m)
                satellites[sat][time] = {
                    "verdict": decide(primary, background)[0],
                    "primary": {"value": primary.value},
                    "conventionally_clear": primary.clear,
                    "filter_effect": asdict(result(rng, strict, year_sd)),
                }
        cities.append({"city": {"seen": False}, "satellites": satellites})
    return judge_claims(cities)


def chances(job: tuple[str, float, dict]) -> str:
    """Percent of made-up studies in which a claim holds, and in which it is not tested or not interpreted."""
    claim, effect, options = job
    rng = np.random.default_rng(20261228)
    # H2 and H3 count only after the check at night, so for them the cities are warm at night.
    night = effect if claim in ("CHECK", "H1") else WARM_NIGHT
    states = [fake_study(rng, night, effect, effect, **options)[claim]["state"] for _ in range(RUNS)]
    other = [f"{state.lower()} {n}" for state in (NOT_TESTED, NOT_INTERPRETED) if (n := round(100 * states.count(state) / RUNS))]
    return f"{100 * states.count(HELD) / RUNS:.0f}" + (f" ({', '.join(other)})" if other else "")


def clear_without_a_city(place_sd: float, year_sd: float) -> float:
    """Percent of places without any city that the simple test across years calls clearly different."""
    rng = np.random.default_rng(20261229)
    return 100 * np.mean([result(rng, rng.normal(0, place_sd), year_sd).clear for _ in range(4000)])


ROWS = [
    ("CHECK", "main case", {}),
    ("CHECK", "rural spread 1.0 instead of 0.27", {"night_sd": 1.0}),
    ("H1", "main case", {}),
    ("H1", "rural spread 0.5 instead of 0.27", {"night_sd": 0.5}),
    ("H1", "rural spread 1.0", {"night_sd": 1.0}),
    ("H1", "cities differ by 1.2 instead of 0.7", {"city_night_sd": 1.2}),
    ("H2", "main case", {}),
    ("H2", "rural spread 1.0 instead of 1.65", {"day_sd": 1.0}),
    ("H2", "cities differ by 1.5 instead of 0.7", {"city_day_sd": 1.5}),
    ("H2", "cities differ by 2.5", {"city_day_sd": 2.5}),
    ("H2", "years differ by 1.0 instead of 0.4", {"year_sd": 1.0}),
    ("H3", "main case", {}),
    ("H3", "cities differ by 1.2 instead of 0.7", {"filter_sd": 1.2}),
    ("H3", "years differ by 1.0 instead of 0.4", {"year_sd": 1.0}),
]


def main() -> None:
    with Pool() as pool:
        cells = pool.map(chances, [(claim, e, options) for claim, _, options in ROWS for e in EFFECTS], chunksize=1)
    print("Output of: python scripts/claims_sensitivity.py   (made-up temperatures only)")
    print(f"Percent of {RUNS} made-up studies in which each claim holds. Chance alone moves a number by up to about 3.\n")
    print("| Claim | Assumption | " + " | ".join(f"{e:g} K" for e in EFFECTS) + " |")
    print("|---" * (len(EFFECTS) + 2) + "|")
    for i, (claim, name, _) in enumerate(ROWS):
        print(f"| {claim} | {name} | " + " | ".join(cells[i * len(EFFECTS): (i + 1) * len(EFFECTS)]) + " |")
    print("\nThe effect is the average city effect for the check and H1 (night) and H2 (day), and the average filter effect for H3.")
    print(f"In the cases for H2 and H3, cities are {WARM_NIGHT:g} K warmer at night, so that the check can pass. Their spread changes only by day (H2) or for the filter effect (H3).")
    print("Negative effects give the same chances for H2, because WARMER and COOLER count alike.")
    print("\nPlaces with no city that the simple test across years calls clearly different:\n")
    print("| Rural spread | Years differ by | Percent called clear |\n|---|---|---|")
    for place_sd, year_sd in ((DAY_SD, YEAR_SD), (DAY_SD, 1.0), (1.0, YEAR_SD), (NIGHT_SD, YEAR_SD)):
        print(f"| {place_sd} K | {year_sd} K | {clear_without_a_city(place_sd, year_sd):.0f} |")


if __name__ == "__main__":
    main()
