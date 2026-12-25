"""The 1 km grid around a city, and which MODIS pixel each cell takes."""

from dataclasses import dataclass
from functools import cached_property

import numpy as np
from rasterio.transform import Affine, from_origin
from rasterio.warp import transform

from .settings import CELL_M, GRID_CELLS

# MODIS sinusoidal grid
EARTH_R = 6371007.181
TILE_M = 1111950.5197
TILE_PIXELS = 1200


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
    def _cell_centres(self) -> tuple[np.ndarray, np.ndarray]:
        rows, cols = np.mgrid[: self.n, : self.n]
        return self.transform * (cols + 0.5, rows + 0.5)

    @cached_property
    def km_from_centre(self) -> np.ndarray:
        x, y = self._cell_centres
        return np.hypot(x - self.centre[0], y - self.centre[1]) / 1000

    @cached_property
    def _tile_position(self) -> tuple[np.ndarray, np.ndarray]:
        """Position in the world grid of MODIS tiles: 24.5 is the middle of h24."""
        x, y = self._cell_centres
        lon, lat = (np.radians(v).reshape(self.shape) for v in transform(self.crs, "EPSG:4326", x.ravel(), y.ravel()))
        return EARTH_R * lon * np.cos(lat) / TILE_M + 18, 9 - EARTH_R * lat / TILE_M

    def modis_tiles(self, mask: np.ndarray) -> set[str]:
        """Names of the MODIS tiles that the masked cells fall in."""
        h, v = self._tile_position
        return {f"h{int(a):02d}v{int(b):02d}" for a, b in set(zip(h[mask] // 1, v[mask] // 1))}

    def tile_pixels(self, tile: str) -> np.ndarray:
        """For each cell, the flat number of its pixel in this tile, or -1 outside the tile."""
        h, v = self._tile_position
        col = np.floor((h - int(tile[1:3])) * TILE_PIXELS).astype(int)
        row = np.floor((v - int(tile[4:6])) * TILE_PIXELS).astype(int)
        inside = (row >= 0) & (row < TILE_PIXELS) & (col >= 0) & (col < TILE_PIXELS)
        return np.where(inside, row * TILE_PIXELS + col, -1)
