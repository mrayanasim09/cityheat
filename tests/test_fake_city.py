"""Whole analysis on a fake city with a known answer."""

import dataclasses
import json
from datetime import date

import numpy as np
import pytest

import fake
from cityheat import DataFault
from cityheat import settings as s
from cityheat.analysis import Site, analyse


@pytest.mark.parametrize("planted, verdict", [(2.0, "WARMER"), (-2.0, "COOLER"), (0.0, "NOT DISTINGUISHABLE")])
def test_19_31_and_32_planted_difference(planted, verdict):
    r = fake.terra_day(fake.run(difference=planted))
    assert r["primary"]["value"] == pytest.approx(planted, abs=0.02)
    assert r["verdict"] == verdict
    assert r["background"]["low"] < 0 < r["background"]["high"] and r["background"]["separate"] >= 10


def test_19_swapped_city_and_countryside_flips_the_sign():
    site = Site(fake.CITY, fake.maps(), fake.GRID)
    site.city_cells, site.ring_cells = site.ring_cells, site.city_cells
    assert fake.terra_day(analyse([site], fake.images())[0])["primary"]["value"] == pytest.approx(-2, abs=0.02)


def test_35_countryside_as_uneven_as_the_city_is_not_distinguishable():
    """The city is 2 K warmer in every year, but ordinary places differ just as much. The simple test calls this clear."""
    from scipy import ndimage
    rough = ndimage.gaussian_filter(np.random.default_rng(4).normal(0, 1, (fake.N, fake.N)), 6)
    r = fake.terra_day(fake.run(field=rough / rough.std() * 2.5 * (fake.FROM_MIDDLE > 45)))
    assert r["primary"]["value"] == pytest.approx(2, abs=0.05)
    assert r["conventionally_clear"] and r["verdict"] == "NOT DISTINGUISHABLE"
    assert r["years_outside_background"] == 0
    assert r["places_conventionally_clear"] > 0.5 * r["background"]["places"]


def test_39_gradient_across_the_region_does_not_widen_the_range():
    """Each place is compared with its own countryside, so a steady north-south slope cancels."""
    slope = (fake.ROWS - fake.N / 2) * 0.05  # 10 K across the grid
    flat, tilted = fake.terra_day(fake.run()), fake.terra_day(fake.run(field=slope))
    width = [r["background"]["high"] - r["background"]["low"] for r in (flat, tilted)]
    assert width[1] < 0.8 and tilted["verdict"] == "WARMER"
    assert fake.CORE.sum() and abs(tilted["background"]["mean"]) < 0.1


def test_the_city_is_never_one_of_its_own_background_places():
    """A city 20 K warmer than everything else would stretch the range at once."""
    b = fake.terra_day(fake.run(difference=20.0))["background"]
    assert b["sd"] < 0.2 and abs(b["mean"]) < 0.1


def test_even_countryside_has_few_places_called_clear():
    r = fake.terra_day(fake.run())
    assert 0 <= r["places_conventionally_clear"] < 0.2 * r["background"]["places"]


def test_may_and_june_are_also_given_apart():
    """The fake images are all from May."""
    only = {x["label"]: x for x in fake.terra_day(fake.run())["sensitivity"]}
    assert only["May only"]["value"] == pytest.approx(2, abs=0.02) and sum(only["May only"]["days"].values()) == 12 * 7
    assert only["June only"]["value"] is None and sum(only["June only"]["days"].values()) == 0


def test_years_outside_the_background_are_counted():
    assert fake.terra_day(fake.run())["years_outside_background"] == 7


def test_36_sign_change_is_named_and_does_not_change_the_verdict():
    north = (fake.ROWS < fake.N // 2 - 8) & (abs(fake.COLS - fake.N // 2) < 40) & (fake.FROM_MIDDLE < 45)

    def hot_north(kelvin, qc, day):
        kelvin[north] += 4

    r = fake.terra_day(fake.run(change=hot_north))
    assert "countryside north" in r["sign_changes"] and "countryside south" not in r["sign_changes"]
    assert r["primary"]["value"] > 0 and r["verdict"] in ("WARMER", "NOT DISTINGUISHABLE")


def test_04_missing_day_is_listed():
    gone = date(2016, 5, 3)
    r = fake.terra_day(analyse([Site(fake.CITY, fake.maps(), fake.GRID)], [i for i in fake.images() if i.day != gone])[0])
    assert gone.isoformat() in r["missing_days"] and "2016-05-04" not in r["missing_days"]
    assert r["primary"]["days"][2016] == 11


def _analyse(images):
    return analyse([Site(fake.CITY, fake.maps(), fake.GRID)], images)


def test_03_same_day_twice_stops():
    with pytest.raises(DataFault, match="twice"):
        _analyse([next(fake.images())] * 2)


@pytest.mark.parametrize("day", [date(2020, 5, 15), date(2020, 5, 25)])
def test_12_seen_day_stops(day):
    with pytest.raises(DataFault, match="seen before"):
        _analyse([dataclasses.replace(next(fake.images()), day=day)])


@pytest.mark.parametrize("day", [date(2016, 7, 1), date(2016, 4, 30), date(2015, 5, 1), date(2023, 5, 1)])
def test_day_outside_the_period_stops(day):
    with pytest.raises(DataFault, match="outside"):
        _analyse([dataclasses.replace(next(fake.images()), day=day)])


def test_image_of_another_tile_stops():
    with pytest.raises(DataFault, match="h24v05, but this image is h25v05"):
        _analyse([dataclasses.replace(next(fake.images()), tile="h25v05")])


def test_part_of_a_tile_stops():
    image = next(fake.images())
    with pytest.raises(DataFault, match="not a whole tile"):
        _analyse([dataclasses.replace(image, raw=image.raw[:600])])


def _spoil(where, flag=fake.BAD):
    def change(kelvin, qc, day):
        qc[where] = flag
    return change


def test_13_cloudy_season():
    r = fake.terra_day(fake.run(change=_spoil(slice(None))))
    assert r["verdict"] == "INSUFFICIENT DATA" and r["primary"]["value"] is None
    assert all(x["value"] is None for x in r["sensitivity"])


def test_14_city_flagged_bad_countryside_clean():
    assert fake.terra_day(fake.run(change=_spoil(fake.CORE)))["verdict"] == "INSUFFICIENT DATA"


def test_strict_filter_and_its_effect():
    """Half of the city has the 2 K flag and is 3 K hotter. The usual filter drops that half."""
    half = fake.CORE & (np.cumsum(fake.CORE).reshape(fake.CORE.shape) <= fake.CORE.sum() // 2)

    def change(kelvin, qc, day):
        kelvin[half] += 3
        qc[half] = fake.ERROR_2K

    r = fake.terra_day(fake.run(change=change))
    strict = r["sensitivity"][-1]
    assert r["strict_filter_keeps"] == pytest.approx(0.5, abs=0.01)
    assert strict["label"] == "strict filter" and strict["value"] == pytest.approx(2, abs=0.03)
    assert r["primary"]["value"] == pytest.approx(3.5, abs=0.03)
    assert r["filter_effect"]["value"] == pytest.approx(1.5, abs=0.03)


@pytest.mark.parametrize("left, counts", [(9, False), (10, True)])
def test_strict_filter_needs_ten_city_cells(left, counts):
    flagged = fake.CORE.copy()
    flagged.ravel()[np.flatnonzero(fake.CORE)[:left]] = False
    r = fake.terra_day(fake.run(change=_spoil(flagged, fake.ERROR_2K)))
    assert (r["sensitivity"][-1]["value"] is not None) == counts
    assert (r["filter_effect"]["value"] is not None) == counts and r["primary"]["value"] is not None


def test_15_half_the_city_under_cloud_drops_that_day():
    left_half = fake.CORE & (fake.COLS < fake.N // 2)

    def change(kelvin, qc, day):
        if day.day == 1:
            kelvin[fake.FROM_MIDDLE < 3] += 10
            qc[left_half] = fake.BAD

    r = fake.terra_day(fake.run(change=change))
    assert r["primary"]["days"][2016] == 11 and r["primary"]["value"] == pytest.approx(2, abs=0.02)


def test_15_half_the_countryside_under_cloud_drops_that_day():
    def change(kelvin, qc, day):
        if day.day == 1:
            qc[(fake.FROM_MIDDLE > 10) & (fake.COLS < fake.N // 2)] = fake.BAD

    assert fake.terra_day(fake.run(change=change))["primary"]["days"][2016] == 11


@pytest.mark.parametrize("years, enough", [(range(2016, 2021), False), (range(2016, 2022), True)])
def test_17_five_years_are_not_enough(years, enough):
    assert (fake.terra_day(fake.run(years=years))["verdict"] != "INSUFFICIENT DATA") == enough


def test_18_27_and_42_no_cropland_is_missing_not_zero():
    from cityheat.report import format_city
    result = fake.run(land=dataclasses.replace(fake.maps(), crop=np.zeros((fake.N, fake.N))))
    r = fake.terra_day(result)
    crop = next(x for x in r["sensitivity"] if x["label"] == "countryside cropland")
    assert crop["value"] is None and r["verdict"] == "WARMER"
    lines = [x for x in format_city(result).splitlines() if x.startswith("    countryside cropland")]
    assert "missing" in lines[0] and "0.00" not in lines[0]


def test_one_impossible_pixel_is_dropped_and_counted():
    def change(kelvin, qc, day):
        if day == date(2016, 5, 1):
            kelvin[100, 60] = 190

    r = fake.terra_day(fake.run(change=change))
    assert r["impossible_pixels_dropped"] == 1 and r["verdict"] == "WARMER"


def test_one_bad_pixel_on_a_cloudy_day_does_not_stop_the_run():
    def change(kelvin, qc, day):
        if day == date(2016, 5, 1):
            qc[:] = fake.BAD
            qc[0, :40] = fake.GOOD
            kelvin[0, :2] = 190

    assert fake.terra_day(fake.run(change=change))["verdict"] == "WARMER"


def test_06_skipped_scale_factor_stops(monkeypatch):
    monkeypatch.setattr("cityheat.stats.LST_SCALE", 1)
    with pytest.raises(DataFault, match="scale factor"):
        fake.run()


def test_09_one_satellite_ends_the_other_is_still_reported():
    def ended(image):
        return image.satellite == "Terra" and image.day.year >= 2019

    r = _analyse(i for i in fake.images(series=(("Terra", "day"), ("Aqua", "day"))) if not ended(i))[0]["satellites"]
    assert r["Terra"]["day"]["verdict"] == "INSUFFICIENT DATA" and "2019-05-01" in r["Terra"]["day"]["missing_days"]
    assert r["Aqua"]["day"]["verdict"] == "WARMER"


def test_37_satellites_that_disagree_get_two_verdicts():
    both = list(fake.images(2.0, series=(("Terra", "night"),))) + list(fake.images(-2.0, series=(("Aqua", "night"),)))
    r = _analyse(both)[0]["satellites"]
    assert (r["Terra"]["night"]["verdict"], r["Aqua"]["night"]["verdict"]) == ("WARMER", "COOLER")


def test_44_two_runs_give_the_same_numbers():
    assert json.dumps(fake.run()) == json.dumps(fake.run())


def test_two_cities_in_one_run_give_the_same_as_alone():
    two = analyse([Site(fake.CITY, fake.maps(), fake.GRID), Site(fake.CITY, fake.maps(7), fake.GRID)], fake.images())
    assert json.dumps(two[0]) == json.dumps(fake.run())
    assert fake.terra_day(two[1])["primary"]["value"] != fake.terra_day(two[0])["primary"]["value"]


def test_23_small_city_is_insufficient_data():
    r = fake.terra_day(fake.run(land=fake.maps(radius=1)))
    assert r["verdict"] == "INSUFFICIENT DATA" and f"need {s.MIN_CITY_CELLS}" in r["reason"]


def test_38_no_background_place_is_insufficient_data():
    """Other towns everywhere beyond the countryside: nothing to compare with."""
    land = fake.maps()
    towns = np.where((fake.FROM_MIDDLE > 25) & (fake.ROWS % 3 == 0), 0.5, land.built)
    r = fake.terra_day(fake.run(land=dataclasses.replace(land, built=towns)))
    assert r["verdict"] == "INSUFFICIENT DATA" and "separate background places" in r["reason"]
    assert r["primary"]["value"] == pytest.approx(2, abs=0.02)  # still shown


def test_filter_that_drops_nothing_has_no_effect_and_does_not_stop():
    r = fake.terra_day(fake.run())
    assert r["filter_effect"]["value"] == 0 and r["strict_filter_keeps"] == 1
