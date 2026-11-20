"""Mosaic 识别、切图与层面几何计算。"""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass

import numpy as np

from .csa import read_csa_image

TAG_N_IMAGES_IN_MOSAIC = (0x0019, 0x100A)


def is_mosaic(ds) -> bool:
    it = ds.get("ImageType", [])
    if isinstance(it, str):
        it = it.split("\\")
    return any(str(x).upper() == "MOSAIC" for x in it)


def n_images_in_mosaic(ds, csa: dict | None = None) -> int | None:
    if TAG_N_IMAGES_IN_MOSAIC in ds:
        v = ds[TAG_N_IMAGES_IN_MOSAIC].value
        if isinstance(v, (bytes, bytearray)):
            if len(v) >= 2:
                n = struct.unpack_from("<H", v)[0]
                if n:
                    return n
        elif v not in (None, ""):
            try:
                n = int(v[0] if isinstance(v, (list, tuple)) else v)
                if n:
                    return n
            except (TypeError, ValueError):
                pass
    csa = read_csa_image(ds) if csa is None else csa
    vals = csa.get("NumberOfImagesInMosaic") or []
    if vals and vals[0]:
        return int(vals[0])
    return None


def grid_size(n_slices: int) -> int:
    return int(math.ceil(math.sqrt(n_slices)))


@dataclass
class MosaicGeometry:
    n_slices: int
    grid: int
    tile_rows: int
    tile_cols: int
    first_ipp: np.ndarray       # 第 1 层左上角体素中心的患者坐标
    normal: np.ndarray          # 层面法向（单位向量）
    spacing: float              # 层间距 mm
    acq_times: list             # 每层相对采集时间 ms（可能为空）

    def slice_position(self, k: int) -> np.ndarray:
        return self.first_ipp + self.normal * self.spacing * k


def _slice_normal(ds, csa: dict) -> np.ndarray:
    vals = csa.get("SliceNormalVector") or []
    if len(vals) >= 3 and all(v is not None for v in vals[:3]):
        n = np.array(vals[:3], dtype=float)
    else:
        iop = np.array(ds.ImageOrientationPatient, dtype=float)
        n = np.cross(iop[:3], iop[3:])
    return n / np.linalg.norm(n)


def _slice_spacing(ds) -> float:
    for kw in ("SpacingBetweenSlices", "SliceThickness"):
        v = ds.get(kw)
        if v not in (None, ""):
            return float(v)
    raise ValueError("缺少 SpacingBetweenSlices / SliceThickness，无法计算层位置")


def geometry(ds, csa: dict | None = None) -> MosaicGeometry:
    csa = read_csa_image(ds) if csa is None else csa
    n = n_images_in_mosaic(ds, csa)
    if not n:
        raise ValueError("无法获取 NumberOfImagesInMosaic")
    m = grid_size(n)
    md_rows, md_cols = int(ds.Rows), int(ds.Columns)
    if md_rows % m or md_cols % m:
        raise ValueError(f"Mosaic 尺寸 {md_rows}x{md_cols} 不能被 {m}x{m} 网格整除")
    rows, cols = md_rows // m, md_cols // m

    iop = np.array(ds.ImageOrientationPatient, dtype=float)
    row_dir, col_dir = iop[:3], iop[3:]
    row_spacing, col_spacing = (float(x) for x in ds.PixelSpacing)
    ipp_raw = np.array(ds.ImagePositionPatient, dtype=float)
    # Siemens 把 Mosaic 的 IPP 写成「按大图尺寸、同中心」的左上角，需平移回单层左上角
    first = (ipp_raw
             + col_dir * row_spacing * (md_rows - rows) / 2.0
             + row_dir * col_spacing * (md_cols - cols) / 2.0)
    times = [t for t in (csa.get("MosaicRefAcqTimes") or [])]
    return MosaicGeometry(n, m, rows, cols, first, _slice_normal(ds, csa), _slice_spacing(ds), times)


def tiles(arr: np.ndarray, geo: MosaicGeometry):
    """按网格切出每一层（视图，不复制）。"""
    for k in range(geo.n_slices):
        rb, cb = divmod(k, geo.grid)
        yield k, arr[rb * geo.tile_rows:(rb + 1) * geo.tile_rows,
                     cb * geo.tile_cols:(cb + 1) * geo.tile_cols]
