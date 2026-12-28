"""One verdict for each satellite and time of day (section 5), and the check and three claims (sections 6 and 7)."""

from . import settings as s
from .stats import Background, Result

INSUFFICIENT = "INSUFFICIENT DATA"
NOT_DISTINGUISHABLE = "NOT DISTINGUISHABLE"
WARMER = "WARMER"
COOLER = "COOLER"
HELD, FAILED, NOT_TESTED, NOT_INTERPRETED = "HELD", "FAILED", "NOT TESTED", "NOT INTERPRETED"
SATELLITES = ("Terra", "Aqua")


def decide(primary: Result, background: Background) -> tuple[str, str]:
    """The verdict and its reason."""
    if primary.value is None:
        return INSUFFICIENT, primary.problem
    if background.low is None:
        return INSUFFICIENT, f"only {background.separate} separate background places, need {s.MIN_SEPARATE_PLACES}"
    if primary.value > background.high:
        return WARMER, "more than ordinary countryside shows"
    if primary.value < background.low:
        return COOLER, "less than ordinary countryside shows"
    return NOT_DISTINGUISHABLE, "ordinary countryside shows differences this large"


def _worst(states: list[str]) -> str:
    return next((x for x in (FAILED, NOT_TESTED) if x in states), HELD)


def _enough(part: int, whole: int, min_pct: int) -> str:
    return HELD if 100 * part >= min_pct * whole else FAILED


def _usable(cities: list[dict], time: str) -> list[dict]:
    """Per-satellite results of the cities that were not seen before and have a verdict on both satellites."""
    pairs = [{sat: c["satellites"][sat][time] for sat in SATELLITES} for c in cities if not c["city"]["seen"]]
    return [p for p in pairs if all(r["verdict"] != INSUFFICIENT for r in p.values())]


def count_by_land(cities: list[dict]) -> dict:
    """The counts behind the claims, apart for cities whose land was and was not seen in the pilot. For information only."""
    groups = {"land seen in the pilot": True, "land never seen": False}
    return {name: {k: _without_state(v) for k, v in judge_claims([c for c in cities if c["city"]["land_seen"] == seen]).items()}
            for name, seen in groups.items()}


def _without_state(claim: dict) -> dict:
    return {k: _without_state(v) if isinstance(v, dict) else v for k, v in claim.items() if k != "state"}


def judge_claims(cities: list[dict]) -> dict:
    night, day = _usable(cities, "night"), _usable(cities, "day")

    positive = sum(all(r["primary"]["value"] > 0 for r in p.values()) for p in night)
    check = {"cities": len(night), "above_0_on_both": positive,
             "state": _enough(positive, len(night), s.CHECK_MIN_PCT) if len(night) >= s.MIN_CITIES else NOT_TESTED}

    warm = sum(all(r["verdict"] == WARMER for r in p.values()) for p in night)
    h1 = {"cities": len(night), "warmer_on_both": warm,
          "state": _enough(warm, len(night), s.H1_MIN_PCT) if len(night) >= s.MIN_CITIES else NOT_TESTED}

    h2: dict = {}
    for sat in SATELLITES:
        clear = [p[sat] for p in day if p[sat]["conventionally_clear"]]
        same = sum(r["verdict"] == NOT_DISTINGUISHABLE for r in clear)
        h2[sat] = {"cities": len(day), "conventionally_clear": len(clear), "of_these_not_distinguishable": same,
                   "state": _enough(same, len(clear), s.H2_MIN_PCT) if len(clear) >= s.MIN_CLEAR_CITIES else NOT_TESTED}
    h2["state"] = _worst([h2[sat]["state"] for sat in SATELLITES])

    effects = [[p[sat]["filter_effect"]["value"] for sat in SATELLITES] for p in night]
    effects = [e for e in effects if None not in e]
    large = sum(min(e) >= s.H3_MIN_KELVIN for e in effects)
    h3 = {"cities": len(effects), "effect_of_1_K_on_both": large,
          "state": _enough(large, len(effects), s.H3_MIN_PCT) if len(effects) >= s.MIN_CITIES else NOT_TESTED}
    if check["state"] != HELD:
        for claim in (h2, *(h2[sat] for sat in SATELLITES), h3):
            claim["state"] = NOT_INTERPRETED
    return {"CHECK": check, "H1": h1, "H2": h2, "H3": h3}
