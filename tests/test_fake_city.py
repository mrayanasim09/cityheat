"""Whole path, from raw satellite numbers to verdict. Numbers in test names are the rows in docs/RARE_CASES.md."""

import dataclasses
from datetime import date

import numpy as np
import pytest

import fake
from cityheat import DataFault
from cityheat import settings as s
from cityheat.report import format_report
from cityheat.settings import City
from cityheat.stats import mean_if_covered, to_kelvin, year_values


@pytest.mark.parametrize("planted, verdict", [(2.0, "WARMER"), (-2.0, "COOLER")])
def test_31_and_19_planted_difference_comes_back_with_the_right_sign(planted, verdict):
    r = fake.terra_day(fake.run(difference=planted))
    assert r["results"][0]["value"] == pytest.approx(planted, abs=0.01)
    assert r["verdict"]["text"] == verdict
    assert r["verdict"]["counted"] == 13


def test_planted_zero_gives_zero():
    r = fake.terra_day(fake.run(difference=0.0))
    assert r["results"][0]["value"] == pytest.approx(0, abs=0.01)
    assert r["verdict"]["text"] == "NO CLEAR DIFFERENCE"


def test_05_fill_value_never_becomes_a_temperature():
    kelvin, dropped = to_kelvin(np.array([0, 15000], np.uint16), np.array([0, 0], np.uint8))
    assert np.isnan(kelvin[0]) and kelvin[1] == 300 and dropped == 0


def test_06_unscaled_numbers_stop_the_run():
    with pytest.raises(DataFault, match="scale"):
        to_kelvin(np.full(100, 50, np.uint16), np.zeros(100, np.uint8))  # 1 K


def test_scale_factor_against_a_known_pixel():
    """MOD11A1 user guide: 0.02 K per step. 14950 is 299 K, a normal night in Lahore."""
    assert to_kelvin(np.array([14950], np.uint16), np.array([0], np.uint8))[0][0] == pytest.approx(299.0)


def test_one_impossible_pixel_is_dropped_and_counted():
    raw = np.full(1000, 15000, np.uint16)
    raw[0] = 9000  # 180 K
    kelvin, dropped = to_kelvin(raw, np.zeros(1000, np.uint8))
    assert dropped == 1 and np.isnan(kelvin[0])


@pytest.mark.parametrize("flag, counts, strict", [(0, True, True), (17, True, False), (81, True, False), (145, False, False), (2, False, False), (3, False, False), (255, False, False)])
def test_quality_flags(flag, counts, strict):
    raw, qc = np.array([15000], np.uint16), np.array([flag], np.uint8)
    assert np.isfinite(to_kelvin(raw, qc)[0][0]) == counts
    assert np.isfinite(to_kelvin(raw, qc, strict=True)[0][0]) == strict


def test_04_missing_day_is_listed():
    gone = date(2016, 5, 3)
    kept = [i for i in fake.images() if i.day != gone]
    r = fake.terra_day(fake.analyse(fake.CITY, fake.maps(), fake.GRID, kept))
    assert gone.isoformat() in r["missing_days"] and "2016-05-04" not in r["missing_days"]
    assert r["results"][0]["days"][2016] == 11


def test_same_day_twice_stops():
    twice = [next(fake.images())] * 2
    with pytest.raises(DataFault, match="twice"):
        fake.analyse(fake.CITY, fake.maps(), fake.GRID, twice)


def test_12_seen_day_stops():
    city = City("Fake", 74.34, 31.55, 2020, 2020, ((date(2020, 5, 15), date(2020, 5, 25)),))
    assert date(2020, 5, 14) in city.days(2020) and date(2020, 5, 15) not in city.days(2020) and date(2020, 5, 26) in city.days(2020)
    image = dataclasses.replace(next(fake.images()), day=date(2020, 5, 25))
    with pytest.raises(DataFault, match="seen before"):
        fake.analyse(city, fake.maps(), fake.GRID, [image])


def test_day_outside_the_period_stops():
    image = dataclasses.replace(next(fake.images()), day=date(2016, 7, 1))
    with pytest.raises(DataFault, match="outside"):
        fake.analyse(fake.CITY, fake.maps(), fake.GRID, [image])


def _spoil(where, flag=fake.BAD):
    def change(image):
        qc = image.qc.copy()
        qc[where] = flag
        return dataclasses.replace(image, qc=qc)
    return change


def test_13_cloudy_season():
    r = fake.terra_day(fake.run(change=_spoil(slice(None))))
    assert r["verdict"]["text"] == "INSUFFICIENT DATA"
    assert all(x["value"] is None for x in r["results"])


def test_14_city_flagged_bad_countryside_clean():
    r = fake.terra_day(fake.run(change=_spoil(fake.CORE)))
    assert r["verdict"]["text"] == "INSUFFICIENT DATA"


def test_strict_filter_line_counts_city_cells():
    half = fake.CORE & (np.cumsum(fake.CORE).reshape(fake.CORE.shape) <= fake.CORE.sum() // 2)
    r = fake.terra_day(fake.run(change=_spoil(half, fake.ERROR_2K)))
    assert r["strict_filter_keeps"] == pytest.approx(0.5, abs=0.01)
    assert r["results"][0]["value"] == pytest.approx(2, abs=0.02)


def test_15_half_the_city_under_cloud_drops_that_day():
    left_half = fake.CORE & (fake.COLS < fake.N // 2)

    def change(image):
        if image.day.day != 1:
            return image
        warm = np.where(fake.FROM_MIDDLE < 3, image.raw + 500, image.raw).astype(np.uint16)
        return _spoil(left_half)(dataclasses.replace(image, raw=warm))

    r = fake.terra_day(fake.run(change=change))
    assert r["results"][0]["days"][2016] == 11
    assert r["results"][0]["value"] == pytest.approx(2, abs=0.01)


def test_16_exactly_80_percent_counts_and_just_under_does_not():
    values = np.ones(1000)
    values[:200] = np.nan
    assert mean_if_covered(values) == 1
    values[200] = np.nan
    assert np.isnan(mean_if_covered(values))


@pytest.mark.parametrize("years, enough", [(7, False), (8, True)])
def test_17_seven_years_are_not_enough(years, enough):
    city = City("Fake", 74.34, 31.55, 2016, 2016 + years - 1)
    r = fake.terra_day(fake.run(city=city))
    assert (r["verdict"]["text"] != "INSUFFICIENT DATA") == enough


@pytest.mark.parametrize("days, counts", [(9, False), (10, True)])
def test_ten_days_make_a_year(days, counts):
    years, n = year_values({2016: [1.0] * days + [float("nan")] * 5})
    assert (years[2016] is not None) == counts and n[2016] == days


def test_33_one_extreme_night_barely_moves_the_year():
    rng = np.random.default_rng(1)
    nights = list(rng.normal(3, 0.4, 40))
    normal = year_values({2016: nights})[0][2016]
    extreme = year_values({2016: nights[:-1] + [30.0]})[0][2016]
    assert abs(extreme - normal) < 0.1


def test_34_identical_years_stop():
    from cityheat.stats import summarise
    with pytest.raises(DataFault, match="same value"):
        summarise("x", {y: [2.0] * 12 for y in range(2016, 2027)})


def test_18_27_and_42_definition_without_cropland_is_missing_not_zero():
    land = dataclasses.replace(fake.maps(), crop=np.zeros((fake.N, fake.N)))
    results = fake.run(land=land)
    r = fake.terra_day(results)
    crop = [x for x in r["results"] if "cropland" in x["label"]]
    assert len(crop) == 3 and all(x["value"] is None for x in crop)
    assert r["verdict"]["text"] == "WARMER" and r["verdict"]["counted"] == 10
    lines = [x for x in format_report(results).splitlines() if x.startswith("  city >=50% built, cropland")]
    assert "missing" in lines[0] and "0.00" not in lines[0]


def test_09_one_satellite_ends_the_other_is_still_reported():
    def ended(image):
        return image.satellite == "Terra" and image.day.year >= 2021

    kept = [i for i in fake.images(series=(("Terra", "day"), ("Aqua", "day"))) if not ended(i)]
    r = fake.analyse(fake.CITY, fake.maps(), fake.GRID, kept)["satellites"]
    assert r["Terra"]["day"]["verdict"]["text"] == "INSUFFICIENT DATA"
    assert "2021-05-01" in r["Terra"]["day"]["missing_days"]
    assert r["Aqua"]["day"]["verdict"]["text"] == "WARMER"


def test_37_satellites_that_disagree_get_two_verdicts():
    kept = list(fake.images(2.0, series=(("Terra", "night"),))) + list(fake.images(-2.0, series=(("Aqua", "night"),)))
    r = fake.analyse(fake.CITY, fake.maps(), fake.GRID, kept)["satellites"]
    assert r["Terra"]["night"]["verdict"]["text"] == "WARMER"
    assert r["Aqua"]["night"]["verdict"]["text"] == "COOLER"


def test_44_two_runs_give_the_same_numbers():
    assert fake.run() == fake.run()


def test_23_small_city_is_insufficient_data():
    r = fake.terra_day(fake.run(land=fake.maps(radius=1)))
    assert r["verdict"]["text"] == "INSUFFICIENT DATA"
    assert f"need {s.MIN_CITY_CELLS}" in r["verdict"]["reason"]


def test_claims():
    lahore = City("Lahore", 74.34, 31.55, 2016, 2023)
    east = fake.COLS > fake.N // 2 + 8

    def warm_east(image):
        if image.time == "night":
            return image
        return dataclasses.replace(image, raw=np.where(east, image.raw + 200, image.raw).astype(np.uint16))

    held = fake.analyse(lahore, fake.maps(), fake.GRID, fake.images(city=lahore, series=fake.ALL, change=warm_east))
    assert held["claims"] == {"C1": "HELD", "C2": "HELD"}
    failed = fake.analyse(lahore, fake.maps(), fake.GRID, fake.images(-2.0, city=lahore, series=fake.ALL))
    assert failed["claims"] == {"C1": "FAILED", "C2": "FAILED"}
    # Terra shows the pattern, Aqua has no data
    one = fake.analyse(lahore, fake.maps(), fake.GRID, fake.images(city=lahore, series=(("Terra", "day"),), change=warm_east))
    assert one["claims"]["C1"] == "NOT TESTED"
