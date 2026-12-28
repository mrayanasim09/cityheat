"""The detection-limit script."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

spec = importlib.util.spec_from_file_location("detection_limit", Path(__file__).parents[1] / "scripts" / "detection_limit.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def test_no_effect_gives_the_false_alarm_rate_and_a_huge_one_is_always_found():
    limits, found = script.chances(1.0, 61, (0, 50), np.random.default_rng(1))
    assert found[0] == pytest.approx(0.025, abs=0.01) and found[1] == 1
    assert limits[1] == pytest.approx(2.0, abs=0.1)  # t(0.975, 60) x sqrt(1 + 1/61)
