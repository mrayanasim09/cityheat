"""The printed report must say what the numbers say."""

import copy

from cityheat.report import format_city, format_study

R = {"verdict": "WARMER", "reason": "more", "primary": {"label": "primary", "value": 2.0, "low": 1.0, "high": 3.0, "years": {2016: 1.9, 2017: None}, "days": {}, "problem": None},
     "conventionally_clear": True, "places_conventionally_clear": 30, "background": {"places": 40, "separate": 12, "mean": 0.1, "sd": 0.3, "low": -0.6, "high": 0.8}, "years_outside_background": 1,
     "sensitivity": [{"label": "countryside north", "value": -0.4, "low": -0.9, "high": 0.1, "problem": None}, {"label": "strict filter", "value": None, "problem": "only 2 usable years, need 6"}],
     "sign_changes": ["countryside north"], "filter_effect": {"value": 1.5, "low": 1.2, "high": 1.8, "problem": None}, "strict_filter_keeps": 0.25,
     "impossible_pixels_dropped": 3, "missing_days": ["2016-05-01"]}
MASKS = {"tile": "h24v05", "areas": [{"label": "primary", "city_cells": 456, "countryside_cells": 4151, "problem": None}],
         "countryside_removed_by_height_pct": 7.0, "background_places": 322, "separate_places": 17}


def _city(name="Town"):
    return {"city": {"name": name, "seen": False}, "years": [2016, 2022], "masks": MASKS,
            "satellites": {sat: {time: copy.deepcopy(R) for time in ("day", "night")} for sat in ("Terra", "Aqua")}}


def test_one_city():
    lines = [x.strip() for x in format_city(_city()).splitlines()]
    for line in ("Terra, day: WARMER (more)", "City minus countryside: +2.00 K", "Ordinary countryside:   -0.60 K to +0.80 K  (40 places, 12 separate)",
                 "Not explained by ordinary countryside: +1.20 K to +2.60 K", "Simple test calls 30 of these 40 places without a city clearly different", "Single years outside that range: 1 of 1", "Simple test, across years only: clearly different  [+1.00, +3.00]", "SIGN CHANGES with: countryside north",
                 "countryside north       -0.40 K  [-0.90, +0.10]", "strict filter           missing  (only 2 usable years, need 6)",
                 "Strict filter keeps 25% of the city. Its effect: +1.50 K  [+1.20, +1.80]", "Days without an image: 1. Impossible pixels dropped: 3.",
                 "The height rule removed 7% of the countryside.", "Background places: 322, of which 17 do not overlap."):
        assert line in lines, line


def test_not_clear_is_said():
    city = _city()
    city["satellites"]["Terra"]["day"]["conventionally_clear"] = False
    assert "not clearly different" in format_city(city)


def test_study_table_keeps_satellites_and_times_apart():
    city = _city()
    for i, (sat, time) in enumerate((s, t) for s in ("Terra", "Aqua") for t in ("day", "night")):
        city["satellites"][sat][time]["primary"]["value"] = float(i)
    other = copy.deepcopy(city)
    other["satellites"]["Aqua"]["night"]["missing_days"] = ["2016-05-01"] * 7
    text = format_study([city, other], {"H1": {"cities": 2, "state": "NOT TESTED"}})
    head, row = text.splitlines()[:2]
    sizes = text.split("Not explained by ordinary countryside:\n")[1].splitlines()[0]
    assert sizes.split()[1:4] == ["-0.80", "K", "to"] and sizes.endswith("+2.20 K to +3.60 K")
    assert head.split("Terra")[1].split()[0] == "day" and head.index("Terra day") < head.index("Terra night") < head.index("Aqua day") < head.index("Aqua night")
    assert row.index("+0.00 K") < row.index("+1.00 K") < row.index("+2.00 K") < row.index("+3.00 K")
    assert "Most days without an image in any city: Terra day 1, Terra night 1, Aqua day 1, Aqua night 7" in text
    assert "H1: NOT TESTED  cities: 2" in text and "cannot tell" in text and "not air temperature" in text


def test_clear_places_are_given_for_every_city():
    city = _city("No places")
    city["satellites"]["Terra"]["day"]["background"]["places"] = 0
    row = format_study([city, _city()], None).split("the simple test calls clearly different:\n")[1].splitlines()[0]
    assert row.split()[2] == "missing" and row.endswith("30 of 40 (75%)")


def test_size_is_missing_when_there_is_no_verdict():
    city = _city()
    city["satellites"]["Terra"]["day"]["verdict"] = "INSUFFICIENT DATA"
    row = format_study([city, _city("Other")], None).split("Not explained by ordinary countryside:\n")[1].splitlines()[0]
    assert row.split()[1] == "missing"
