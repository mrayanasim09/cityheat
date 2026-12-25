"""Downloads, with small local files instead of the internet."""

import json
from datetime import date
from types import SimpleNamespace

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import transform

import fake
from cityheat import CityHeatError, DownloadError, cli, data
from cityheat.settings import City, load_city

SINUSOIDAL = "+proj=sinu +lon_0=0 +x_0=0 +y_0=0 +R=6371007.181 +units=m +no_defs"
PIXEL = 926.625433055833
ID = "MOD11A1.A2020160.h24v05.061.2021010235047"
LAHORE = load_city("lahore")


def _item(item_id, assets=None):
    return SimpleNamespace(id=item_id, assets=assets or {}, datetime=None, properties={"datetime": None})


@pytest.fixture(scope="module")
def item(tmp_path_factory):
    """One tile. The temperature layer holds latitude x 100 + 12000, so a wrong position shows."""
    folder = tmp_path_factory.mktemp("tile")
    tf = from_origin(6 * 1200 * PIXEL, 4 * 1200 * PIXEL, PIXEL, PIXEL)
    lat = np.degrees((tf.f - (np.arange(1200) + 0.5) * PIXEL) / 6371007.181)
    lst = np.repeat((lat * 100 + 12000).round().astype(np.uint16)[:, None], 1200, axis=1)
    assets = {}
    for pair in data.LAYERS.values():
        for layer in pair:
            values = lst if layer.startswith("LST") else np.full((1200, 1200), 81, np.uint8)
            path = folder / f"{layer}.tif"
            with rasterio.open(path, "w", driver="GTiff", width=1200, height=1200, count=1, dtype=values.dtype, crs=SINUSOIDAL,
                               transform=tf, tiled=True, blockxsize=256, blockysize=256, compress="deflate") as dst:
                dst.write(values, 1)
            assets[layer] = SimpleNamespace(href=str(path))
    return _item(ID, assets)


def test_images_land_in_the_right_place(item, tmp_path):
    (day, night) = data.load_images([item], tmp_path, fake.GRID, data.Budget(2))
    assert (day.satellite, day.time, day.day, night.time) == ("Terra", "day", date(2020, 6, 8), "night")
    x, y = fake.GRID.transform * (fake.COLS.ravel() + 0.5, fake.ROWS.ravel() + 0.5)
    _, lat = transform(fake.GRID.crs, "EPSG:4326", x, y)
    assert np.abs((day.raw.ravel() - 12000.0) / 100 - lat).max() < 0.015  # half a pixel, plus rounding
    assert (day.qc == 81).all()


def test_saved_files_are_used_again(item, tmp_path):
    list(data.load_images([item], tmp_path, fake.GRID, data.Budget(2)))
    budget = data.Budget(0)
    assert len(list(data.load_images([item], tmp_path, fake.GRID, budget))) == 2 and budget.used == 0


def test_01_failed_download_names_the_file_and_saves_nothing(item, tmp_path):
    broken = _item(ID, item.assets | {"QC_Night": SimpleNamespace(href=str(tmp_path / "gone.tif"))})
    with pytest.raises(DownloadError, match=rf"{ID}, layer QC_Night"):
        data.fetch_item(broken, tmp_path, fake.GRID, data.Budget(2))
    assert list(tmp_path.iterdir()) == []


def test_01_failed_search_stops():
    def search(**_):
        raise TimeoutError("timed out")
    with pytest.raises(DownloadError, match="MODIS 2016.*timed out"):
        data.find_images(SimpleNamespace(search=search), LAHORE, "h24v05")


def test_year_without_any_image_stops():
    empty = SimpleNamespace(search=lambda **_: SimpleNamespace(items=lambda: []))
    with pytest.raises(DownloadError, match="No MODIS images found for 2016"):
        data.find_images(empty, LAHORE, "h24v05")


def test_02_date_comes_from_the_name():
    assert data.read_name(ID).day == date(2020, 6, 8)
    assert data.read_name("MOD11A2.A2020145.h24v05.061.2021011175347") is None
    with pytest.raises(DownloadError, match="Cannot read the date"):
        data.read_name("MOD11A1.broken.h24v05.061.1")


def test_03_newest_version_counts_once():
    old, new = "MOD11A1.A2020160.h24v05.061.2020001000000", "MOD11A1.A2020160.h24v05.061.2021001000000"
    other = ["MYD11A1.A2020160.h24v05.061.2021001000000", "MOD11A1.A2020160.h24v06.061.2022001000000", "MOD11A1.A2020300.h24v05.061.2021001000000"]
    for order in ([old, new], [new, old]):
        chosen = data.choose_items([_item(i) for i in order + other], "h24v05", {date(2020, 6, 8)})
        assert sorted(i.id for i in chosen) == sorted([new, other[0]])


def test_07_changed_settings_use_a_new_folder(tmp_path, monkeypatch):
    first = data.cache_folder(tmp_path, LAHORE)
    assert first == data.cache_folder(tmp_path, LAHORE)
    assert first != data.cache_folder(tmp_path, City("Lahore", 74.35, 31.55, 2016, 2026))
    monkeypatch.setattr(data.s, "GRID_CELLS", 200)
    assert first != data.cache_folder(tmp_path, LAHORE)


def test_08_too_large_a_download_stops_before_it_starts(item, tmp_path):
    copies = [_item(ID[:-1] + str(i), item.assets) for i in range(5)]
    budget = data.Budget(3e-4)  # enough for one file, not for five
    with pytest.raises(CityHeatError, match="--max-gb"):
        list(data.load_images(copies, tmp_path, fake.GRID, budget))
    assert budget.used == 0 and list(tmp_path.iterdir()) == []


def test_08_limit_also_holds_during_the_download():
    budget = data.Budget(1e-6)
    budget.add(900)
    with pytest.raises(CityHeatError, match="limit"):
        budget.add(200)
    assert budget.used == 900


def test_11_only_the_2021_map_is_used():
    ids = ["ESA_WorldCover_10m_2020_v100_N30E072", "ESA_WorldCover_10m_2021_v200_N30E072"]
    assert [i.id for i in data.choose_worldcover([_item(i) for i in ids])] == ids[1:]


def test_class_shares_are_averaged_and_missing_map_stays_missing():
    west, south, east, north = 73.6, 30.9, 75.1, 32.2
    shape = (1300, 1500)
    tf = from_origin(west, north, (east - west) / shape[1], (north - south) / shape[0])
    stripes = np.indices(shape)[1] % 4 == 0
    share = data._average(np.where(stripes, 1.0, 0.0), tf, fake.GRID)
    assert np.nanmean(share) == pytest.approx(0.25, abs=0.005)
    assert np.isnan(data._average(np.full(shape, np.nan), tf, fake.GRID)).all()


def test_command_line_from_start_to_finish(tmp_path, monkeypatch, capsys):
    settings = tmp_path / "fake.toml"
    settings.write_text('name = "Fake Town"\nlon = 74.34\nlat = 31.55\nfirst_year = 2016\nlast_year = 2023\n')
    monkeypatch.setattr(cli, "Grid", lambda lon, lat: fake.GRID)
    monkeypatch.setattr(data, "open_catalog", lambda: None)
    monkeypatch.setattr(data, "load_maps", lambda *_: fake.maps())
    monkeypatch.setattr(data, "find_images", lambda *_: [])
    monkeypatch.setattr(data, "load_images", lambda *_: fake.images())
    args = ["run", str(settings), "--out", str(tmp_path / "out"), "--cache", str(tmp_path)]
    assert cli.main(args) == 0
    text = capsys.readouterr().out
    assert "Terra, day: WARMER" in text and "Aqua, night: INSUFFICIENT DATA" in text and "not air temperature" in text
    saved = json.loads((tmp_path / "out" / "fake-town.json").read_text())
    assert saved["satellites"]["Terra"]["day"]["results"][0]["value"] == pytest.approx(2, abs=0.01)


def test_error_gives_exit_code_1(capsys):
    assert cli.main(["run", "atlantis"]) == 1
    assert "STOPPED: No settings file for 'atlantis'" in capsys.readouterr().err


@pytest.mark.parametrize("change", [{"lon": 200.0}, {"lat": 95.0}, {"first_year": 2030}])
def test_bad_settings_stop(change):
    with pytest.raises(CityHeatError):
        City(**({"name": "x", "lon": 0.0, "lat": 0.0, "first_year": 2016, "last_year": 2026} | change))
