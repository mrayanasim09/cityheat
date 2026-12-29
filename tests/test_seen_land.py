"""The seen-land script."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from cityheat.masks import Area

spec = importlib.util.spec_from_file_location("seen_land", Path(__file__).parents[1] / "scripts" / "seen_land.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


@pytest.mark.parametrize("city, ring, touches", [([1], [2], False), ([5], [2], True), ([1], [2, 5], True)])
def test_a_place_counts_if_its_shape_or_countryside_was_seen(city, ring, touches):
    seen = np.arange(6) == 5
    assert script.touches(seen, Area("", np.array(city), np.array(ring))) == touches
