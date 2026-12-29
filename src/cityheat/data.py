"""Download maps and MODIS images, keep a local copy, and stop on any failure."""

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
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.windows import Window

from . import CityHeatError, DownloadError
from . import settings as s
from .analysis import Image
from .grid import EARTH_R, TILE_M, TILE_PIXELS, Grid
from .masks import Maps

CATALOG = "https://planetarycomputer.microsoft.com/api/stac/v1"
COLLECTION = "modis-11A1-061"
WORLDCOVER = "_2021_v200_"
CLASSES = {"built": 50, "crop": 40, "water": 80}
SATELLITE = {"MOD11A1": "Terra", "MYD11A1": "Aqua"}
LAYERS = {"day": ("LST_Day_1km", "QC_Day"), "night": ("LST_Night_1km", "QC_Night")}
LST_TYPE, QC_TYPE = np.uint16, np.uint8
FILE_HEADER_BYTES = 32_768
# Maps are saved in squares of 1 degree: land cover in blocks of 8 x 8 pixels (80 m), height in blocks of 4 x 4 (360 m).
COVER_PIXELS, COVER_BLOCK = 12_000, 8
HEIGHT_PIXELS, HEIGHT_BLOCK = 1_200, 4
MAP_VERSION = 1  # raise when the content of saved map squares changes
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


def _save(path: Path, **arrays: np.ndarray) -> None:
    """Write to a temporary name first, so a stopped run never leaves half a file."""
    temp = path.with_suffix(f".{os.getpid()}.tmp.npz")  # two processes may save the same map
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(temp, **arrays)
        os.replace(temp, path)
    except OSError as e:
        raise CityHeatError(f"Cannot save {path}: {e}") from e


def _load(path: Path, *names: str) -> list[np.ndarray]:
    try:
        with np.load(path) as saved:
            return [saved[name] for name in names]
    except Exception as e:  # a damaged file can fail in many ways
        raise CityHeatError(f"Cannot read the saved file {path} ({type(e).__name__}: {e}). Delete it and run again.") from e


def _window_bytes(src, window: Window) -> int:
    """Compressed size of the blocks that a window touches."""
    block_h, block_w = src.block_shapes[0]
    total = FILE_HEADER_BYTES
    for i in range(int(window.row_off) // block_h, (int(window.row_off + window.height) - 1) // block_h + 1):
        for j in range(int(window.col_off) // block_w, (int(window.col_off + window.width) - 1) // block_w + 1):
            size = src.get_tag_item(f"BLOCK_SIZE_{j}_{i}", "TIFF", bidx=1)
            total += int(size) if size else block_h * block_w * np.dtype(src.dtypes[0]).itemsize
    return total


def _open(item, asset: str):
    return rasterio.open(planetary_computer.sign(item.assets[asset].href))


def _whole(src) -> Window:
    return Window(0, 0, src.width, src.height)


# --- MODIS ---


def image_path(root: Path, item) -> Path:
    return root / "modis" / f"{item.id}.npz"


def _check_tile(src, tile: str, layer: str) -> None:
    """The file must be the tile that its name says."""
    left, top = (int(tile[1:3]) - 18) * TILE_M, (9 - int(tile[4:6])) * TILE_M
    if src.shape != (TILE_PIXELS, TILE_PIXELS) or abs(src.bounds.left - left) > 1 or abs(src.bounds.top - top) > 1:
        raise ValueError(f"this is not tile {tile}")
    if src.dtypes[0] != (LST_TYPE if layer.startswith("LST") else QC_TYPE).__name__:
        raise ValueError(f"unexpected number type {src.dtypes[0]}")


def _read_layer(item, layer: str, budget: Budget) -> np.ndarray:
    try:
        with _open(item, layer) as src:
            _check_tile(src, read_name(item.id).tile, layer)
            budget.add(_window_bytes(src, _whole(src)))
            return src.read(1)
    except CityHeatError:
        raise
    except Exception as e:  # any failure must name the file
        raise DownloadError(f"{item.id}, layer {layer}: {type(e).__name__}: {e}") from e


def fetch_item(item, root: Path, budget: Budget) -> None:
    with rasterio.Env(**GDAL):
        _save(image_path(root, item), **{layer: _read_layer(item, layer, budget) for pair in LAYERS.values() for layer in pair})


def _expected_bytes(item) -> int:
    total = 0
    for pair in LAYERS.values():
        for layer in pair:
            try:
                with rasterio.Env(**GDAL), _open(item, layer) as src:
                    total += _window_bytes(src, _whole(src))
            except Exception as e:
                raise DownloadError(f"{item.id}, layer {layer}: {type(e).__name__}: {e}") from e
    return total


def _all(job, things: list) -> None:
    """Run the downloads side by side. The first failure stops everything."""
    pool = ThreadPoolExecutor(8)
    try:
        for _ in pool.map(job, things):
            pass
    finally:
        pool.shutdown(cancel_futures=True)


def load_images(items: list, root: Path, budget: Budget) -> Iterator[Image]:
    """Download what is missing, then give the images one by one."""
    todo = [i for i in items if not image_path(root, i).exists()]
    if todo:
        budget.check(_expected_bytes(todo[0]) * len(todo))
    _all(lambda item: fetch_item(item, root, budget), todo)
    for item in items:
        name = read_name(item.id)
        for time, layers in LAYERS.items():
            yield Image(name.satellite, time, name.day, name.tile, *_load(image_path(root, item), *layers))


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


def _tile_middle(tile: str) -> list[float]:
    """A very small box in the middle of a tile."""
    lat = (8.5 - int(tile[4:6])) * TILE_M / EARTH_R
    lon = np.degrees((int(tile[1:3]) - 17.5) * TILE_M / (EARTH_R * np.cos(lat)))
    lat = np.degrees(lat)
    return [float(v) for v in (lon - 0.01, lat - 0.01, lon + 0.01, lat + 0.01)]


def find_images(catalog, tile: str) -> list:
    items = []
    for year in s.YEARS:
        days = s.season_days(year)
        # One day more on each side: catalog times are in UTC. choose_items keeps only the right days.
        period = f"{days[0] - timedelta(1)}/{days[-1] + timedelta(1)}"
        found = _search(catalog, f"MODIS {year}", collections=[COLLECTION], bbox=_tile_middle(tile), datetime=period)
        chosen = choose_items(found, tile, set(days))
        if not chosen:
            raise DownloadError(f"No MODIS images found for {tile} in {year}")
        items += chosen
    return items


# --- Maps ---


def choose_worldcover(items: list) -> list:
    """The 2021 map only. A search also returns the 2020 one."""
    return [i for i in items if WORLDCOVER in i.id]


def map_path(root: Path, lon: int, lat: int) -> Path:
    return root / f"maps{WORLDCOVER}{MAP_VERSION}" / f"{lat:+03d}{lon:+04d}.npz"


def _covering(items: list, lon: int, lat: int):
    """The file that holds the square with this south-west corner, or None (open sea has no file)."""
    x, y = lon + 0.5, lat + 0.5
    return next((i for i in items if i.bbox[0] <= x <= i.bbox[2] and i.bbox[1] <= y <= i.bbox[3]), None)


def _blocks(values: np.ndarray, size: int) -> np.ndarray:
    n = values.shape[0] // size
    return values.reshape(n, size, n, size)


def _read_cover(item, lon: int, lat: int, budget: Budget) -> dict[str, np.ndarray]:
    """How many pixels of each class are in each block."""
    with _open(item, "map") as src:
        window = Window(round((lon - src.bounds.left) * COVER_PIXELS), round((src.bounds.top - lat - 1) * COVER_PIXELS), COVER_PIXELS, COVER_PIXELS)
        budget.add(_window_bytes(src, window))
        blocks = _blocks(src.read(1, window=window), COVER_BLOCK)
    counts = {name: (blocks == code).sum((1, 3)) for name, code in CLASSES.items()}
    return {k: v.astype(np.uint8) for k, v in (counts | {"known": (blocks != 0).sum((1, 3))}).items()}


def _read_height(item, budget: Budget) -> np.ndarray:
    # shortcut: the height file starts half a pixel (45 m) off the degree line. Fine for a 100 m rule on 1 km cells.
    with _open(item, "data") as src:
        budget.add(_window_bytes(src, _whole(src)))
        return _blocks(src.read(1, out_shape=(HEIGHT_PIXELS, HEIGHT_PIXELS)), HEIGHT_BLOCK).mean((1, 3)).astype(np.float32)


def fetch_square(cover, height, root: Path, lon: int, lat: int, budget: Budget) -> None:
    try:
        with rasterio.Env(**GDAL):
            _save(map_path(root, lon, lat), height=_read_height(height, budget), **_read_cover(cover, lon, lat, budget))
    except CityHeatError:
        raise
    except Exception as e:
        raise DownloadError(f"Map {cover.id} or {height.id}: {type(e).__name__}: {e}") from e


def _average(data: np.ndarray, transform, grid: Grid) -> np.ndarray:
    out = np.full(grid.shape, np.nan, dtype=np.float32)
    reproject(data.astype(np.float32), out, src_transform=transform, src_crs="EPSG:4326", src_nodata=np.nan,
              dst_transform=grid.transform, dst_crs=grid.crs, dst_nodata=np.nan, resampling=Resampling.average)
    return out


def load_maps(catalog, grid: Grid, root: Path, budget: Budget) -> Maps:
    west, south, east, north = transform_bounds(grid.crs, "EPSG:4326", *grid.bounds, densify_pts=51)
    if west >= east:
        raise CityHeatError(f"The area around lon {grid.lon}, lat {grid.lat} crosses the 180 degree line. Not supported yet.")
    west, south, east, north = int(np.floor(west)), int(np.floor(south)), int(np.ceil(east)), int(np.ceil(north))
    squares = [(lon, lat) for lat in range(south, north) for lon in range(west, east)]
    missing = [q for q in squares if not map_path(root, *q).exists()]
    if missing:
        box = (west + 0.01, south + 0.01, east - 0.01, north - 0.01)
        covers = choose_worldcover(_search(catalog, "WorldCover", collections=["esa-worldcover"], bbox=box))
        heights = _search(catalog, "Copernicus DEM", collections=["cop-dem-glo-90"], bbox=box)
        found = [(_covering(covers, *q), _covering(heights, *q), q) for q in missing]
        if gaps := [q for c, h, q in found if (c is None) != (h is None)]:
            raise DownloadError(f"Only one of the two maps exists for these squares (lon, lat): {gaps}")
        _all(lambda f: fetch_square(f[0], f[1], root, *f[2], budget), [f for f in found if f[0] is not None])

    layers = {}
    for name in (*CLASSES, "height"):
        n = HEIGHT_PIXELS // HEIGHT_BLOCK if name == "height" else COVER_PIXELS // COVER_BLOCK
        whole = np.full(((north - south) * n, (east - west) * n), np.nan, np.float32)
        for lon, lat in squares:
            path = map_path(root, lon, lat)
            if not path.exists():
                continue  # open sea: stays without data, so its cells never count
            if name == "height":
                (values,) = _load(path, "height")
            else:
                count, known = _load(path, name, "known")
                values = np.where(known > 0, count / np.maximum(known, 1), np.nan)
            whole[(north - 1 - lat) * n:(north - lat) * n, (lon - west) * n:(lon - west + 1) * n] = values
        layers[name] = _average(whole, from_origin(west, north, 1 / n, 1 / n), grid)
    return Maps(**layers)
