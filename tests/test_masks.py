"""City, countryside and background places."""

import dataclasses

import numpy as np
import pytest

import fake
from cityheat import CityHeatError
from cityheat import settings as s
from cityheat.analysis import Site
from cityheat.grid import EARTH_R, TILE_M, Grid
from cityheat.masks import Area, _area, build_masks, count_separate, find_city, find_places, find_ring, land_of, similar_land, split_directions

LAND = fake.maps()
MID = fake.N // 2
EDGE = np.nonzero(fake.CORE[MID])[0].max()  # last city cell to the east, on the middle row


def _built(*blocks):
    built = np.zeros((fake.N, fake.N))
    for rows, cols in blocks:
        built[rows, cols] = 0.9
    return dataclasses.replace(LAND, built=built)


def _block(row, col, height, width):
    return slice(MID + row, MID + row + height), slice(MID + col, MID + col + width)


def _with(layer, value, *cells):
    changed = getattr(LAND, layer).copy()
    for cell in cells:
        changed[cell] = value
    return dataclasses.replace(LAND, **{layer: changed})


# --- City ---


def test_20_no_city_near_the_point_stops():
    with pytest.raises(CityHeatError, match="Check the coordinates"):
        build_masks(_built((slice(0, 10), slice(0, 10))), fake.GRID)


@pytest.mark.parametrize("km, found", [(14, True), (17, False)])
def test_search_distance(km, found):
    assert (find_city(_built(_block(-3, km, 6, 6)), fake.GRID, 0.5) is not None) == found


def test_21_equal_groups_pick_the_nearer_one():
    city = find_city(_built(_block(-3, -10, 6, 6), _block(-3, 2, 6, 6)), fake.GRID, 0.5)
    assert city.sum() == 36 and city[MID, MID + 4] and not city[MID, MID - 8]


def test_largest_group_wins_even_if_a_small_one_is_nearer():
    assert find_city(_built(_block(-1, -1, 2, 2), _block(-4, 5, 8, 8)), fake.GRID, 0.5).sum() == 64


def test_22_corners_connect():
    assert find_city(_built(_block(-6, -6, 6, 6), _block(0, 0, 6, 6)), fake.GRID, 0.5).sum() == 72


@pytest.mark.parametrize("share, label", [(0.50, "primary"), (0.25, "city >=25% built"), (0.80, "city >=80% built")])
def test_built_up_limits_of_the_three_cities(share, label):
    cell = (MID, EDGE + 1) if share == 0.50 else (MID, EDGE + 3) if share == 0.25 else (MID, MID + 6)
    sizes = []
    for value in (share - 0.01, share + 0.01):
        masks = build_masks(_with("built", value, cell), fake.GRID)
        sizes.append(len(next(a for a in masks.areas if a.label == label).city))
    assert sizes[1] == sizes[0] + 1


@pytest.mark.parametrize("city, ring, problem", [(29, 300, "29 city cells"), (30, 300, None), (30, 299, "299 countryside cells")])
def test_23_smallest_areas(city, ring, problem):
    cells = np.arange(1000)
    found = _area("x", cells < city, cells < ring).problem
    assert found is None if problem is None else problem in found


# --- Countryside ---


@pytest.mark.parametrize("km", [(10, 30), (5, 20)])
def test_countryside_distances(km):
    ring, _ = find_ring(LAND, fake.CORE, km)
    assert [ring[MID, EDGE + d] for d in (km[0] - 1, km[0], km[1], km[1] + 1)] == [False, True, True, False]


def test_areas_use_their_own_distances():
    areas = {a.label: a for a in build_masks(LAND, fake.GRID).areas}
    cell = {d: MID * fake.N + EDGE + d for d in (7, 9, 10, 15, 25, 30, 31)}
    assert [cell[d] in areas["primary"].ring for d in cell] == [False, False, True, True, True, True, False]
    assert [cell[d] in areas["countryside 5-20 km"].ring for d in (7, 9, 15, 25)] == [True, True, True, False]
    assert [cell[d] in areas["countryside cropland"].ring for d in (7, 9, 15, 25)] == [False, False, True, True]


@pytest.mark.parametrize("layer, value, cropland, counts", [
    ("built", 0.09, False, True), ("built", 0.11, False, False), ("water", 0.09, False, True), ("water", 0.11, False, False),
    ("water", 0.11, True, False), ("crop", 0.71, True, True), ("crop", 0.69, True, False), ("crop", 0.0, False, True),
    ("height", 299, False, True), ("height", 301, False, False), ("height", 101, False, True), ("height", 99, False, False)])
def test_24_25_and_26_limits_of_the_countryside(layer, value, cropland, counts):
    """The city is at 200 m."""
    cell = (MID, EDGE + 20)
    assert find_ring(_with(layer, value, cell), fake.CORE, (10, 30), cropland)[0][cell] == counts


def test_26_share_removed_by_height_is_reported_and_follows_the_city():
    height = np.where(fake.COLS < MID, 200.0, 350.0)
    height[fake.CORE] = 200.0
    height[:20] = 5000  # far away, must not matter
    masks = build_masks(dataclasses.replace(LAND, height=height), fake.GRID)
    assert masks.height_removed_pct == pytest.approx(50, abs=3)
    assert (masks.areas[0].ring % fake.N <= MID).all()


@pytest.mark.parametrize("layer", ["built", "water", "height"])
def test_cells_without_map_data_never_count(layer):
    ring, _ = find_ring(_with(layer, np.nan, (slice(None), slice(0, MID - 10))), fake.CORE, (10, 30))
    assert ring.any() and not ring[:, :MID - 10].any()


def test_directions():
    ring, _ = find_ring(LAND, fake.CORE, (10, 30))
    parts = split_directions(fake.CORE, ring)
    assert parts["north"][MID - 25, MID] and parts["south"][MID + 25, MID]
    assert parts["east"][MID, MID + 25] and parts["west"][MID, MID - 25]
    assert np.array_equal(sum(p.astype(int) for p in parts.values()), ring.astype(int))


def test_missing_alternative_city_does_not_stop():
    masks = build_masks(dataclasses.replace(LAND, built=np.minimum(LAND.built, 0.7)), fake.GRID)
    assert [a.problem for a in masks.areas].count("no such city area") == 1


# --- Grid and tile ---


def test_28_two_satellite_tiles_stop():
    with pytest.raises(CityHeatError, match="cross 2 satellite tiles"):
        build_masks(LAND, Grid(74.34, 30.0, fake.N))  # tiles meet at 30 N


def test_28_only_a_sensitivity_area_in_the_next_tile_is_left_out():
    """The countryside of the larger city reaches 1.5 km further, across the edge at 30 N."""
    masks = build_masks(LAND, Grid(74.34, 30.336, fake.N))
    problems = {a.label: a.problem for a in masks.areas}
    assert problems.pop("city >=25% built") == "crosses into another satellite tile"
    assert set(problems.values()) == {None} and masks.tile == "h24v05"


@pytest.mark.parametrize("lon, lat, tile, crs", [(74.34, 31.55, "h24v05", "EPSG:32643"), (-58.4, -34.6, "h13v12", "EPSG:32721"), (179.9, 5, "h35v08", "EPSG:32660")])
def test_30_tile_and_zone_of_known_places(lon, lat, tile, crs):
    grid = Grid(lon, lat, 20)
    assert grid.modis_tiles(grid.km_from_centre < 1) == {tile} and grid.crs == crs


def test_pixels_match_the_modis_formula():
    """Row and column of the middle cell, worked out here from latitude and longitude."""
    lat, lon = np.radians(31.55), np.radians(74.34)
    col = (EARTH_R * lon * np.cos(lat) / TILE_M + 18 - 24) * 1200
    row = (9 - EARTH_R * lat / TILE_M - 5) * 1200
    found_row, found_col = divmod(int(fake.PIXELS[MID, MID]), 1200)
    assert abs(found_row - row) < 2 and abs(found_col - col) < 2


def test_cells_outside_the_tile_are_missing():
    grid = Grid(74.34, 30.9, fake.N)  # the south of this grid is in the next tile
    site = Site(fake.CITY, LAND, grid)
    outside = site.pixels < 0
    image = next(fake.images())
    raw, qc = site.cut_out(dataclasses.replace(image, raw=np.full_like(image.raw, 15000), qc=np.zeros_like(image.qc)))
    assert outside.any() and (raw[outside] == 0).all() and (qc[outside] == 255).all()
    assert all(not outside[p.city].any() and not outside[p.ring].any() for p in site.masks.places)


# --- Background places ---


@pytest.fixture(scope="module")
def flat():
    """Places on flat farmland on the full grid."""
    n = s.GRID_CELLS
    land = fake.maps(2, n)
    masks = build_masks(land, Grid(74.34, 31.55, n))
    return land, masks


def test_places_reach_100_km_in_steps_of_5(flat):
    _, masks = flat
    shifts = np.array([[int(x.split()[0]) for x in p.label.split(", ")] for p in masks.places])
    distance = np.hypot(*shifts.T)
    assert (shifts % 5 == 0).all() and distance.max() == 100 and (np.diff(distance) >= 0).all()
    assert {tuple(x) for x in shifts} >= {(5, -15), (100, 0), (0, -100)} and len(shifts) > 1200


def test_places_are_the_same_shape_with_their_own_countryside(flat):
    land, masks = flat
    n, city = s.GRID_CELLS, masks.areas[0]
    place = next(p for p in masks.places if p.label == "+60 km, -20 km")
    assert np.array_equal(place.city, city.city + 60 * n - 20)
    assert np.array_equal(place.ring, city.ring + 60 * n - 20)


def test_places_too_close_to_the_edge_of_the_tile_are_left_out():
    in_tile = np.ones((fake.N, fake.N), bool)
    in_tile[:, :60] = False
    everywhere = {p.label for p in find_places(LAND, fake.CORE, np.ones_like(in_tile))}
    places = find_places(LAND, fake.CORE, in_tile)
    assert "+0 km, -30 km" in everywhere and "+0 km, -30 km" not in {p.label for p in places}
    assert all(100 * (in_tile.ravel()[p.city]).mean() == 100 for p in places)


def test_place_with_one_city_cell_outside_the_tile_is_left_out():
    in_tile = np.ones((fake.N, fake.N), bool)
    in_tile[MID + 50, MID] = False
    assert "+50 km, +0 km" not in {p.label for p in find_places(LAND, fake.CORE, in_tile)}


@pytest.mark.parametrize("layer", ["built", "water"])
def test_town_or_lake_near_a_place_is_not_its_countryside(layer):
    cell = (MID + 50, MID + 20)
    place = next(p for p in find_places(_with(layer, 0.5, cell), fake.CORE, np.ones((fake.N, fake.N), bool)) if p.label == "+50 km, +0 km")
    assert cell[0] * fake.N + cell[1] not in place.ring and cell[0] * fake.N + cell[1] + 1 in place.ring


def _share_places(share, layer="built", value=0.5):
    """Spoil one share of the cells in the place 50 km to the south."""
    rows, cols = np.nonzero(fake.CORE)
    count = round(share * len(rows))
    land = _with(layer, value, (rows[:count] + 50, cols[:count]))
    return {p.label for p in find_places(land, fake.CORE, np.ones((fake.N, fake.N), bool))}


@pytest.mark.parametrize("layer, value", [("built", 0.5), ("water", 0.5), ("height", 900)])
def test_places_are_at_least_90_percent_rural(layer, value):
    assert "+50 km, +0 km" in _share_places(0.09, layer, value) and "+50 km, +0 km" not in _share_places(0.12, layer, value)


def test_places_use_their_own_height():
    """Land 50 km away lies 800 m higher. Its places still count, with high countryside only."""
    height = np.where(fake.ROWS > MID + 20, 1000.0, 200.0)
    places = {p.label: p for p in find_places(dataclasses.replace(LAND, height=height), fake.CORE, np.ones((fake.N, fake.N), bool))}
    assert (height.ravel()[places["+50 km, +0 km"].ring] == 1000).all()


def test_separate_places_are_counted_nearest_first():
    nothing = np.array([], int)
    places = [Area("", np.array(c), nothing) for c in ([1, 2], [2, 3], [3, 4], [5, 6])]
    assert count_separate(places) == 3


@pytest.mark.parametrize("height, crop, same", [(300, 0.7, True), (301, 0.9, False), (99, 0.9, False), (200, 0.6, False), (200, 1.0, True)])
def test_places_need_land_like_the_city(height, crop, same):
    """The fake city lies at 200 m in countryside with 90% cropland. The south has other land."""
    south = fake.ROWS > MID + 20
    land = dataclasses.replace(LAND, height=np.where(south, float(height), 200.0), crop=np.where(south, crop, LAND.crop))
    labels = {p.label for p in build_masks(land, fake.GRID).places}
    assert "-50 km, +0 km" in labels and ("+50 km, +0 km" in labels) == same


def test_place_without_height_data_is_not_similar():
    nowhere = land_of(dataclasses.replace(LAND, height=np.full(LAND.height.shape, np.nan)), Area("", np.array([1]), np.array([2])))
    assert not similar_land(np.array([nowhere]), np.array([200.0, 0.9])).any()
    assert not similar_land(np.array([[200.0, 0.9]]), nowhere).any() and similar_land(np.array([]), nowhere).size == 0
