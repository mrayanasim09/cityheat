"""The whole command, from catalog search to saved result, on a small fake world. No internet.

Each layer holds something different, so a mix-up (day and night, map codes, tiles, years) changes an answer.
"""

import json
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import transform

import fake
from cityheat import CityHeatError, DownloadError, cli, data
from cityheat import settings as s
from cityheat.analysis import analyse
from cityheat.grid import EARTH_R, TILE_M, Grid
from test_data import write_tile

LON, LAT = 74.34, 31.55
LAKE = (74.10, 31.75)
NO_DATA = (74.34, 31.10)
# Written out here, not taken from the package, so that a mix-up there is noticed
LAYERS = {"day": ("LST_Day_1km", "QC_Day"), "night": ("LST_Night_1km", "QC_Night")}
PRODUCTS = {"MOD11A1": "Terra", "MYD11A1": "Aqua"}
PLANTED = {("Terra", "day"): 1.0, ("Terra", "night"): 3.0, ("Aqua", "day"): -2.0, ("Aqua", "night"): 5.0}
PER_DEGREE = 2400  # instead of 12,000, to keep the files small
DAYS = [(5, 1), (5, 2), (5, 3), (5, 4), (5, 5), (6, 26), (6, 27), (6, 28), (6, 29), (6, 30)]
GRID = Grid(LON, LAT, fake.N)


def _km(lon, lat, point=(LON, LAT)):
    return 111.2 * np.hypot((lon - point[0]) * np.cos(np.radians(LAT)), lat - point[1])


def _write(path, values, west, north, per_degree):
    with rasterio.open(path, "w", driver="GTiff", width=values.shape[1], height=values.shape[0], count=1, dtype=values.dtype, crs="EPSG:4326",
                       transform=from_origin(west, north, 1 / per_degree, 1 / per_degree), tiled=True, compress="deflate") as dst:
        dst.write(values, 1)
    return SimpleNamespace(href=str(path))


def _degrees(west, north, size, per_degree):
    steps = (np.arange(size * per_degree) + 0.5) / per_degree
    return np.meshgrid(west + steps, north - steps)


def _land_cover(folder):
    """Two map files of 3 degrees that meet at 75 E. Farmland, with a strip of bare land from 74.6 to 75 E."""
    for name, west in (("N30E072", 72), ("N30E075", 75)):
        lon, lat = _degrees(west, 33, 3, PER_DEGREE)
        values = np.where((lon > 74.6) & (lon < 75), 60, 40).astype(np.uint8)
        values[_km(lon, lat, LAKE) < 4] = 80
        values[_km(lon, lat) < 7] = 50
        values[_km(lon, lat, NO_DATA) < 4] = 0
        yield SimpleNamespace(id=f"ESA_WorldCover_10m_2021_v200_{name}", bbox=[west, 30, west + 3, 33],
                              assets={"map": _write(folder / f"{name}.tif", values, west, 33, PER_DEGREE)})
        yield SimpleNamespace(id=f"ESA_WorldCover_10m_2020_v100_{name}", bbox=[west, 30, west + 3, 33], assets={})


def _height(lon, lat):
    return 200 + 10 * (lon - 72) + 5 * (lat - 30)


def _heights(folder):
    for west in range(72, 78):
        for south in range(30, 33):
            values = _height(*_degrees(west, south + 1, 1, 1200)).astype(np.float32)
            yield SimpleNamespace(id=f"DEM_{west}_{south}", bbox=[west, south, west + 1, south + 1],
                                  assets={"data": _write(folder / f"h{west}{south}.tif", values, west, south + 1, 1200)})


def _temperatures(folder):
    """Day and night are bad in different parts, and hold 350 K there: the wrong quality layer would let it in."""
    size = TILE_M / 1200
    x, y = np.meshgrid(6 * TILE_M + (np.arange(1200) + 0.5) * size, 4 * TILE_M - (np.arange(1200) + 0.5) * size)
    lat = y / EARTH_R
    lon, lat = np.degrees(x / (EARTH_R * np.cos(lat))), np.degrees(lat)
    city = _km(lon, lat) < 8.5
    bad = {"day": _km(lon, lat, (74.62, 31.55)) < 5, "night": _km(lon, lat, (74.06, 31.55)) < 5}
    rng = np.random.default_rng(2)
    files = {}
    for (satellite, time), planted in PLANTED.items():
        for odd, wobble in enumerate((-0.07, 0.07)):  # 4 even and 3 odd years: the mean differs from the plan by 0.01 K
            kelvin = (310 if time == "day" else 295) + (planted + wobble) * city + rng.normal(0, 0.3, city.shape)
            kelvin[bad[time]] = 350
            lst, qc = LAYERS[time]
            name = f"{satellite}{odd}"
            files.setdefault(name, {})[lst] = write_tile(folder / f"{name}{lst}.tif", np.round(kelvin / 0.02).astype(np.uint16))
            files[name][qc] = write_tile(folder / f"{name}{qc}.tif", np.where(bad[time], 2, 0).astype(np.uint8))
    for year in s.YEARS:
        for month, day in DAYS:
            for product, satellite in PRODUCTS.items():
                stamp = date(year, month, day)
                yield SimpleNamespace(id=f"{product}.A{stamp:%Y%j}.h24v05.061.2023001000000", bbox=[69, 30, 92, 40], day=stamp, assets=files[f"{satellite}{year % 2}"])


class Catalog:
    """Answers searches like the real one: by collection, box and dates."""

    def __init__(self, folder):
        self.items = {"esa-worldcover": list(_land_cover(folder)), "cop-dem-glo-90": list(_heights(folder)), "modis-11A1-061": list(_temperatures(folder))}
        self.items["modis-11A1-061"] += [SimpleNamespace(id="MOD11A1.A2016122.h24v06.061.2023001000000", bbox=[60, 20, 90, 40], day=date(2016, 5, 1), assets={}),
                                         SimpleNamespace(id="MOD11A2.A2016121.h24v05.061.2023001000000", bbox=[69, 30, 92, 40], day=date(2016, 5, 1), assets={})]

    def search(self, collections, bbox, datetime=None):
        west, south, east, north = bbox
        found = [i for i in self.items[collections[0]] if i.bbox[0] < east and i.bbox[2] > west and i.bbox[1] < north and i.bbox[3] > south]
        if datetime:
            first, last = (_day(x) for x in datetime.split("/"))
            found = [i for i in found if first <= i.day <= last]
        return SimpleNamespace(items=lambda: found)


def _day(text):
    return datetime.strptime(text, "%Y-%m-%d").date()


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    return Catalog(tmp_path_factory.mktemp("world"))


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(data, "COVER_PIXELS", PER_DEGREE)


def test_maps_hold_the_right_classes_in_the_right_place(world, small, tmp_path):
    maps = data.load_maps(world, GRID, tmp_path, data.Budget(2))
    lon, lat = (np.reshape(v, GRID.shape) for v in transform(GRID.crs, "EPSG:4326", *(v.ravel() for v in GRID._cell_centres)))
    city, lake, gap = _km(lon, lat), _km(lon, lat, LAKE), _km(lon, lat, NO_DATA)
    far = (city > 9) & (lake > 6) & (gap > 6)
    assert np.isnan(maps.built[gap < 2]).all() and np.isfinite(maps.built[far]).all()
    assert (maps.built[city < 5] > 0.99).all() and (maps.built[far] == 0).all()
    assert (maps.water[lake < 2] > 0.99).all() and (maps.water[far] == 0).all()
    bare = (lon > 74.62) & (lon < 74.98)
    assert (maps.crop[far & ((lon < 74.58) | (lon > 75.02))] > 0.99).all() and (maps.crop[far & bare] == 0).all()
    assert np.abs(maps.height - _height(lon, lat)).max() < 0.2


def test_only_one_of_two_maps_stops(world, small, tmp_path):
    half = SimpleNamespace(search=lambda collections, **q: SimpleNamespace(items=lambda: [
        i for i in world.search(collections, **q).items() if i.id != "DEM_74_31"]))
    with pytest.raises(DownloadError, match=r"\(74, 31\)"):
        data.load_maps(half, GRID, tmp_path, data.Budget(2))


def test_map_download_counts_against_the_limit(world, small, tmp_path):
    with pytest.raises(CityHeatError, match="limit"):
        data.load_maps(world, GRID, tmp_path, data.Budget(1e-6))


def test_search_covers_every_day_of_every_year(world):
    found = {(data.read_name(i.id).satellite, data.read_name(i.id).day) for i in data.find_images(world, "h24v05")}
    assert found == {(sat, date(y, *d)) for sat in ("Terra", "Aqua") for y in range(2016, 2023) for d in DAYS}


def test_command_from_start_to_finish(world, small, tmp_path, monkeypatch, capsys):
    settings = tmp_path / "town.toml"
    settings.write_text(f'[[city]]\nname = "Fake Town"\nlon = {LON}\nlat = {LAT}\n')
    monkeypatch.setattr(cli, "Grid", lambda lon, lat: Grid(lon, lat, fake.N))
    monkeypatch.setattr(data, "open_catalog", lambda: world)
    assert cli.main(["run", str(settings), "--out", str(tmp_path / "out"), "--cache", str(tmp_path / "cache")]) == 0
    text = capsys.readouterr().out
    saved = json.loads((tmp_path / "out" / "fake-town.json").read_text())
    (city,), claims = saved["cities"], saved["claims"]
    assert claims is None and city["masks"]["tile"] == "h24v05"
    for (satellite, time), planted in PLANTED.items():
        r = city["satellites"][satellite][time]
        assert r["primary"]["value"] == pytest.approx(planted, abs=0.03), (satellite, time)
        assert set(r["primary"]["days"].values()) == {10}
        assert r["verdict"] == ("WARMER" if planted > 0 else "COOLER")
        assert f"{satellite}, {time}: {r['verdict']}" in text
    crop = {a["label"]: a["countryside_cells"] for a in city["masks"]["areas"]}
    assert 0 < crop["countryside cropland"] < crop["primary"]  # bare land does not count as cropland
    assert "not air temperature" in text
    made_from = saved["made_from"]
    assert len(set(made_from["images"])) == 140 and "MOD11A1.A2016122.h24v05.061.2023001000000" in made_from["images"]
    assert date.fromisoformat(made_from["date"]) and {"python", "numpy", "scipy", "rasterio", "gdal"} == set(made_from["versions"]) and "code_commit" in made_from
    assert "found 140 of 832 satellite images" in text


def _study(monkeypatch, found: int = 832):
    """The whole study with made-up cities, maps and temperatures."""
    monkeypatch.setattr(cli, "pick_cities", lambda names: [fake.CITY] * 9)
    monkeypatch.setattr(cli, "code_commit", lambda: "A")  # tests also run on changed code
    monkeypatch.setattr(cli, "Grid", lambda lon, lat: fake.GRID)
    monkeypatch.setattr(cli, "analyse", lambda sites, images: analyse(sites[:1], images) * len(sites))  # nine equal cities, worked out once
    monkeypatch.setattr(data, "open_catalog", lambda: None)
    monkeypatch.setattr(data, "load_maps", lambda *_: fake.maps())
    monkeypatch.setattr(data, "find_images", lambda *_: [SimpleNamespace(id=str(i)) for i in range(found)])
    monkeypatch.setattr(data, "load_images", lambda *_: fake.images(series=fake.ALL, days=10))


def test_whole_study_judges_the_claims(tmp_path, monkeypatch, capsys):
    _study(monkeypatch)
    assert cli.main(["run", "--out", str(tmp_path)]) == 0
    claims = json.loads((tmp_path / "study.json").read_text())["claims"]
    assert claims["H1"] == {"cities": 9, "warmer_on_both": 9, "state": "HELD"}
    assert claims["H2"]["Aqua"]["conventionally_clear"] == 9 and claims["H2"]["state"] == "FAILED"  # the city really is warmer
    assert claims["H3"]["state"] == "FAILED" and "H1: HELD" in capsys.readouterr().out


def test_04_whole_study_stops_when_an_image_is_missing(tmp_path, monkeypatch, capsys):
    _study(monkeypatch, found=831)
    monkeypatch.setattr(data, "load_images", lambda *_: pytest.fail("temperatures were opened"))
    assert cli.main(["run", "--out", str(tmp_path)]) == 1
    assert "831 of 832" in capsys.readouterr().err and not list(tmp_path.iterdir())  # nothing left to block the next run


def test_code_version_is_read_before_the_work(tmp_path, monkeypatch):
    _study(monkeypatch)
    commit = ["A"]
    monkeypatch.setattr(cli, "code_commit", lambda: commit[0])
    monkeypatch.setattr(data, "open_catalog", lambda: commit.__setitem__(0, "B"))  # someone commits during the run
    assert cli.main(["run", "--out", str(tmp_path)]) == 0
    assert json.loads((tmp_path / "study.json").read_text())["made_from"]["code_commit"] == "A"


def test_second_run_at_the_same_time_stops(tmp_path, monkeypatch, capsys):
    _study(monkeypatch)
    codes = []

    def second_run():
        monkeypatch.setattr(data, "open_catalog", lambda: pytest.fail("the second run went on"))
        codes.append(cli.main(["run", "--out", str(tmp_path)]))
    monkeypatch.setattr(data, "open_catalog", second_run)
    assert cli.main(["run", "--out", str(tmp_path)]) == 0
    assert codes == [1] and "already exists" in capsys.readouterr().err
    assert json.loads((tmp_path / "study.json").read_text())["claims"]
