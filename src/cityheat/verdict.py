"""One verdict for one satellite and one time of day (DECISIONS.md section 5)."""

from dataclasses import dataclass

from . import settings as s
from .stats import Result

INSUFFICIENT = "INSUFFICIENT DATA"
DEPENDS = "DEPENDS ON DEFINITION"
NO_DIFFERENCE = "NO CLEAR DIFFERENCE"
WITHIN_BACKGROUND = "WITHIN BACKGROUND"


@dataclass(frozen=True)
class Background:
    """Range of values found at rural places. low and high are None if no place could be used."""

    low: float | None
    high: float | None
    places: int
    separate: int


@dataclass(frozen=True)
class Verdict:
    text: str
    counted: int
    above: int  # results clearly above zero
    below: int
    reason: str


def decide(results: list[Result], background: Background) -> Verdict:
    """results[0] is the primary result."""
    primary = results[0]
    counted = [r for r in results if r.value is not None]
    n = len(counted)
    above = sum(r.side == 1 for r in counted)
    below = sum(r.side == -1 for r in counted)

    def verdict(text: str, reason: str) -> Verdict:
        return Verdict(text, n, above, below, reason)

    if primary.value is None:
        return verdict(INSUFFICIENT, f"primary result missing: {primary.problem}")
    if n < s.MIN_RESULTS:
        return verdict(INSUFFICIENT, f"only {n} of {len(results)} results count, need {s.MIN_RESULTS}")
    if 100 * above >= s.DEPENDS_PCT * n and 100 * below >= s.DEPENDS_PCT * n:
        return verdict(DEPENDS, f"{above} results clearly above zero, {below} clearly below")
    if primary.side == 0:
        return verdict(NO_DIFFERENCE, "the primary interval includes zero")
    if background.low is not None and background.low <= primary.value <= background.high:
        return verdict(WITHIN_BACKGROUND, "rural places without a city reach the same value")
    word = "WARMER" if primary.side == 1 else "COOLER"
    if (above if primary.side == 1 else below) < n:
        return verdict(f"MOSTLY {word}", "not every result agrees")
    if background.separate < s.MIN_SEPARATE_PLACES:
        return verdict(f"MOSTLY {word}", f"only {background.separate} separate background places, need {s.MIN_SEPARATE_PLACES}")
    return verdict(word, "every result agrees")
