"""Pixels, days, years and ranges, checked by hand."""

import numpy as np
import pytest
from scipy import ndimage

import fake
from cityheat import DataFault
from cityheat import settings as s
from cityheat.grid import Grid
from cityheat.masks import build_masks, count_separate
from cityheat.stats import background_range, cell_table, check_impossible, mean_if_covered, summarise, to_kelvin, year_values
from cityheat.verdict import NOT_DISTINGUISHABLE, decide


def _one(raw, qc=0, strict=False):
    return to_kelvin(np.array([raw], np.uint16), np.array([qc], np.uint8), strict)[0][0]


def test_scale_factor_against_a_known_pixel():
    """MOD11A1 user guide: 0.02 K per step. 14950 is 299 K, a normal night in Lahore."""
    assert _one(14950) == pytest.approx(299.0)


def test_05_fill_value_is_missing():
    assert np.isnan(_one(0))


@pytest.mark.parametrize("kelvin, counts", [(199, False), (201, True), (359, True), (361, False)])
def test_possible_temperatures(kelvin, counts):
    assert np.isfinite(_one(kelvin * 50)) == counts


@pytest.mark.parametrize("flag, counts, strict", [(0, True, True), (17, True, False), (81, True, False), (145, False, False),
                                                  (2, False, False), (3, False, False), (255, False, False)])
def test_quality_flags(flag, counts, strict):
    assert np.isfinite(_one(15000, flag)) == counts and np.isfinite(_one(15000, flag, strict=True)) == strict


def test_impossible_share_of_a_whole_series():
    check_impossible("x", 10, 1000)
    with pytest.raises(DataFault, match="scale factor"):
        check_impossible("x", 11, 1000)


def test_16_exactly_80_percent_counts_and_just_under_does_not():
    table = cell_table([np.arange(1000)], 1000)
    values = np.ones(1000)
    values[:200] = np.nan
    assert mean_if_covered(table, values)[0] == 1
    values[200] = np.nan
    assert np.isnan(mean_if_covered(table, values)[0])


def test_means_of_groups():
    table = cell_table([np.array([0, 1]), np.array([], int), np.array([1, 2, 3])], 4)
    means = mean_if_covered(table, np.array([1.0, 3.0, 5.0, 10.0]))
    assert means[0] == 2 and np.isnan(means[1]) and means[2] == 6


@pytest.mark.parametrize("days, counts", [(9, False), (10, True)])
def test_ten_days_make_a_year(days, counts):
    years, n = year_values({2016: [1.0] * days + [float("nan")] * 5})
    assert (years[2016] is not None) == counts and n[2016] == days


def test_33_one_extreme_night_barely_moves_the_year():
    nights = list(np.random.default_rng(1).normal(3, 0.4, 40))
    normal, extreme = (year_values({2016: x})[0][2016] for x in (nights, nights[:-1] + [30.0]))
    assert abs(extreme - normal) < 0.1


def _years(values):
    return {2016 + i: np.full(10, float(v)) for i, v in enumerate(values)}


def test_34_identical_years_stop():
    with pytest.raises(DataFault, match="same value"):
        summarise("x", _years([2] * 7))


def test_interval_by_hand():
    """Years 1, 1, 1, 1, 1, 1, 8: mean 2, sd 2.6458, t(0.975, 6) = 2.4469, so 2 +- 2.4469."""
    r = summarise("x", _years([1, 1, 1, 1, 1, 1, 8]))
    assert (r.value, r.low, r.high) == pytest.approx((2, -0.4469, 4.4469), abs=1e-3)
    assert not r.clear and summarise("x", _years([1, 2, 3, 4, 5, 6, 7])).clear and summarise("x", _years([-1, -2, -3, -4, -5, -6, -7])).clear


def test_background_range_by_hand():
    """Mean 1, sd 2, 10 separate places: t(0.975, 9) = 2.2622, so 1 +- 2.2622 x 2 x sqrt(1.1)."""
    values = [1 - 2 * 0.95**0.5, 1 + 2 * 0.95**0.5] * 10
    b = background_range(values, 10)
    assert (b.mean, b.sd) == pytest.approx((1, 2), abs=1e-9)
    assert (b.low, b.high) == pytest.approx((1 - 4.7452, 1 + 4.7452), abs=1e-3)
    assert (b.places, b.separate) == (20, 10)


def test_38_nine_separate_places_are_not_enough():
    assert background_range([0.0, 1.0] * 50, 9).low is None


@pytest.mark.parametrize("radius", [2, 10.5])
def test_40_false_alarms_are_about_5_percent_for_small_and_large_cities(radius):
    """On smooth random land without any city effect, the city's place is called different about once in 20."""
    n = s.GRID_CELLS
    masks = build_masks(fake.maps(radius, n), Grid(74.34, 31.55, n))
    areas = [masks.areas[0], *masks.places]
    city, ring = (cell_table([getattr(a, k) for a in areas], n * n) for k in ("city", "ring"))
    separate, rng, alarms, tries = count_separate(masks.places), np.random.default_rng(5), 0, 700
    for _ in range(tries):
        land = 300 + 40 * ndimage.gaussian_filter(rng.normal(0, 1, (n, n)).astype(np.float32), 7, truncate=3).ravel()
        values = mean_if_covered(city, land) - mean_if_covered(ring, land)
        primary = summarise("x", {y: np.full(10, values[0] + 0.01 * (y - 2019)) for y in s.YEARS})
        alarms += decide(primary, background_range(list(values[1:]), separate))[0] != NOT_DISTINGUISHABLE
    assert 0.03 <= alarms / tries <= 0.08, alarms / tries


def test_05_missing_value_with_a_good_flag_is_missing_not_impossible():
    """Counted as impossible, it could stop the whole run."""
    kelvin, dropped = to_kelvin(np.array([0, 15000], np.uint16), np.array([0, 0], np.uint8))
    assert np.isnan(kelvin[0]) and kelvin[1] == pytest.approx(300) and dropped == 0
