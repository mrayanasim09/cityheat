"""The pilot script, with made-up temperatures."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

import fake
from cityheat import settings as s
from cityheat.masks import find_places

spec = importlib.util.spec_from_file_location("pilot", Path(__file__).parents[1] / "scripts" / "pilot.py")
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)

PLACES = find_places(fake.maps(), fake.CORE, fake.PIXELS >= 0)


def test_only_the_seen_days_are_used():
    assert len(pilot.DAYS) == 11 and all(s.is_seen(day) for day in pilot.DAYS)


def test_pixels_outside_the_square_are_dropped():
    raw, qc = np.full((4, 4), 15000, np.uint16), np.zeros((4, 4), np.uint8)
    raw, qc = pilot.only_square(raw, qc, np.array([5, 6, -1]))
    assert np.flatnonzero(raw).tolist() == [5, 6] and np.flatnonzero(qc == 0).tolist() == [5, 6]


def test_place_value_is_the_median_day_and_missing_without_data():
    ground = [np.full(fake.N**2, 300.0) for _ in range(3)]
    for kelvin, extra in zip(ground, (1, 2, 9)):
        kelvin[PLACES[0].city] += extra
        kelvin[PLACES[1].city] = np.nan
    values = pilot.place_values(ground, PLACES[:2])
    assert values[0] == pytest.approx(2) and np.isnan(values[1])


def test_false_alarms_finds_the_one_place_that_stands_out():
    values = np.random.default_rng(3).uniform(-0.1, 0.1, len(PLACES))
    assert pilot.false_alarms(PLACES, values, fake.N, np.zeros((len(PLACES), 2))) == (0, len(PLACES))
    values[len(PLACES) // 2] = 5
    assert pilot.false_alarms(PLACES, values, fake.N, np.zeros((len(PLACES), 2))) == (1, len(PLACES))


def test_shape_keeps_its_form_when_moved():
    moved = pilot.to_middle(np.pad(fake.CORE[90:111, 90:111], ((0, 40), (30, 10))), fake.N)
    assert moved.sum() == fake.CORE.sum() and moved[90:111, 90:111].sum() == fake.CORE.sum()
