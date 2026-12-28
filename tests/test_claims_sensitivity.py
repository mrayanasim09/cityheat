"""The simulation must agree with cases whose answer is obvious."""

import importlib.util
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("claims_sensitivity", ROOT / "scripts" / "claims_sensitivity.py")
sim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sim)


def test_obvious_cases():
    rng = np.random.default_rng(1)
    huge = sim.fake_study(rng, night=50, day=50, filter_effect=50)
    none = sim.fake_study(rng, night=0, day=0, filter_effect=0, city_sd=0.01)
    assert [huge[h]["state"] for h in ("H1", "H2", "H3")] == ["HELD", "FAILED", "HELD"]
    assert none["H1"]["state"] == none["H3"]["state"] == "FAILED"


def test_place_counts_match_the_city_list():
    kept = [line for line in (ROOT / "docs" / "city_list.txt").read_text().splitlines() if line.startswith("KEEP")]
    counts = [int(line.split(", ")[-1].split()[0]) for line in kept]
    assert tuple(counts[1:7] + counts[8:]) == sim.SEPARATE_PLACES  # 0 is Lahore, 7 is Srinagar
