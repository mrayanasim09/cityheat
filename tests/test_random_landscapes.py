"""The random-landscape script."""

import importlib.util
from pathlib import Path

import numpy as np

import fake
from cityheat.masks import build_masks

spec = importlib.util.spec_from_file_location("random_landscapes", Path(__file__).parents[1] / "scripts" / "random_landscapes.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def test_about_one_in_twenty_on_even_ground():
    masks = build_masks(fake.maps(), fake.GRID)
    assert 1 <= script.false_alarms(masks, fake.N, 5, 200, np.random.default_rng(1)) <= 11
