"""Turn maps and satellite images into results for one city."""

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import date

import numpy as np

from . import DataFault, __version__
from . import settings as s
from .grid import Grid
from .masks import Maps, Masks, build_masks, count_separate
from .settings import City
from .stats import Result, mean_if_covered, summarise, to_kelvin
from .verdict import Background, Verdict, decide

SATELLITES = ("Terra", "Aqua")
TIMES = ("day", "night")


@dataclass(frozen=True)
class Image:
    satellite: str
    time: str
    day: date
    raw: np.ndarray
    qc: np.ndarray


class _Series:
    """Day values of one satellite at one time of day."""

    def __init__(self, city: City, masks: Masks):
        self.masks = masks
        self.values = [{y: [] for y in city.years} for _ in masks.definitions]
        self.places = {y: [] for y in city.years}
        self.strict_shares: list[float] = []
        self.impossible = 0
        self.seen: set[date] = set()

    def add(self, image: Image) -> None:
        kelvin, dropped = to_kelvin(image.raw, image.qc)
        self.impossible += dropped
        self.seen.add(image.day)
        year = image.day.year
        for definition, values in zip(self.masks.definitions, self.values):
            if definition.problem is None:
                values[year].append(float(mean_if_covered(kelvin[definition.city]) - mean_if_covered(kelvin[definition.ring])))
        primary = self.masks.definitions[0]
        if primary.problem is None:
            ring = mean_if_covered(kelvin[primary.ring])
            self.places[year].append(mean_if_covered(kelvin.ravel()[self.masks.places]) - ring)
            if np.isfinite(self.values[0][year][-1]):
                strict, _ = to_kelvin(image.raw, image.qc, strict=True)
                self.strict_shares.append(float(np.isfinite(strict[primary.city]).mean()))

    def results(self) -> list[Result]:
        return [summarise(d.label, v, d.problem) for d, v in zip(self.masks.definitions, self.values)]

    def background(self) -> Background:
        by_year = {y: np.array(v) for y, v in self.places.items()}
        values, used = [], []
        for i, place in enumerate(self.masks.places):
            result = summarise("place", {y: list(v[:, i]) if len(v) else [] for y, v in by_year.items()})
            if result.value is not None:
                values.append(result.value)
                used.append(place)
        if not values:
            return Background(None, None, 0, 0)
        return Background(min(values), max(values), len(values), count_separate(np.array(used)))


def _missing_days(city: City, seen: set[date]) -> list[str]:
    return [d.isoformat() for y in city.years for d in city.days(y) if d not in seen]


def _claim_1(results: dict[str, dict]) -> str:
    """By day, the sign differs between directions in at least 8 years, on both satellites."""
    states = []
    for satellite in SATELLITES:
        directions = results[satellite]["day"]["results"][-4:]
        differs = tested = 0
        for year in directions[0]["years"]:
            values = [d["years"][year] for d in directions if d["years"][year] is not None]
            tested += len(values) >= 2
            differs += any(v > 0 for v in values) and any(v < 0 for v in values)
        states.append("NOT TESTED" if tested < s.MIN_YEARS else "HELD" if differs >= s.MIN_YEARS else "FAILED")
    return next((x for x in ("FAILED", "NOT TESTED") if x in states), "HELD")


def _claim_2(results: dict[str, dict]) -> str:
    """By night, WARMER on both satellites."""
    return "HELD" if all(results[x]["night"]["verdict"]["text"] == "WARMER" for x in SATELLITES) else "FAILED"


def describe_masks(masks: Masks) -> dict:
    return {
        "definitions": [{"label": d.label, "city_cells": None if d.city is None else int(d.city.sum()),
                         "countryside_cells": None if d.ring is None else int(d.ring.sum()), "problem": d.problem}
                        for d in masks.definitions],
        "countryside_removed_by_height_pct": masks.height_removed_pct,
        "background_places": len(masks.places),
    }


def analyse(city: City, maps: Maps, grid: Grid, images: Iterable[Image]) -> dict:
    masks = build_masks(maps, grid)
    series = {(sat, time): _Series(city, masks) for sat in SATELLITES for time in TIMES}
    allowed = {d for y in city.years for d in city.days(y)}
    for image in images:
        if city.is_excluded(image.day):
            raise DataFault(f"{image.day} was seen before the rules were written and must not be used")
        if image.day not in allowed:
            raise DataFault(f"{image.day} is outside the period of {city.name}")
        one = series[image.satellite, image.time]
        if image.day in one.seen:
            raise DataFault(f"{image.satellite} {image.time} {image.day} was given twice")
        one.add(image)

    results: dict[str, dict] = {sat: {} for sat in SATELLITES}
    for (sat, time), one in series.items():
        found = one.results()
        background = one.background()
        verdict: Verdict = decide(found, background)
        results[sat][time] = {
            "verdict": asdict(verdict),
            "results": [asdict(r) for r in found],
            "background": asdict(background),
            "strict_filter_keeps": float(np.median(one.strict_shares)) if one.strict_shares else None,
            "impossible_pixels_dropped": one.impossible,
            "missing_days": _missing_days(city, one.seen),
        }
    return {
        "cityheat_version": __version__,
        "city": {"name": city.name, "lon": city.lon, "lat": city.lat, "years": [city.first_year, city.last_year],
                 "excluded": [[a.isoformat(), b.isoformat()] for a, b in city.excluded]},
        "masks": describe_masks(masks),
        "satellites": results,
        "claims": {"C1": _claim_1(results), "C2": _claim_2(results)} if city.name == "Lahore" else None,
    }
