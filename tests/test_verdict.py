"""Verdict rules, with made-up results."""

import numpy as np
import pytest

from cityheat.stats import summarise
from cityheat.verdict import Background, decide

FAR = Background(-0.7, 0.7, 200, 13)
YEARS = range(2016, 2027)


def _results(year_table):
    return [summarise(str(i), {y: [v] * 10 for y, v in zip(YEARS, row)}) for i, row in enumerate(year_table)]


def _table(means, seed=0, spread=0.4):
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, spread, 11)
    return np.array(means)[:, None] + noise - noise.mean() + rng.normal(0, 0.05, (len(means), 11))


def _verdict(means, background=FAR):
    return decide(_results(_table(means)), background).text


def test_all_agree():
    assert _verdict([2.0] * 13) == "WARMER"
    assert _verdict([-2.0] * 13) == "COOLER"


def test_35_one_odd_definition():
    assert _verdict([2.0] * 12 + [-2.0]) == "MOSTLY WARMER"


def test_36_three_directions_point_the_other_way():
    assert _verdict([2.0] * 10 + [-2.0] * 3) == "DEPENDS ON DEFINITION"


def test_primary_near_zero():
    assert _verdict([0.0] + [2.0] * 12) == "NO CLEAR DIFFERENCE"


def test_within_background():
    assert _verdict([2.0] * 13, Background(-3, 3, 200, 13)) == "WITHIN BACKGROUND"


@pytest.mark.parametrize("background", [Background(None, None, 0, 0), Background(-0.7, 0.7, 50, 9)])
def test_38_too_few_background_places_is_capped(background):
    v = decide(_results(_table([2.0] * 13)), background)
    assert v.text == "MOSTLY WARMER" and str(background.separate) in v.reason


def _with_missing(n, primary_missing=False):
    results = _results(_table([2.0] * 13))
    none = summarise("none", {y: [] for y in YEARS})
    return [none] + results[1:] if primary_missing else results[:13 - n] + [none] * n


def test_missing_results():
    assert decide(_with_missing(6), FAR).text == "WARMER"
    assert decide(_with_missing(7), FAR).text == "INSUFFICIENT DATA"
    assert decide(_with_missing(0, primary_missing=True), FAR).text == "INSUFFICIENT DATA"


def test_32_true_zero_rarely_gives_a_clear_answer():
    rng = np.random.default_rng(3)
    wrong = 0
    for _ in range(1000):
        weather = rng.normal(0, 0.4, 11)
        table = np.r_[0, rng.normal(0, 0.3, 12)][:, None] + weather + rng.normal(0, 0.1, (13, 11))
        wrong += decide(_results(table), Background(-0.1, 0.1, 200, 13)).text in ("WARMER", "COOLER")
    assert wrong < 50
