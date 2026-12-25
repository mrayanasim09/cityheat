"""Download maps and MODIS images, keep a local copy, and stop on any failure."""

import hashlib
import json
import os
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import planetary_computer
import pystac_client
import rasterio
from rasterio.merge import merge
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.windows import Window, from_bounds

from . import CityHeatError, DownloadError
from . import settings as s
from .analysis import Image
from .grid import Grid
from .masks import Maps
from .settings import City

CATALOG = "https://planetarycomputer.microsoft.com/api/stac/v1"
COLLECTION = "modis-11A1-061"
WORLDCOVER = "_2021_v200_"
CLASSES = {"built": 50, "crop": 40, "water": 80}
MAP_DEGREES = 1 / 3000  # about 40 m
SATELLITE = {"MOD11A1": "Terra", "MYD11A1": "Aqua"}
LAYERS = {"day": ("LST_Day_1km", "QC_Day"), "night": ("LST_Night_1km", "QC_Night")}
FILE_HEADER_BYTES = 32_768
CACHE_VERSION = 1  # raise when the content of saved files changes
GDAL = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_TIMEOUT": "60",
        "GDAL_HTTP_MAX_RETRY": "4", "GDAL_HTTP_RETRY_DELAY": "2"}


class Budget:
    """Counts downloaded bytes and stops at the limit."""

    def __init__(self, limit_gb: float):
        self.limit = limit_gb * 1e9
        self.used = 0
        self._lock = threading.Lock()

    def check(self, extra: int) -> None:
        if self.used + extra > self.limit:
            raise CityHeatError(
                f"This needs about {(self.used + extra) / 1e9:.1f} GB, over the limit of {self.limit / 1e9:.1f} GB. "
                "Run again with a higher --max-gb if that is fine."
            )

    def add(self, size: int) -> None:
        with self._lock:
            self.check(size)
            self.used += size


@dataclass(frozen=True)
class Name:
    """The parts of an ID like MOD11A1.A2020146.h24v05.061.2021010235047."""

    satellite: str
    day: date
    tile: str
    made: str


def read_name(item_id: str) -> Name | None:
    """None if this is another product, such as the 8-day one."""
    parts = item_id.split(".")
    if parts[0] not in SATELLITE:
        return None
    try:
        day = datetime.strptime(parts[1], "A%Y%j").date()
        return Name(SATELLITE[parts[0]], day, parts[2], parts[4])
    except (IndexError, ValueError) as e:
        raise DownloadError(f"Cannot read the date in satellite file name '{item_id}'") from e


def choose_items(items: list, tile: str, days: set[date]) -> list:
    """One item for each satellite and day: the newest version."""
    best: dict = {}
    for item in items:
        name = read_name(item.id)
        if name is None or name.tile != tile or name.day not in days:
            continue
        key = (name.day, name.satellite)
        if key not in best or name.made > read_name(best[key].id).made:
            best[key] = item
    return [best[k] for k in sorted(best)]


def cache_folder(root: Path, city: City) -> Path:
    """Saved files depend on the place and the grid. A change gives a new folder."""
    key = json.dumps([city.lon, city.lat, s.GRID_CELLS, s.CELL_M, COLLECTION, WORLDCOVER, MAP_DEGREES, CACHE_VERSION])
    return root / f"{city.name.lower().replace(' ', '-')}-{hashlib.sha256(key.encode()).hexdigest()[:12]}"


def _save(path: Path, **arrays: np.ndarray) -> None:
    """Write to a temporary name first, so a stopped run never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp.npz")
    np.savez_compressed(temp, **arrays)
    os.replace(temp, path)


def _window(src, grid: Grid) -> Window:
    bounds = transform_bounds(grid.crs, src.crs, *grid.bounds, densify_pts=51)
    window = from_bounds(*bounds, transform=src.transform)
    row, col = int(window.row_off) - 1, int(window.col_off) - 1
    window = Window(col, row, int(window.width) + 4, int(window.height) + 4)
    return window.intersection(Window(0, 0, src.width, src.height))


def _window_bytes(src, window: Window) -> int:
    """Compressed size of the blocks that a window touches."""
    block_h, block_w = src.block_shapes[0]
    total = FILE_HEADER_BYTES
    for i in range(int(window.row_off) // block_h, (int(window.row_off + window.height) - 1) // block_h + 1):
        for j in range(int(window.col_off) // block_w, (int(window.col_off + window.width) - 1) // block_w + 1):
            size = src.get_tag_item(f"BLOCK_SIZE_{j}_{i}", "TIFF", bidx=1)
            total += int(size) if size else block_h * block_w * np.dtype(src.dtypes[0]).itemsize
    return total


def _read_layer(item, layer: str, grid: Grid, budget: Budget) -> np.ndarray:
    try:
        with rasterio.open(planetary_computer.sign(item.assets[layer].href)) as src:
            window = _window(src, grid)
            budget.add(_window_bytes(src, window))
            data = src.read(1, window=window)
            # 0 is "no data" in the temperature layer. In the QC layer 255 is a failed pixel.
            fill = 0 if layer.startswith("LST") else 255
            out = np.full(grid.shape, fill, dtype=data.dtype)
            reproject(data, out, src_transform=src.window_transform(window), src_crs=src.crs, dst_transform=grid.transform,
                      dst_crs=grid.crs, resampling=Resampling.nearest, dst_nodata=fill, init_dest_nodata=True)
            return out
    except CityHeatError:
        raise
    except Exception as e:  # any failure must name the file
        raise DownloadError(f"{item.id}, layer {layer}: {type(e).__name__}: {e}") from e


def fetch_item(item, folder: Path, grid: Grid, budget: Budget) -> Path:
    path = folder / f"{item.id}.npz"
    if not path.exists():
        with rasterio.Env(**GDAL):
            _save(path, **{layer: _read_layer(item, layer, grid, budget) for pair in LAYERS.values() for layer in pair})
    return path


def _expected_bytes(item, grid: Grid) -> int:
    total = 0
    for pair in LAYERS.values():
        for layer in pair:
            try:
                with rasterio.Env(**GDAL), rasterio.open(planetary_computer.sign(item.assets[layer].href)) as src:
                    total += _window_bytes(src, _window(src, grid))
            except Exception as e:
                raise DownloadError(f"{item.id}, layer {layer}: {type(e).__name__}: {e}") from e
    return total


def load_images(items: list, folder: Path, grid: Grid, budget: Budget) -> Iterator[Image]:
    """Download what is missing, then give the images one by one."""
    todo = [i for i in items if not (folder / f"{i.id}.npz").exists()]
    if todo:
        budget.check(_expected_bytes(todo[0], grid) * len(todo))
    pool = ThreadPoolExecutor(8)
    try:
        for _ in pool.map(lambda item: fetch_item(item, folder, grid, budget), todo):
            pass
    finally:
        pool.shutdown(cancel_futures=True)
    for item in items:
        name = read_name(item.id)
        with np.load(folder / f"{item.id}.npz") as saved:
            for time, (lst, qc) in LAYERS.items():
                yield Image(name.satellite, time, name.day, saved[lst], saved[qc])


def open_catalog():
    try:
        return pystac_client.Client.open(CATALOG, timeout=60)
    except Exception as e:
        raise DownloadError(f"Cannot open the data catalog {CATALOG}: {e}") from e


def _search(catalog, what: str, **query) -> list:
    try:
        return list(catalog.search(**query).items())
    except Exception as e:
        raise DownloadError(f"Search for {what} failed: {type(e).__name__}: {e}") from e


def find_images(catalog, city: City, tile: str) -> list:
    items = []
    for year in city.years:
        days = city.days(year)
        # One day more on each side: catalog times are in UTC. choose_items keeps only the right days.
        period = f"{days[0] - timedelta(1)}/{days[-1] + timedelta(1)}"
        point = [city.lon - 0.01, city.lat - 0.01, city.lon + 0.01, city.lat + 0.01]
        found = _search(catalog, f"MODIS {year}", collections=[COLLECTION], bbox=point, datetime=period)
        chosen = choose_items(found, tile, set(days))
        if not chosen:
            raise DownloadError(f"No MODIS images found for {year}")
        items += chosen
    return items


def _mosaic(items: list, asset: str, bounds: tuple, budget: Budget, res: float | None, nodata: float):
    sources = []
    try:
        for item in items:
            sources.append(rasterio.open(planetary_computer.sign(item.assets[asset].href)))
        data, transform = merge(sources, bounds=bounds, res=res, nodata=nodata)
        budget.add(data.nbytes)  # uncompressed, so this is more than was really downloaded
        return data[0], transform
    except CityHeatError:
        raise
    except Exception as e:
        raise DownloadError(f"Map {', '.join(i.id for i in items)}: {type(e).__name__}: {e}") from e
    finally:
        for src in sources:
            src.close()


def _average(data: np.ndarray, transform, grid: Grid) -> np.ndarray:
    out = np.full(grid.shape, np.nan, dtype=np.float32)
    reproject(data.astype(np.float32), out, src_transform=transform, src_crs="EPSG:4326", src_nodata=np.nan,
              dst_transform=grid.transform, dst_crs=grid.crs, dst_nodata=np.nan, resampling=Resampling.average)
    return out


def choose_worldcover(items: list) -> list:
    """The 2021 map only. A search also returns the 2020 one."""
    return [i for i in items if WORLDCOVER in i.id]


def load_maps(catalog, city: City, grid: Grid, folder: Path, budget: Budget) -> Maps:
    path = folder / "maps.npz"
    if not path.exists():
        west, south, east, north = transform_bounds(grid.crs, "EPSG:4326", *grid.bounds, densify_pts=51)
        box = (np.floor(west * 100) / 100, np.floor(south * 100) / 100, np.ceil(east * 100) / 100, np.ceil(north * 100) / 100)
        cover_items = choose_worldcover(_search(catalog, "WorldCover", collections=["esa-worldcover"], bbox=box))
        height_items = _search(catalog, "Copernicus DEM", collections=["cop-dem-glo-90"], bbox=box)
        if not cover_items or not height_items:
            raise DownloadError(f"No land-cover or height map found around {city.name}")
        with rasterio.Env(**GDAL):
            cover, cover_tf = _mosaic(cover_items, "map", box, budget, MAP_DEGREES, 0)
            height, height_tf = _mosaic(height_items, "data", box, budget, None, np.nan)
        layers = {name: _average(np.where(cover == 0, np.nan, cover == code), cover_tf, grid) for name, code in CLASSES.items()}
        _save(path, height=_average(height, height_tf, grid), **layers)
    with np.load(path) as saved:
        return Maps(**{k: saved[k] for k in ("built", "crop", "water", "height")})
