"""The rule that decides which cities are in the study."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "list_cities.py"
spec = importlib.util.spec_from_file_location("list_cities", SCRIPT)
list_cities = importlib.util.module_from_spec(spec)
spec.loader.exec_module(list_cities)


def _found(size, name, city, ring, problem=None):
    return size, name, problem, set(city), set(ring), 20


def _problems(*found):
    return {row[0]: row[-1] for row in list_cities.choose(list(found))}


@pytest.mark.parametrize("first, stays", [(50, True), (49, False)])
def test_more_than_half_of_the_smaller_countryside_shared(first, stays):
    """The small city has 100 countryside cells and shares 50 or 51 of them."""
    problems = _problems(_found(40, "small", [1], range(first, first + 100)), _found(90, "large", [2], range(-300, 100)))
    assert problems["large"] is None and (problems["small"] is None) == stays


def test_same_city_found_twice_counts_once():
    problems = _problems(_found(62, "a", [1, 2], range(10, 20)), _found(62, "b", [2, 3], range(30, 40)))
    assert problems == {"a": None, "b": "same city as a"}


def test_city_with_a_problem_neither_stays_nor_removes_another():
    problems = _problems(_found(90, "large", [2], range(100), "only 9 city cells, need 30"), _found(40, "small", [1], range(100)))
    assert problems == {"large": "only 9 city cells, need 30", "small": None}
