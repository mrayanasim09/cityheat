"""The 1 km grid around a city, and which MODIS tile its cells fall in."""

from dataclasses import dataclass
from functools import cached_property

import numpy as np
from rasterio.transform import Affine, from_origin
from rasterio.warp import transform

from .settings import CELL_M, GRID_CELLS

# MODIS sinusoidal grid
_EARTH_R = 6371007.181
_TILE_M = 1111950.5197


@dataclass(frozen=True)
class Grid:
    lon: float
    lat: float
    n: int = GRID_CELLS

    @cached_property
    def crs(self) -> str:
        zone = min(int((self.lon + 180) // 6) + 1, 60)
        return f"EPSG:{(32700 if self.lat < 0 else 32600) + zone}"

    @cached_property
    def centre(self) -> tuple[float, float]:
        (x,), (y,) = transform("EPSG:4326", self.crs, [self.lon], [self.lat])
        return x, y

    @cached_property
    def transform(self) -> Affine:
        x, y = (round(v / CELL_M) * CELL_M for v in self.centre)
        half = self.n // 2 * CELL_M
        return from_origin(x - half, y + half, CELL_M, CELL_M)

    @property
    def shape(self) -> tuple[int, int]:
        return self.n, self.n

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        t = self.transform
        return t.c, t.f - self.n * CELL_M, t.c + self.n * CELL_M, t.f

    @cached_property
    def km_from_centre(self) -> np.ndarray:
        rows, cols = np.mgrid[: self.n, : self.n]
        x, y = self.transform * (cols + 0.5, rows + 0.5)
        return np.hypot(x - self.centre[0], y - self.centre[1]) / 1000

    def modis_tiles(self, mask: np.ndarray) -> set[str]:
        """Names of the MODIS tiles that the masked cells fall in."""
        rows, cols = np.nonzero(mask)
        x, y = self.transform * (cols + 0.5, rows + 0.5)
        lon, lat = (np.radians(v) for v in transform(self.crs, "EPSG:4326", x, y))
        h = (_EARTH_R * lon * np.cos(lat) + 18 * _TILE_M) // _TILE_M
        v = (9 * _TILE_M - _EARTH_R * lat) // _TILE_M
        return {f"h{int(a):02d}v{int(b):02d}" for a, b in set(zip(h, v))}
