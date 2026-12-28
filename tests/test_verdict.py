"""Verdict and claims, with made-up results."""

import pytest

from cityheat.settings import pick_cities
from cityheat.stats import Background, Result
from cityheat.verdict import count_by_land, decide, judge_claims

RANGE = Background(100, 20, 0.0, 0.4, -0.9, 0.9)


def _result(value):
    return Result("primary", value, None, None, {}, {}, None if value is not None else "only 2 usable years, need 6")


@pytest.mark.parametrize("value, verdict", [(0.91, "WARMER"), (0.89, "NOT DISTINGUISHABLE"), (-0.89, "NOT DISTINGUISHABLE"), (-0.91, "COOLER")])
def test_verdict(value, verdict):
    assert decide(_result(value), RANGE)[0] == verdict


def test_missing_result_or_background():
    assert decide(_result(None), RANGE) == ("INSUFFICIENT DATA", "only 2 usable years, need 6")
    assert decide(_result(3.0), Background(40, 9)) == ("INSUFFICIENT DATA", "only 9 separate background places, need 10")


def _city(night=("WARMER", "WARMER"), day=("NOT DISTINGUISHABLE", "NOT DISTINGUISHABLE"), clear=(True, True), effect=(1.5, 1.5), seen=False, land_seen=False):
    return {"city": {"name": "x", "seen": seen, "land_seen": land_seen}, "satellites": {
        sat: {"night": {"verdict": night[i], "conventionally_clear": True, "filter_effect": {"value": effect[i]}},
              "day": {"verdict": day[i], "conventionally_clear": clear[i], "filter_effect": {"value": 0.0}}}
        for i, sat in enumerate(("Terra", "Aqua"))}}


def _states(cities):
    return {k: v["state"] for k, v in judge_claims(cities).items()}


def test_all_claims_hold():
    assert _states([_city()] * 10) == {"H1": "HELD", "H2": "HELD", "H3": "HELD"}


@pytest.mark.parametrize("bad, state", [(2, "HELD"), (3, "FAILED")])
def test_h1_needs_80_percent_on_both_satellites(bad, state):
    one = _city(night=("WARMER", "NOT DISTINGUISHABLE"))
    assert _states([_city()] * (10 - bad) + [one] * bad)["H1"] == state


@pytest.mark.parametrize("bad, state", [(2, "HELD"), (3, "FAILED")])
def test_h2_needs_75_percent_on_each_satellite(bad, state):
    one = _city(day=("NOT DISTINGUISHABLE", "COOLER"))
    found = judge_claims([_city()] * (8 - bad) + [one] * bad)["H2"]
    assert found["state"] == state and found["Terra"]["state"] == "HELD" and found["Aqua"]["of_these_not_distinguishable"] == 8 - bad


def test_h2_counts_only_conventionally_clear_cities():
    unclear = _city(day=("WARMER", "WARMER"), clear=(False, False))
    assert _states([_city()] * 4 + [unclear] * 6)["H2"] == "HELD"
    assert _states([_city()] * 3 + [unclear] * 7)["H2"] == "NOT TESTED"


@pytest.mark.parametrize("small, state", [(5, "HELD"), (6, "FAILED")])
def test_h3_needs_half_of_the_cities_on_both_satellites(small, state):
    assert _states([_city(effect=(1.0, 1.0))] * (10 - small) + [_city(effect=(1.5, 0.99))] * small)["H3"] == state


def test_seen_and_insufficient_cities_are_not_counted():
    seen, weak = _city(night=("COOLER",) * 2, seen=True), _city(night=("WARMER", "INSUFFICIENT DATA"))
    found = judge_claims([_city()] * 8 + [seen] * 5 + [weak] * 5)
    assert found["H1"] == {"cities": 8, "warmer_on_both": 8, "state": "HELD"} and found["H2"]["Terra"]["cities"] == 13


def test_too_few_cities_is_not_tested():
    assert _states([_city()] * 7) == {"H1": "NOT TESTED", "H2": "HELD", "H3": "NOT TESTED"}
    assert _states([_city()] * 7 + [_city(effect=(None, 2.0))])["H3"] == "NOT TESTED"


def test_only_lahore_is_marked_as_seen():
    assert [c.name for c in pick_cities([]) if c.seen] == ["Lahore"]


def test_cities_whose_land_was_seen_are_counted_apart():
    failing = _city(night=("COOLER",) * 2, land_seen=True)
    lahore = _city(seen=True)
    cities = [_city()] * 6 + [failing] * 7 + [lahore]
    found = count_by_land(cities)
    assert found["land never seen"]["H1"] == {"cities": 6, "warmer_on_both": 6}
    assert found["land seen in the pilot"]["H1"] == {"cities": 7, "warmer_on_both": 0}
    assert "state" not in str(found) and judge_claims(cities)["H1"]["cities"] == 13


def test_the_seven_cities_whose_land_was_seen():
    names = [c.name for c in pick_cities([]) if c.land_seen]
    assert sorted(names) == ["Amritsar", "Faisalabad", "Gujranwala", "Jalandhar", "Jammu", "Ludhiana", "Sialkot"]
