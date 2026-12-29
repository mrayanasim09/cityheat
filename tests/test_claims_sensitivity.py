"""The simulation must agree with cases whose answer is obvious."""

import importlib.util
from pathlib import Path

import numpy as np

from cityheat import settings as s

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("claims_sensitivity", ROOT / "scripts" / "claims_sensitivity.py")
sim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sim)


def test_a_larger_spread_by_day_leaves_the_check_at_night_alone():
    rng = np.random.default_rng(2)
    studies = [sim.fake_study(rng, night=2, day=0, filter_effect=0, city_day_sd=50) for _ in range(10)]
    assert all(study["CHECK"]["state"] == "HELD" and study["H2"]["state"] == "FAILED" for study in studies)


def test_obvious_cases():
    same = {"city_night_sd": 0.01, "city_day_sd": 0.01, "filter_sd": 0.01}
    rng = np.random.default_rng(1)
    huge = sim.fake_study(rng, night=50, day=50, filter_effect=50)
    none = sim.fake_study(rng, night=0, day=0, filter_effect=0, **same)
    night_only = sim.fake_study(rng, night=50, day=0, filter_effect=0, **same)
    assert [huge[h]["state"] for h in ("CHECK", "H1", "H2", "H3")] == ["HELD", "HELD", "FAILED", "HELD"]
    assert [none[h]["state"] for h in ("CHECK", "H1", "H2", "H3")] == ["FAILED", "FAILED", "NOT INTERPRETED", "NOT INTERPRETED"]
    assert night_only["CHECK"]["state"] == "HELD" and night_only["H3"]["state"] == "FAILED"


def test_place_counts_match_the_city_list():
    kept = [line for line in (ROOT / "docs" / "city_list.txt").read_text().splitlines() if line.startswith("KEEP")]
    counts = [int(line.split(", ")[-1].split()[0]) for line in kept]
    assert tuple(c for c in counts[1:] if c >= s.MIN_SEPARATE_PLACES) == sim.SEPARATE_PLACES  # 0 is Lahore
