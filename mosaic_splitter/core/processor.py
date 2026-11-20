"""拆分 / 复制处理，支持进度回调与取消。"""
from __future__ import annotations

import getpass
import platform
import re
import shutil
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.sequence import Sequence
from pydicom.uid import ExplicitVRLittleEndian, generate_uid

from .. import APP_NAME, VERSION
from .csa import TAG_CSA_IMAGE_HEADER, read_csa_image
from .mosaic import TAG_N_IMAGES_IN_MOSAIC, geometry, tiles
from .scanner import Cancelled, ScanResult, SeriesInfo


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
class ProcessResult:
    input_dir: Path
    output_dir: Path
    options: Options
    started: datetime
    finished: datetime | None = None
    series_results: list = field(default_factory=list)
    uid_rows: list = field(default_factory=list)
    cancelled: bool = False
    fatal_error: str = ""
    operator: str = ""
    host: str = ""
    log_path: Path | None = None
    report_path: Path | None = None
    mapping_path: Path | None = None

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

    @property
    def seconds(self):
        end = self.finished or datetime.now()
        return (end - self.started).total_seconds()


ProgressFn = Callable[[int, int, str], None]
LogFn = Callable[[str, str], None]          # (level, message) level: info/ok/warn/error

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


class Processor:
    def __init__(self, scan: ScanResult, selected_uids: list, out_dir: str | Path, opts: Options,
                 progress: ProgressFn | None = None, log: LogFn | None = None,
                 cancelled: Callable[[], bool] | None = None):
        self.scan, self.selected = scan, set(selected_uids)
        self.out_dir, self.opts = Path(out_dir), opts
        self._progress, self._log_cb = progress, log
        self._cancelled = cancelled or (lambda: False)
        self.done = 0
        self.total = max(1, total_units(scan, list(self.selected), opts))
        self._log_lines: list = []

    # ----------------------------------------------------------------- 工具
    def log(self, level: str, msg: str):
        stamp = datetime.now().strftime("%H:%M:%S")
        self._log_lines.append(f"[{stamp}] [{level.upper():5}] {msg}")
        if self._log_cb:
            self._log_cb(level, msg)

    def _tick(self, msg: str = "", n: int = 1):
        self.done += n
        if self._progress:
            self._progress(self.done, self.total, msg)

    def _check_cancel(self):
        if self._cancelled():
            raise Cancelled()

    # ----------------------------------------------------------------- 主流程
    def run(self) -> ProcessResult:
        res = ProcessResult(self.scan.root, self.out_dir, self.opts, datetime.now())
        try:
            res.operator = getpass.getuser()
        except Exception:
            res.operator = ""
        res.host = platform.node()
        in_res = self.scan.root.resolve()
        out_res = self.out_dir.resolve()
        if out_res == in_res or in_res in out_res.parents:
            raise ValueError("输出文件夹不能是输入文件夹或其子文件夹")
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.log("info", f"{APP_NAME} v{VERSION}")
        self.log("info", f"输入：{in_res}")
        self.log("info", f"输出：{out_res}")
        try:
            for s in self.scan.series:
                self._check_cancel()
                if s.is_mosaic and s.series_uid in self.selected:
                    res.series_results.append(self._split_series(s, res))
                elif not s.is_mosaic and self.opts.copy_others:
                    res.series_results.append(self._copy_series(s))
        except Cancelled:
            res.cancelled = True
            self.log("warn", "用户已取消，已处理的文件保留在输出目录中")
        except Exception as e:  # 致命错误也要落盘日志与报告
            res.fatal_error = str(e)
            self.log("error", f"处理中断：{e}")
        res.finished = datetime.now()
        self.log("ok" if not res.n_errors else "warn",
                 f"结束：拆分 {res.n_split_series} 个序列共 {res.n_split_images} 张，"
                 f"复制 {res.n_copied} 张，错误 {res.n_errors} 个，用时 {res.seconds:.1f} 秒")
        self._write_outputs(res)
        return res

    def _write_outputs(self, res: ProcessResult):
        from .report import write_mapping_csv, write_report
        stamp = res.started.strftime("%Y%m%d_%H%M%S")
        try:
            res.mapping_path = write_mapping_csv(res, self.out_dir / f"UID对照表_{stamp}.csv")
            res.report_path = write_report(res, self.out_dir / f"处理报告_{stamp}.html")
        except Exception as e:
            self.log("error", f"生成报告失败：{e}")
        res.log_path = self.out_dir / f"处理日志_{stamp}.txt"
        res.log_path.write_text("\n".join(self._log_lines) + "\n", encoding="utf-8")

    # ----------------------------------------------------------------- 复制
    def _copy_series(self, s: SeriesInfo) -> SeriesResult:
        t0 = time.perf_counter()
        sdir = series_dir(self.out_dir, s)
        r = SeriesResult(s, "copy", sdir, len(s.files))
        sdir.mkdir(parents=True, exist_ok=True)
        used = set()
        for p, _key, _m in s.files:
            self._check_cancel()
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
            self._tick(f"复制 {s.display_name}")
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
            self._check_cancel()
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
                self._tick(f"拆分 {s.display_name}", s.n_slices or 1)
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
                self._tick(f"拆分 {s.display_name}  时间点 {t + 1}/{n_times}")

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
