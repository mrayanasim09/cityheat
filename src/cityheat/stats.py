"""From raw pixels to day, year and final values (DECISIONS.md sections 3 and 4)."""

from dataclasses import dataclass

import numpy as np
from scipy.stats import t as student_t

from . import DataFault
from . import settings as s

LST_SCALE = 0.02  # MOD11A1 user guide: stored number x 0.02 = kelvin, 0 = no data


def to_kelvin(raw: np.ndarray, qc: np.ndarray, strict: bool = False) -> tuple[np.ndarray, int]:
    """Kelvin with NaN for pixels that do not count, and how many impossible values were dropped."""
    good = (qc & 3) == 0 if strict else ((qc & 3) <= 1) & (((qc >> 6) & 3) <= 1)
    kelvin = np.where((raw > 0) & good, raw * LST_SCALE, np.nan)
    valid = np.isfinite(kelvin)
    impossible = valid & ((kelvin < s.KELVIN_RANGE[0]) | (kelvin > s.KELVIN_RANGE[1]))
    dropped = int(impossible.sum())
    if 100 * dropped > s.MAX_IMPOSSIBLE_PCT * valid.sum():
        raise DataFault(f"{dropped} of {valid.sum()} pixels are outside {s.KELVIN_RANGE} K. Is the scale factor right?")
    kelvin[impossible] = np.nan
    return kelvin, dropped


def mean_if_covered(values: np.ndarray) -> np.ndarray:
    """Mean along the last axis, or NaN where fewer than 80% of the cells are valid."""
    valid = np.isfinite(values)
    count = valid.sum(axis=-1)
    total = np.where(valid, values, 0).sum(axis=-1)
    enough = 100 * count >= s.MIN_VALID_PCT * values.shape[-1]
    return np.where(enough, total / np.maximum(count, 1), np.nan)


@dataclass(frozen=True)
class Result:
    """City minus countryside, in kelvin. value is None if there is not enough data."""

    label: str
    value: float | None
    low: float | None
    high: float | None
    years: dict[int, float | None]
    days: dict[int, int]
    problem: str | None = None

    @property
    def side(self) -> int:
        """1 clearly above zero, -1 clearly below, 0 neither."""
        if self.value is None:
            return 0
        return 1 if self.low > 0 else -1 if self.high < 0 else 0


def year_values(day_values: dict[int, list[float]]) -> tuple[dict[int, float | None], dict[int, int]]:
    """Median of the valid days of each year. A year with too few days is None."""
    years, days = {}, {}
    for year, values in day_values.items():
        valid = [v for v in values if np.isfinite(v)]
        days[year] = len(valid)
        years[year] = float(np.median(valid)) if len(valid) >= s.MIN_DAYS else None
    return years, days


def summarise(label: str, day_values: dict[int, list[float]], problem: str | None = None) -> Result:
    years, days = year_values(day_values)
    values = [v for v in years.values() if v is not None]
    if problem is None and len(values) < s.MIN_YEARS:
        problem = f"only {len(values)} usable years, need {s.MIN_YEARS}"
    if problem:
        return Result(label, None, None, None, years, days, problem)
    spread = float(np.std(values, ddof=1))
    if spread < 1e-9:
        raise DataFault(f"{label}: all {len(values)} years have the same value. This cannot be real data.")
    mean = float(np.mean(values))
    half = float(student_t.ppf(0.975, len(values) - 1)) * spread / len(values) ** 0.5
    return Result(label, mean, mean - half, mean + half, years, days)
