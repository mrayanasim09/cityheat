"""Turn maps and satellite images into results."""

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import date

import numpy as np

from . import DataFault, __version__
from . import settings as s
from .grid import TILE_PIXELS, Grid
from .masks import Maps, Masks, build_masks, count_separate
from .settings import City
from .stats import Background, Result, background_range, cell_table, check_impossible, mean_if_covered, summarise, to_kelvin
from .verdict import SATELLITES, decide

TIMES = ("day", "night")
QC_MISSING = 255


@dataclass(frozen=True)
class Image:
    """One whole MODIS tile."""

    satellite: str
    time: str
    day: date
    tile: str
    raw: np.ndarray
    qc: np.ndarray


class Site:
    """A city with its areas, ready to read images."""

    def __init__(self, city: City, maps: Maps, grid: Grid):
        self.city = city
        self.masks: Masks = build_masks(maps, grid)
        self.pixels = grid.tile_pixels(self.masks.tile).ravel()
        # Areas with a problem get no cells, so all their values are missing.
        nothing = np.array([], int)
        groups = [(a.city, a.ring) if a.problem is None else (nothing, nothing) for a in self.masks.areas + self.masks.places]
        self.city_cells = cell_table([g[0] for g in groups], self.pixels.size)
        self.ring_cells = cell_table([g[1] for g in groups], self.pixels.size)
        self.series = {(sat, time): _Series(self) for sat in SATELLITES for time in TIMES}

    def cut_out(self, image: Image) -> tuple[np.ndarray, np.ndarray]:
        """Raw values and flags for each cell of the grid."""
        inside = self.pixels >= 0
        raw = np.where(inside, image.raw.ravel()[self.pixels], 0)
        qc = np.where(inside, image.qc.ravel()[self.pixels], QC_MISSING).astype(np.uint8)
        return raw, qc


class _Series:
    """Day values of one satellite at one time of day. Columns: areas, places, strict filter, filter effect."""

    def __init__(self, site: Site):
        self.site = site
        self.days: dict[date, np.ndarray] = {}
        self.strict_shares: list[float] = []
        self.impossible = 0
        self.valid = 0

    def add(self, image: Image) -> None:
        site = self.site
        raw, qc = site.cut_out(image)
        kelvin, dropped = to_kelvin(raw, qc)
        self.impossible += dropped
        self.valid += dropped + int(np.isfinite(kelvin).sum())
        values = mean_if_covered(site.city_cells, kelvin) - mean_if_covered(site.ring_cells, kelvin)
        strict, _ = to_kelvin(raw, qc, strict=True)
        strict_city = mean_if_covered(site.city_cells[:1], strict, s.MIN_STRICT_CITY_CELLS)
        strict_value = strict_city - mean_if_covered(site.ring_cells[:1], strict)
        self.days[image.day] = np.r_[values, strict_value, values[0] - strict_value]
        if np.isfinite(values[0]):
            self.strict_shares.append(float(np.isfinite(strict[site.masks.areas[0].city]).mean()))

    def _column(self, i: int, months: tuple[int, ...] = (5, 6)) -> dict[int, np.ndarray]:
        return {y: np.array([v[i] for d, v in self.days.items() if d.year == y and d.month in months]) for y in s.YEARS}

    def background(self) -> tuple[Background, int]:
        """The range, and how many places the simple test across years calls clearly different."""
        values, used, clear = [], [], 0
        for i, place in enumerate(self.site.masks.places, start=len(self.site.masks.areas)):
            result = summarise(f"place {place.label}", self._column(i))
            if result.value is not None:
                values.append(result.value)
                used.append(place)
                clear += result.clear
        return background_range(values, count_separate(used)), clear

    def report(self, name: str) -> dict:
        check_impossible(name, self.impossible, self.valid)
        primary, *others = [summarise(a.label, self._column(i), a.problem) for i, a in enumerate(self.site.masks.areas)]
        others += [summarise(f"{name} only", self._column(0, (month,)), primary.problem) for month, name in ((5, "May"), (6, "June"))]
        others.append(summarise("strict filter", self._column(-2), primary.problem))
        effect = summarise("filter effect", self._column(-1), primary.problem, may_be_equal=True)
        background, clear_places = self.background()
        verdict, reason = decide(primary, background)
        return {
            "verdict": verdict,
            "reason": reason,
            "primary": asdict(primary),
            "conventionally_clear": primary.clear,
            "background": asdict(background),
            "places_conventionally_clear": clear_places,
            "years_outside_background": _years_outside(primary, background),
            "sensitivity": [asdict(r) for r in others],
            "sign_changes": [r.label for r in others if r.value is not None and primary.value is not None and r.value * primary.value < 0],
            "filter_effect": asdict(effect),
            "strict_filter_keeps": float(np.median(self.strict_shares)) if self.strict_shares else None,
            "impossible_pixels_dropped": self.impossible,
            "missing_days": [d.isoformat() for y in s.YEARS for d in s.season_days(y) if d not in self.days],
        }


def _years_outside(primary: Result, background: Background) -> int | None:
    if background.low is None:
        return None
    return sum(not background.low <= v <= background.high for v in primary.years.values() if v is not None)


def describe_masks(masks: Masks) -> dict:
    return {
        "tile": masks.tile,
        "areas": [{"label": a.label, "city_cells": len(a.city), "countryside_cells": len(a.ring), "problem": a.problem} for a in masks.areas],
        "countryside_removed_by_height_pct": masks.height_removed_pct,
        "background_places": len(masks.places),
        "separate_places": count_separate(masks.places),
    }


def analyse(sites: list[Site], images: Iterable[Image]) -> list[dict]:
    """Read every image once and give the results of each city."""
    allowed = {d for y in s.YEARS for d in s.season_days(y)}
    for image in images:
        if s.is_seen(image.day):
            raise DataFault(f"{image.day} was seen before the rules were written and must not be used")
        if image.day not in allowed:
            raise DataFault(f"{image.day} is outside the period of the study")
        if image.raw.shape != (TILE_PIXELS, TILE_PIXELS) or image.qc.shape != image.raw.shape:
            raise DataFault(f"{image.satellite} {image.time} {image.day}: not a whole tile")
        for site in sites:
            if image.tile != site.masks.tile:
                raise DataFault(f"{site.city.name} is in tile {site.masks.tile}, but this image is {image.tile}")
            series = site.series[image.satellite, image.time]
            if image.day in series.days:
                raise DataFault(f"{image.satellite} {image.time} {image.day} was given twice")
            series.add(image)
    return [{
        "cityheat_version": __version__,
        "city": asdict(site.city),
        "years": [s.YEARS[0], s.YEARS[-1]],
        "masks": describe_masks(site.masks),
        "satellites": {sat: {time: site.series[sat, time].report(f"{site.city.name}, {sat}, {time}") for time in TIMES} for sat in SATELLITES},
    } for site in sites]
