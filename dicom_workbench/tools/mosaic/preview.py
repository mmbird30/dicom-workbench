"""预览：读取 Mosaic 并生成 8 位显示图像。"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pydicom

from ...core.csa import read_csa_image
from ...core.mosaic import MosaicGeometry, geometry


@dataclass
class MosaicPreview:
    mosaic: np.ndarray            # uint8 显示图
    geo: MosaicGeometry
    raw: np.ndarray

    def tile(self, k: int) -> np.ndarray:
        rb, cb = divmod(k, self.geo.grid)
        g = self.geo
        return self.mosaic[rb * g.tile_rows:(rb + 1) * g.tile_rows,
                           cb * g.tile_cols:(cb + 1) * g.tile_cols]

    def tile_rect(self, k: int):
        """(x, y, w, h)，大图像素坐标"""
        rb, cb = divmod(k, self.geo.grid)
        g = self.geo
        return cb * g.tile_cols, rb * g.tile_rows, g.tile_cols, g.tile_rows


def to_uint8(arr: np.ndarray, lo: float | None = None, hi: float | None = None) -> np.ndarray:
    a = arr.astype(np.float32)
    if lo is None or hi is None:
        nz = a[a > a.min()] if np.any(a > a.min()) else a.ravel()
        lo, hi = (float(np.percentile(nz, 0.5)), float(np.percentile(nz, 99.5))) if nz.size else (0.0, 1.0)
    if hi <= lo:
        hi = lo + 1
    out = np.clip((a - lo) / (hi - lo) * 255.0, 0, 255)
    return np.ascontiguousarray(out.astype(np.uint8))


def load_mosaic(path) -> MosaicPreview:
    ds = pydicom.dcmread(path, force=True)
    geo = geometry(ds, read_csa_image(ds))
    raw = np.asarray(ds.pixel_array)
    return MosaicPreview(to_uint8(raw), geo, raw)
