"""拆分 / 复制处理，支持进度回调与取消。"""
from __future__ import annotations

import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.sequence import Sequence
from pydicom.uid import ExplicitVRLittleEndian, generate_uid

from ...core.csa import TAG_CSA_IMAGE_HEADER, read_csa_image
from ...core.job import Job, JobResult
from ...core.mosaic import TAG_N_IMAGES_IN_MOSAIC, geometry, tiles
from ...core.scanner import Cancelled, ScanResult, SeriesInfo


@dataclass
class Options:
    order: str = "time"            # time: 按时间点逐个体积编号；slice: 同层所有时间点连续
    suffix: str = "_UNMOSAIC"
    series_offset: int = 0
    copy_others: bool = True


@dataclass
class SeriesResult:
    series: SeriesInfo
    action: str                    # split / copy
    output_dir: Path
    n_input: int
    n_output: int = 0
    n_slices: int = 0
    n_times: int = 0
    new_series_uid: str = ""
    errors: list = field(default_factory=list)     # [(path, message)]
    warnings: list = field(default_factory=list)
    seconds: float = 0.0


@dataclass
class ProcessResult(JobResult):
    options: Options | None = None
    series_results: list = field(default_factory=list)
    uid_rows: list = field(default_factory=list)

    @property
    def n_split_series(self):
        return sum(1 for r in self.series_results if r.action == "split")

    @property
    def n_split_images(self):
        return sum(r.n_output for r in self.series_results if r.action == "split")

    @property
    def n_copied(self):
        return sum(r.n_output for r in self.series_results if r.action == "copy")

    @property
    def n_errors(self):
        return sum(len(r.errors) for r in self.series_results) + (1 if self.fatal_error else 0)

    def error_list(self) -> list:
        return [e for r in self.series_results for e in r.errors]

    def stat_cards(self) -> list:
        return [("拆分序列", str(self.n_split_series), False),
                ("拆分输出图像", f"{self.n_split_images:,}", True),
                ("原样复制图像", f"{self.n_copied:,}", False)]


_SAFE = re.compile(r"[^0-9A-Za-z._\-一-鿿]+")
_DROP_TAGS = (TAG_N_IMAGES_IN_MOSAIC, TAG_CSA_IMAGE_HEADER, (0x0028, 0x0106), (0x0028, 0x0107))


def safe_name(s: str, default: str) -> str:
    s = _SAFE.sub("_", str(s or "")).strip("_")
    return s[:60] or default


def series_dir(out_dir: Path, s: SeriesInfo, suffix: str = "") -> Path:
    study = safe_name(f"{s.study_date}_{s.study_description}", "study")
    return (out_dir / safe_name(s.patient_id, "patient") / study
            / (f"S{s.number:04d}_" + safe_name(s.description, "series") + suffix))


def _fmt(x: float) -> str:
    s = f"{x:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def total_units(scan: ScanResult, selected: list, opts: Options) -> int:
    n = sum(s.estimated_output for s in scan.series if s.series_uid in selected and s.is_mosaic)
    if opts.copy_others:
        n += sum(len(s.files) for s in scan.series if not s.is_mosaic)
    return n


class Processor(Job):
    def __init__(self, scan: ScanResult, selected_uids: list, out_dir: str | Path, opts: Options,
                 progress=None, log=None, cancelled: Callable[[], bool] | None = None):
        self.selected, self.opts = set(selected_uids), opts
        super().__init__(scan, out_dir, progress, log, cancelled)

    def count_units(self) -> int:
        return total_units(self.scan, list(self.selected), self.opts)

    def new_result(self, **kw) -> ProcessResult:
        return ProcessResult(options=self.opts, **kw)

    def process(self, res: ProcessResult):
        for s in self.scan.series:
            self.check_cancel()
            if s.is_mosaic and s.series_uid in self.selected:
                res.series_results.append(self._split_series(s, res))
            elif not s.is_mosaic and self.opts.copy_others:
                res.series_results.append(self._copy_series(s))

    def summary(self, res: ProcessResult) -> str:
        return (f"结束：拆分 {res.n_split_series} 个序列共 {res.n_split_images} 张，"
                f"复制 {res.n_copied} 张，错误 {res.n_errors} 个，用时 {res.seconds:.1f} 秒")

    def write_reports(self, res: ProcessResult, stamp: str):
        from .report import write_mapping_csv, write_report
        res.mapping_path = write_mapping_csv(res, self.out_dir / f"UID对照表_{stamp}.csv")
        res.report_path = write_report(res, self.out_dir / f"处理报告_{stamp}.html")

    # ----------------------------------------------------------------- 复制
    def _copy_series(self, s: SeriesInfo) -> SeriesResult:
        t0 = time.perf_counter()
        sdir = series_dir(self.out_dir, s)
        r = SeriesResult(s, "copy", sdir, len(s.files))
        sdir.mkdir(parents=True, exist_ok=True)
        used = set()
        for p, _key, _m in s.files:
            self.check_cancel()
            name = p.name
            i = 1
            while name.lower() in used:
                name = f"{p.stem}_{i}{p.suffix}"
                i += 1
            used.add(name.lower())
            try:
                shutil.copy2(p, sdir / name)
                r.n_output += 1
            except Exception as e:
                r.errors.append((str(p), str(e)))
                self.log("error", f"复制失败 {p}: {e}")
            self.tick(f"复制 {s.display_name}")
        r.seconds = time.perf_counter() - t0
        self.log("info", f"[复制] {s.display_name}：{r.n_output} 张")
        return r

    # ----------------------------------------------------------------- 拆分
    def _split_series(self, s: SeriesInfo, res: ProcessResult) -> SeriesResult:
        t0 = time.perf_counter()
        opts = self.opts
        sdir = series_dir(self.out_dir, s, opts.suffix)
        new_series_uid = generate_uid(entropy_srcs=[s.series_uid, "unmosaic"])
        mosaic_files = s.mosaic_files
        n_times = len(mosaic_files)
        r = SeriesResult(s, "split", sdir, n_times, n_times=n_times, new_series_uid=new_series_uid)
        sdir.mkdir(parents=True, exist_ok=True)
        self.log("info", f"[拆分] {s.display_name}：{n_times} 个时间点")
        if len(mosaic_files) != len(s.files):
            w = f"该序列另有 {len(s.files) - len(mosaic_files)} 张非 Mosaic 图像未处理"
            r.warnings.append(w)
            self.log("warn", w)

        for t, (p, _key, _m) in enumerate(mosaic_files):
            self.check_cancel()
            try:
                ds = pydicom.dcmread(p, force=True)
                csa = read_csa_image(ds)
                geo = geometry(ds, csa)
                arr = np.asarray(ds.pixel_array)
                if arr.ndim != 2:
                    raise ValueError(f"像素维度异常 {arr.shape}")
                r.n_slices = geo.n_slices
                orig_sop, orig_class = str(ds.SOPInstanceUID), str(ds.SOPClassUID)
                self._prepare(ds, s, orig_sop, orig_class, new_series_uid, t, n_times, geo)
            except Cancelled:
                raise
            except Exception as e:
                r.errors.append((str(p), str(e)))
                self.log("error", f"读取失败 {p.name}: {e}")
                self.tick(f"拆分 {s.display_name}", s.n_slices or 1)
                continue

            for k, tile in tiles(arr, geo):
                inst = (t * geo.n_slices + k + 1) if opts.order == "time" else (k * n_times + t + 1)
                new_sop = generate_uid(entropy_srcs=[orig_sop, "unmosaic", str(k)])
                out_path = sdir / f"IM{inst:06d}.dcm"
                try:
                    self._fill_slice(ds, tile, k, geo, inst, new_sop, orig_sop)
                    ds.save_as(out_path, enforce_file_format=True)
                    r.n_output += 1
                    res.uid_rows.append({
                        "series_number": s.number,
                        "series_description": s.description,
                        "time_point": t + 1,
                        "slice": k + 1,
                        "instance_number": inst,
                        "source_sop_instance_uid": orig_sop,
                        "source_series_instance_uid": s.series_uid,
                        "new_sop_instance_uid": new_sop,
                        "new_series_instance_uid": new_series_uid,
                        "output_file": str(out_path.relative_to(self.out_dir)),
                    })
                except Exception as e:
                    r.errors.append((str(p), f"第 {k + 1} 层：{e}"))
                    self.log("error", f"写出失败 {p.name} 第 {k + 1} 层: {e}")
                self.tick(f"拆分 {s.display_name}  时间点 {t + 1}/{n_times}")

        r.seconds = time.perf_counter() - t0
        self.log("ok" if not r.errors else "warn",
                 f"[拆分] {s.display_name}：{n_times} × {r.n_slices} 层 → {r.n_output} 张"
                 + (f"，错误 {len(r.errors)} 个" if r.errors else ""))
        return r

    def _prepare(self, ds, s, orig_sop, orig_class, new_series_uid, t, n_times, geo):
        """对一张 Mosaic 做一次性的头信息改写，之后每层只改少数字段。"""
        opts = self.opts
        if "PixelData" in ds:
            del ds.PixelData
        for tag in _DROP_TAGS:
            if tag in ds:
                del ds[tag]
        it = [str(x) for x in (ds.get("ImageType") or [])]
        it = [x for x in it if x.upper() != "MOSAIC"]
        if it:
            it[0] = "DERIVED"
        ds.ImageType = it or ["DERIVED", "PRIMARY"]
        ds.SeriesInstanceUID = new_series_uid
        if opts.suffix:
            ds.SeriesDescription = (s.description + opts.suffix)[:64]
        if opts.series_offset:
            ds.SeriesNumber = s.number + opts.series_offset
        ds.TemporalPositionIdentifier = t + 1
        ds.NumberOfTemporalPositions = n_times
        ds.Rows, ds.Columns = geo.tile_rows, geo.tile_cols
        if "PlanarConfiguration" in ds and int(ds.get("SamplesPerPixel", 1)) == 1:
            del ds.PlanarConfiguration
        src = Dataset()
        src.ReferencedSOPClassUID = orig_class
        src.ReferencedSOPInstanceUID = orig_sop
        ds.SourceImageSequence = Sequence([src])

        meta = FileMetaDataset()
        meta.MediaStorageSOPClassUID = orig_class
        meta.TransferSyntaxUID = ExplicitVRLittleEndian
        old = getattr(ds, "file_meta", None)
        if old is not None:
            for kw in ("ImplementationClassUID", "ImplementationVersionName"):
                if kw in old:
                    setattr(meta, kw, old.get(kw))
        ds.file_meta = meta

    def _fill_slice(self, ds, tile, k, geo, inst, new_sop, orig_sop):
        ipp = geo.slice_position(k)
        ds.SOPInstanceUID = new_sop
        ds.file_meta.MediaStorageSOPInstanceUID = new_sop
        ds.InstanceNumber = inst
        ds.ImagePositionPatient = [_fmt(v) for v in ipp]
        ds.SliceLocation = _fmt(float(np.dot(ipp, geo.normal)))
        ds.InStackPositionNumber = k + 1
        ds.DerivationDescription = (f"Unmosaiced from Siemens mosaic {orig_sop}, "
                                    f"slice {k + 1}/{geo.n_slices}")[:1024]
        if k < len(geo.acq_times) and isinstance(geo.acq_times[k], (int, float)):
            ds.TriggerTime = _fmt(geo.acq_times[k])
        data = np.ascontiguousarray(tile)
        data = data.astype(data.dtype.newbyteorder("<"), copy=False).tobytes()
        if len(data) % 2:
            data += b"\x00"
        ds.add_new((0x7FE0, 0x0010), "OW" if int(ds.BitsAllocated) > 8 else "OB", data)
