"""Downloads, with small local files instead of the internet."""

import subprocess
from datetime import date, timedelta
from types import SimpleNamespace

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

import fake
from cityheat import CityHeatError, DownloadError, cli, data
from cityheat import settings as s
from cityheat.grid import TILE_M, Grid
from cityheat.settings import City, load_cities, pick_cities

SINUSOIDAL = "+proj=sinu +lon_0=0 +x_0=0 +y_0=0 +R=6371007.181 +units=m +no_defs"
PIXEL = TILE_M / 1200
ID = "MOD11A1.A2020160.h24v05.061.2021010235047"


def _item(item_id, assets=None):
    return SimpleNamespace(id=item_id, assets=assets or {}, datetime=None, properties={"datetime": None})


def write_tile(path, values, left=6 * TILE_M, top=4 * TILE_M):
    with rasterio.open(path, "w", driver="GTiff", width=values.shape[1], height=values.shape[0], count=1, dtype=values.dtype, crs=SINUSOIDAL,
                       transform=from_origin(left, top, PIXEL, PIXEL), tiled=True, blockxsize=256, blockysize=256, compress="deflate") as dst:
        dst.write(values, 1)
    return SimpleNamespace(href=str(path))


@pytest.fixture(scope="module")
def item(tmp_path_factory):
    folder = tmp_path_factory.mktemp("tile")
    assets = {}
    for i, layer in enumerate(x for pair in data.LAYERS.values() for x in pair):
        values = np.full((1200, 1200), 10 + i, np.uint16 if layer.startswith("LST") else np.uint8)
        values[0, 0] = 0
        assets[layer] = write_tile(folder / f"{layer}.tif", values)
    return _item(ID, assets)


def test_layers_go_to_the_right_place_and_missing_stays_zero(item, tmp_path):
    day, night = data.load_images([item], tmp_path, data.Budget(2))
    assert (day.satellite, day.time, day.day, day.tile, night.time) == ("Terra", "day", date(2020, 6, 8), "h24v05", "night")
    assert [x[5, 5] for x in (day.raw, day.qc, night.raw, night.qc)] == [10, 11, 12, 13]
    assert day.raw[0, 0] == 0


def test_saved_files_are_used_again(item, tmp_path):
    list(data.load_images([item], tmp_path, data.Budget(2)))
    budget = data.Budget(0)
    assert len(list(data.load_images([item], tmp_path, budget))) == 2 and budget.used == 0


@pytest.mark.parametrize("damage", [lambda b: b"", lambda b: b"PK\x03\x04 broken", lambda b: b[:len(b) // 2], lambda b: b[:200] + b"xxxx" + b[204:]])
def test_damaged_saved_image_is_named(item, tmp_path, damage):
    list(data.load_images([item], tmp_path, data.Budget(2)))
    path = data.image_path(tmp_path, item)
    path.write_bytes(damage(path.read_bytes()))
    with pytest.raises(CityHeatError, match=rf"{ID}.npz.*Delete it"):
        list(data.load_images([item], tmp_path, data.Budget(2)))


def test_damaged_saved_map_is_named(tmp_path):
    for lon in range(70, 80):
        for lat in range(27, 37):
            path = data.map_path(tmp_path, lon, lat)
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"broken")
    with pytest.raises(CityHeatError, match="npz.*Delete it"):
        data.load_maps(None, fake.GRID, tmp_path, data.Budget(2))


def test_01_failed_download_names_the_file_and_saves_nothing(item, tmp_path):
    broken = _item(ID, item.assets | {"QC_Night": SimpleNamespace(href=str(tmp_path / "gone.tif"))})
    with pytest.raises(DownloadError, match=rf"{ID}, layer QC_Night"):
        data.fetch_item(broken, tmp_path, data.Budget(2))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("values, left", [(np.zeros((1200, 1200), np.uint16), 7 * TILE_M), (np.zeros((600, 1200), np.uint16), 6 * TILE_M),
                                          (np.zeros((1200, 1200), np.float32), 6 * TILE_M)])
def test_10_file_that_is_not_the_named_tile_stops(item, tmp_path, values, left):
    wrong = _item(ID, item.assets | {"LST_Day_1km": write_tile(tmp_path / "wrong.tif", values, left)})
    with pytest.raises(DownloadError, match="not tile h24v05|unexpected number type"):
        data.fetch_item(wrong, tmp_path / "cache", data.Budget(2))


def test_01_failed_search_stops():
    def search(**_):
        raise TimeoutError("timed out")
    with pytest.raises(DownloadError, match="MODIS 2016.*timed out"):
        data.find_images(SimpleNamespace(search=search), "h24v05")


def test_year_without_any_image_stops():
    with pytest.raises(DownloadError, match="No MODIS images found for h24v05 in 2016"):
        data.find_images(SimpleNamespace(search=lambda **_: SimpleNamespace(items=lambda: [])), "h24v05")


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


def test_07_changed_map_settings_use_a_new_folder(tmp_path, monkeypatch):
    first = data.map_path(tmp_path, 74, 31)
    assert first != data.map_path(tmp_path, 31, 74)
    monkeypatch.setattr(data, "MAP_VERSION", 99)
    assert first != data.map_path(tmp_path, 74, 31)


def test_08_too_large_a_download_stops_before_it_starts(item, tmp_path):
    copies = [_item(ID[:-1] + str(i), item.assets) for i in range(5)]
    one = data._expected_bytes(item)
    budget = data.Budget(3 * one / 1e9)
    with pytest.raises(CityHeatError, match="--max-gb"):
        list(data.load_images(copies, tmp_path, budget))
    assert budget.used == 0 and list(tmp_path.iterdir()) == []


def test_08_limit_also_holds_during_the_download():
    budget = data.Budget(1e-6)
    budget.add(900)
    with pytest.raises(CityHeatError, match="limit"):
        budget.add(200)
    assert budget.used == 900


def _town(folder, name="Mine"):
    path = folder / "town.toml"
    path.write_text(f'[[city]]\nname = "{name}"\nlon = 1.0\nlat = 2.0\n')
    return str(path)


def test_08_limit_of_the_command_line_is_2_gb(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(data, "Budget", lambda gb: seen.append(gb))
    monkeypatch.setattr(data, "open_catalog", lambda: (_ for _ in ()).throw(CityHeatError("stop here")))
    assert cli.main(["run", _town(tmp_path), "--out", str(tmp_path)]) == 1 and seen == [2.0]


def test_first_result_is_never_overwritten(tmp_path, monkeypatch, capsys):
    """The study runs once. A second run must stop before it downloads anything."""
    monkeypatch.setattr(data, "open_catalog", lambda: pytest.fail("the run went on"))
    monkeypatch.setattr(cli, "code_commit", lambda: "A")
    (tmp_path / "study.json").write_text("first")
    assert cli.main(["run", "--out", str(tmp_path)]) == 1
    assert "already exists" in capsys.readouterr().err and (tmp_path / "study.json").read_text() == "first"


@pytest.mark.parametrize("name", ["sialkot", "Lahore", "file"])
def test_46_study_city_cannot_be_run_alone_before_the_study(tmp_path, monkeypatch, capsys, name):
    """It would show temperatures of the study too early."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "study.json").touch()  # left by a run that was killed: not a result
    monkeypatch.setattr(data, "open_catalog", lambda: pytest.fail("the run went on"))
    assert cli.main(["run", _town(tmp_path, "sialkot") if name == "file" else name, "--out", str(tmp_path / "other")]) == 1
    assert "--masks-only" in capsys.readouterr().err and not (tmp_path / "other").exists()


def test_46_study_city_can_be_run_after_the_study_and_its_areas_always(tmp_path, monkeypatch, capsys):
    def stop():
        raise CityHeatError("reached the catalog")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(data, "open_catalog", stop)
    for command in (["run", "sialkot", "--masks-only"], ["run", "sialkot"]):
        assert cli.main(command) == 1 and "reached the catalog" in capsys.readouterr().err
        (tmp_path / "results").mkdir(exist_ok=True)
        (tmp_path / "results" / "study.json").write_text("{}")


@pytest.mark.parametrize("commit", [None, "abc-dirty"])
def test_47_study_needs_code_that_can_be_named(tmp_path, monkeypatch, capsys, commit):
    monkeypatch.setattr(data, "open_catalog", lambda: pytest.fail("the run went on"))
    monkeypatch.setattr(cli, "code_commit", lambda: commit)
    assert cli.main(["run", "--out", str(tmp_path)]) == 1
    assert "commit" in capsys.readouterr().err and not list(tmp_path.iterdir())


def test_two_processes_never_share_a_temporary_file(tmp_path, monkeypatch):
    real, names = np.savez_compressed, []
    monkeypatch.setattr(np, "savez_compressed", lambda path, **arrays: (names.append(path), real(path, **arrays)))
    for process in (1, 2):
        monkeypatch.setattr(data.os, "getpid", lambda: process)
        data._save(tmp_path / "+31+074.npz", x=np.zeros(3))
    assert len(set(names)) == 2 and [p.name for p in tmp_path.iterdir()] == ["+31+074.npz"]


def test_cache_that_cannot_be_written_is_named(item, tmp_path):
    (tmp_path / "notes").write_text("x")
    with pytest.raises(CityHeatError, match="Cannot save .*notes"):
        data.fetch_item(item, tmp_path / "notes", data.Budget(2))


@pytest.mark.parametrize("lon", [179.9, -179.9])
def test_city_at_the_180_degree_line_stops(tmp_path, lon):
    with pytest.raises(CityHeatError, match="180"):
        data.load_maps(None, Grid(lon, -16.8), tmp_path, data.Budget(2))


@pytest.mark.parametrize("kind", ["file", "read-only folder"])
def test_bad_output_folder_stops_at_the_start(tmp_path, monkeypatch, capsys, kind):
    monkeypatch.setattr(data, "open_catalog", lambda: pytest.fail("the run went on"))
    monkeypatch.setattr(cli, "code_commit", lambda: "A")
    out = tmp_path / "out"
    out.write_text("notes") if kind == "file" else out.mkdir(mode=0o500)
    assert cli.main(["run", "--out", str(out)]) == 1
    assert "Cannot write" in capsys.readouterr().err


def test_commit_of_the_code(tmp_path):
    def git(*args):
        return subprocess.run(["git", "-C", tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True, text=True).stdout.strip()
    code = tmp_path / "code.py"
    code.write_text("a")
    assert cli.code_commit(code) is None  # no git
    git("init")
    assert cli.code_commit(code) is None  # installed inside someone else's project
    git("add", "-A")
    git("commit", "-m", "add")
    git("tag", "v1")
    assert cli.code_commit(code) == git("rev-parse", "HEAD")
    code.write_text("b")
    assert cli.code_commit(code) == git("rev-parse", "HEAD") + "-dirty"


def test_11_only_the_2021_map_is_used():
    ids = ["ESA_WorldCover_10m_2020_v100_N30E072", "ESA_WorldCover_10m_2021_v200_N30E072"]
    assert [i.id for i in data.choose_worldcover([_item(i) for i in ids])] == ids[1:]


def test_season():
    days = s.season_days(2016)
    assert (days[0], days[-1], len(days)) == (date(2016, 5, 1), date(2016, 6, 30), 61)
    left = s.season_days(2020)
    assert len(left) == 50 and {date(2020, 5, 14), date(2020, 5, 26)} < set(left)
    assert not {date(2020, 5, 15) + timedelta(i) for i in range(11)} & set(left)
    assert list(s.YEARS) == list(range(2016, 2023))


def test_unknown_city_gives_exit_code_1(capsys):
    assert cli.main(["run", "atlantis"]) == 1
    assert "STOPPED: No city 'atlantis'" in capsys.readouterr().err


@pytest.mark.parametrize("text", ["city = []", "name = 'x'", "[[city]]\nname = 'x'", "[[city]]\nname = 'x'\nlon = 1\nlat = 1\nheight = 3", "not toml",
                                  "[[city]]\nname = 'x'\nlon = 200.0\nlat = 1.0", "[[city]]\nname = 'x'\nlon = 1.0\nlat = 95.0",
                                  "[[city]]\nname = 'a/b'\nlon = 1.0\nlat = 1.0", "[[city]]\nname = 5\nlon = 1.0\nlat = 1.0", "[[city]]\nname = ''\nlon = 1.0\nlat = 1.0"])
def test_bad_settings_stop(tmp_path, text):
    path = tmp_path / "x.toml"
    path.write_text(text)
    with pytest.raises(CityHeatError):
        load_cities(path)


def test_cities_by_name_or_file(tmp_path):
    path = tmp_path / "mine.toml"
    path.write_text("[[city]]\nname = 'Mine'\nlon = 1.0\nlat = 2.0\n")
    assert [c.name for c in pick_cities(["LAHORE", str(path)])] == ["Lahore", "Mine"]
    assert pick_cities([str(path)]) == [City("Mine", 1.0, 2.0)] and fake.CITY.seen is False
