"""From raw pixels to day, year and final values (DECISIONS.md sections 3 to 5)."""

from dataclasses import dataclass

import numpy as np
from scipy.sparse import csr_matrix
from scipy.stats import t as student_t

from . import DataFault
from . import settings as s

LST_SCALE = 0.02  # MOD11A1 user guide: stored number x 0.02 = kelvin, 0 = no data


def to_kelvin(raw: np.ndarray, qc: np.ndarray, strict: bool = False) -> tuple[np.ndarray, int]:
    """Kelvin with NaN for pixels that do not count, and how many impossible values were dropped."""
    good = (qc & 3) == 0 if strict else ((qc & 3) <= 1) & (((qc >> 6) & 3) <= 1)
    kelvin = np.where((raw > 0) & good, raw * LST_SCALE, np.nan)
    impossible = (kelvin < s.KELVIN_RANGE[0]) | (kelvin > s.KELVIN_RANGE[1])
    kelvin[impossible] = np.nan
    return kelvin, int(impossible.sum())


def check_impossible(name: str, dropped: int, valid: int) -> None:
    if 100 * dropped > s.MAX_IMPOSSIBLE_PCT * valid:
        raise DataFault(f"{name}: {dropped} of {valid} pixels are outside {s.KELVIN_RANGE} K. Is the scale factor right?")


def cell_table(groups: list[np.ndarray], n_cells: int) -> csr_matrix:
    """One row for each group of cells, with a 1 for each of its cells. Rows times pixels gives sums."""
    ends = np.cumsum([0] + [len(g) for g in groups])
    cells = np.concatenate(groups) if groups else np.array([], int)
    return csr_matrix((np.ones(len(cells), np.float32), cells, ends), shape=(len(groups), n_cells))


def mean_if_covered(table: csr_matrix, kelvin: np.ndarray, min_cells: int | None = None) -> np.ndarray:
    """Mean of each group. NaN where fewer than 80% of its cells (or fewer than min_cells) are valid."""
    valid = np.isfinite(kelvin)
    count = table @ valid.astype(float)
    total = table @ np.where(valid, kelvin, 0)
    size = np.diff(table.indptr)
    enough = count >= min_cells if min_cells else (100 * count >= s.MIN_VALID_PCT * size) & (size > 0)
    return np.where(enough, total / np.maximum(count, 1), np.nan)


@dataclass(frozen=True)
class Result:
    """City minus countryside, in kelvin. value is None if there is not enough data."""

    label: str
    value: float | None
    low: float | None  # 95% interval across years
    high: float | None
    years: dict[int, float | None]
    days: dict[int, int]
    problem: str | None = None

    @property
    def clear(self) -> bool:
        """The conventional test: the interval across years does not include zero."""
        return self.value is not None and (self.low > 0 or self.high < 0)


def year_values(day_values: dict[int, np.ndarray]) -> tuple[dict[int, float | None], dict[int, int]]:
    """Median of the valid days of each year. A year with too few days is None."""
    years, days = {}, {}
    for year, values in day_values.items():
        valid = np.asarray(values, float)
        valid = valid[np.isfinite(valid)]
        days[year] = len(valid)
        years[year] = float(np.median(valid)) if len(valid) >= s.MIN_DAYS else None
    return years, days


def summarise(label: str, day_values: dict[int, np.ndarray], problem: str | None = None, may_be_equal: bool = False) -> Result:
    years, days = year_values(day_values)
    values = [v for v in years.values() if v is not None]
    if problem is None and len(values) < s.MIN_YEARS:
        problem = f"only {len(values)} usable years, need {s.MIN_YEARS}"
    if problem:
        return Result(label, None, None, None, years, days, problem)
    spread = float(np.std(values, ddof=1))
    if spread < 1e-9 and not may_be_equal:
        raise DataFault(f"{label}: all {len(values)} years have the same value. This cannot be real data.")
    mean = float(np.mean(values))
    half = float(student_t.ppf(0.975, len(values) - 1)) * spread / len(values) ** 0.5
    return Result(label, mean, mean - half, mean + half, years, days)


@dataclass(frozen=True)
class Background:
    """Values at rural places. low and high are None if there are too few separate places."""

    places: int
    separate: int
    mean: float | None = None
    sd: float | None = None
    low: float | None = None
    high: float | None = None


def background_range(values: list[float], separate: int) -> Background:
    """The range that holds one more ordinary place 95% of the time."""
    if separate < s.MIN_SEPARATE_PLACES:
        return Background(len(values), separate)
    mean, sd = float(np.mean(values)), float(np.std(values, ddof=1))
    half = float(student_t.ppf(0.975, separate - 1)) * sd * (1 + 1 / separate) ** 0.5
    return Background(len(values), separate, mean, sd, mean - half, mean + half)
