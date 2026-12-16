"""扫描检查目录：按序列分组并识别 Mosaic。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import pydicom

from .mosaic import grid_size, is_mosaic, n_images_in_mosaic

DICOMDIR_SOP_CLASS = "1.2.840.10008.1.3.10"


@dataclass
class SeriesInfo:
    series_uid: str
    number: int
    description: str
    modality: str
    manufacturer: str
    patient_id: str
    patient_name: str
    study_uid: str
    study_date: str
    study_description: str
    files: list = field(default_factory=list)          # [(Path, sort_key, is_mosaic)]
    n_slices: int = 0                                   # Mosaic 每张包含的层数
    tile_shape: tuple = (0, 0)
    mosaic_shape: tuple = (0, 0)

    @property
    def mosaic_files(self) -> list:
        return [f for f in self.files if f[2]]

    @property
    def is_mosaic(self) -> bool:
        return bool(self.mosaic_files) and self.n_slices > 0

    @property
    def n_times(self) -> int:
        return len(self.mosaic_files)

    @property
    def estimated_output(self) -> int:
        return self.n_times * self.n_slices if self.is_mosaic else len(self.files)

    @property
    def display_name(self) -> str:
        return f"S{self.number:04d} {self.description}".strip()


@dataclass
class ScanResult:
    root: Path
    series: list                 # [SeriesInfo]，按检查、序列号排序
    n_files: int
    n_dicom: int
    n_skipped: int
    source: Path | None = None   # 从压缩包导入时为 .zip 路径，root 是它解压出的临时目录

    @property
    def origin(self) -> Path:
        """用户选的位置：文件夹或压缩包。用于显示、默认输出与最近记录。"""
        return self.source or self.root

    @property
    def mosaic_series(self) -> list:
        return [s for s in self.series if s.is_mosaic]

    @property
    def patients(self) -> list:
        return sorted({s.patient_id for s in self.series if s.patient_id})

    @property
    def study_dates(self) -> list:
        return sorted({s.study_date for s in self.series if s.study_date})


class Cancelled(Exception):
    pass


def _s(v) -> str:
    return "" if v is None else str(v).strip()


def fmt_date(d: str) -> str:
    """DICOM 日期 20261029 -> 2026-10-29；其它格式原样返回。"""
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) == 8 and d.isdigit() else d


def _int(v, default=0) -> int:
    try:
        return int(float(str(v)))
    except (TypeError, ValueError):
        return default


def list_files(root: Path) -> list:
    out = []
    for r, _dirs, files in os.walk(root):
        for f in files:
            out.append(Path(r) / f)
    out.sort()
    return out


def scan(root: str | Path,
         progress: Callable[[int, int], None] | None = None,
         cancelled: Callable[[], bool] | None = None) -> ScanResult:
    root = Path(root)
    files = list_files(root)
    total = len(files)
    groups: dict = {}
    n_dicom = n_skipped = 0
    for i, p in enumerate(files):
        if cancelled and cancelled():
            raise Cancelled()
        if progress and (i % 50 == 0 or i == total - 1):
            progress(i + 1, total)
        try:
            ds = pydicom.dcmread(p, stop_before_pixels=True, force=True)
            sop_class = _s(ds.get("SOPClassUID"))
            if sop_class == DICOMDIR_SOP_CLASS or "SeriesInstanceUID" not in ds \
                    or "SOPInstanceUID" not in ds:
                raise ValueError("not an image")
        except Exception:
            n_skipped += 1
            continue
        n_dicom += 1
        uid = _s(ds.SeriesInstanceUID)
        s = groups.get(uid)
        if s is None:
            s = groups[uid] = SeriesInfo(
                series_uid=uid,
                number=_int(ds.get("SeriesNumber")),
                description=_s(ds.get("SeriesDescription")) or _s(ds.get("ProtocolName")),
                modality=_s(ds.get("Modality")),
                manufacturer=_s(ds.get("Manufacturer")),
                patient_id=_s(ds.get("PatientID")),
                patient_name=_s(ds.get("PatientName")),
                study_uid=_s(ds.get("StudyInstanceUID")),
                study_date=_s(ds.get("StudyDate")),
                study_description=_s(ds.get("StudyDescription")),
            )
        mosaic = is_mosaic(ds)
        if mosaic and not s.n_slices:
            n = n_images_in_mosaic(ds)
            if n:
                m = grid_size(n)
                rows, cols = _int(ds.get("Rows")), _int(ds.get("Columns"))
                s.n_slices = n
                s.mosaic_shape = (rows, cols)
                s.tile_shape = (rows // m, cols // m)
        key = (_int(ds.get("AcquisitionNumber")), _int(ds.get("InstanceNumber")), str(p))
        s.files.append((p, key, mosaic))

    series = list(groups.values())
    for s in series:
        s.files.sort(key=lambda f: f[1])
    series.sort(key=lambda s: (s.patient_id, s.study_date, s.study_uid, s.number, s.description))
    return ScanResult(root, series, total, n_dicom, n_skipped)
