"""City, countryside and background places."""

import dataclasses

import numpy as np
import pytest

import fake
from cityheat import CityHeatError
from cityheat.grid import Grid
from cityheat.masks import build_masks, count_separate, find_city, find_ring, split_directions

LAND = fake.maps()


def _built(*blocks):
    built = np.zeros((fake.N, fake.N))
    for rows, cols in blocks:
        built[rows, cols] = 0.9
    return dataclasses.replace(LAND, built=built)


def test_20_no_city_near_the_point_stops():
    far = _built((slice(0, 10), slice(0, 10)))
    with pytest.raises(CityHeatError, match="Check the coordinates"):
        build_masks(far, fake.GRID)


def test_21_equal_groups_pick_the_nearer_one():
    land = _built((slice(57, 63), slice(50, 56)), (slice(57, 63), slice(62, 68)))
    city = find_city(land, fake.GRID, 0.5)
    assert city.sum() == 36 and city[60, 64] and not city[60, 52]


def test_largest_group_wins_even_if_a_small_one_is_nearer():
    land = _built((slice(59, 61), slice(59, 61)), (slice(56, 64), slice(65, 73)))
    assert find_city(land, fake.GRID, 0.5).sum() == 64


def test_22_corners_connect():
    land = _built((slice(54, 60), slice(54, 60)), (slice(60, 66), slice(60, 66)))
    assert find_city(land, fake.GRID, 0.5).sum() == 72


def test_ring_distances():
    ring, _ = find_ring(LAND, fake.CORE, (10, 30))
    middle = fake.N // 2
    edge = np.nonzero(fake.CORE[middle])[0].max()
    assert not ring[middle, edge + 9] and ring[middle, edge + 10] and ring[middle, edge + 30] and not ring[middle, edge + 31]


def test_24_and_25_other_town_and_water_are_removed():
    town, lake = (slice(38, 42), slice(58, 62)), (slice(78, 82), slice(58, 62))
    built, water = LAND.built.copy(), LAND.water.copy()
    built[town], water[lake] = 0.5, 0.5
    before, _ = find_ring(LAND, fake.CORE, (10, 30))
    after, _ = find_ring(dataclasses.replace(LAND, built=built, water=water), fake.CORE, (10, 30))
    assert before[town].all() and before[lake].all()
    assert not after[town].any() and not after[lake].any() and before.sum() - after.sum() == 32


def test_26_mountains_are_removed_and_the_share_is_reported():
    height = np.where(fake.COLS < fake.N // 2, 200.0, 350.0)
    height[fake.CORE] = 200.0
    masks = build_masks(dataclasses.replace(LAND, height=height), fake.GRID)
    assert masks.height_removed_pct == pytest.approx(50, abs=3)
    assert not masks.definitions[0].ring[:, fake.N // 2 + 1:].any()


def test_cells_without_map_data_never_count():
    water = LAND.water.copy()
    water[:, :50] = np.nan
    ring, _ = find_ring(dataclasses.replace(LAND, water=water), fake.CORE, (10, 30))
    assert ring.any() and not ring[:, :50].any()


def test_directions():
    ring, _ = find_ring(LAND, fake.CORE, (10, 30))
    parts = split_directions(fake.CORE, ring)
    middle = fake.N // 2
    assert parts["north"][middle - 25, middle] and parts["south"][middle + 25, middle]
    assert parts["east"][middle, middle + 25] and parts["west"][middle, middle - 25]
    assert np.array_equal(sum(p.astype(int) for p in parts.values()), ring.astype(int))


def test_28_two_satellite_tiles_stop():
    with pytest.raises(CityHeatError, match="cross 2 satellite tiles"):
        build_masks(LAND, Grid(74.34, 30.0, fake.N))  # tiles meet at 30 N


def test_lahore_is_in_tile_h24v05():
    assert Grid(74.34, 31.55).modis_tiles(fake.CORE) == {"h24v05"}


def test_missing_alternative_city_does_not_stop():
    land = dataclasses.replace(LAND, built=np.minimum(LAND.built, 0.7))
    masks = build_masks(land, fake.GRID)
    assert [d.problem for d in masks.definitions].count("no such city area") == 3


def test_background_places_are_rural_and_the_same_shape():
    masks = build_masks(LAND, fake.GRID)
    assert masks.places.shape[1] == fake.CORE.sum()
    assert (np.mean(LAND.built.ravel()[masks.places] < 0.1, axis=1) >= 0.9).all()
    assert 10 <= count_separate(masks.places) < len(masks.places)


def test_separate_places_are_counted():
    assert count_separate(np.array([[1, 2], [2, 3], [3, 4], [5, 6]])) == 3
