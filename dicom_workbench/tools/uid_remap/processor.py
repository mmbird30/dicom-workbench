"""重新生成 Study / Series / SOP Instance UID。

同一个旧 UID 在整批文件中始终映射到同一个新 UID，序列内部的引用（如 ReferencedSOPInstanceUID）
同步替换，因此检查、序列、图像之间的关系保持不变。新 UID 每次随机生成，
同一份数据处理两次会得到两个不同的新检查。
"""
from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import pydicom
from pydicom.multival import MultiValue
from pydicom.uid import generate_uid

from ...core.job import Job, JobResult

UID_KEYWORDS = {"StudyInstanceUID", "SeriesInstanceUID", "SOPInstanceUID", "ReferencedSOPInstanceUID"}


@dataclass
class Options:
    make_zip: bool = True


@dataclass
class UidResult(JobResult):
    options: Options | None = None
    n_files: int = 0
    n_written: int = 0
    study_map: dict = field(default_factory=dict)       # 旧 StudyInstanceUID -> 新
    series_map: dict = field(default_factory=dict)      # 旧 SeriesInstanceUID -> 新
    rows: list = field(default_factory=list)            # 逐个文件的对照
    errors: list = field(default_factory=list)          # [(path, message)]
    zip_path: Path | None = None

    @property
    def n_errors(self):
        return len(self.errors) + (1 if self.fatal_error else 0)

    def stat_cards(self) -> list:
        return [("检查 (Study)", str(len(self.study_map)), False),
                ("序列 (Series)", str(len(self.series_map)), False),
                ("已改写图像", f"{self.n_written:,}", True)]


class UidMapper:
    """旧 UID -> 新 UID，整批共用一张表。"""

    def __init__(self):
        self.map: dict = {}

    def get(self, old) -> str:
        old = "" if old is None else str(old)
        if not old:                     # 缺失的 UID 单独生成，不进表
            return generate_uid()
        if old not in self.map:
            self.map[old] = generate_uid()
        return self.map[old]

    def remap(self, ds):
        """递归替换数据集（含序列内嵌套）中的实例级 UID。"""
        for elem in ds:
            if elem.VR == "SQ":
                for item in elem.value:
                    self.remap(item)
            elif elem.keyword in UID_KEYWORDS and elem.value is not None:
                if isinstance(elem.value, MultiValue):
                    elem.value = [self.get(v) for v in elem.value]
                else:
                    elem.value = self.get(elem.value)


class UidRemapJob(Job):
    def __init__(self, scan, out_dir, opts: Options, progress=None, log=None, cancelled=None):
        self.opts = opts
        super().__init__(scan, out_dir, progress, log, cancelled)

    def count_units(self) -> int:
        return sum(len(s.files) for s in self.scan.series)

    def new_result(self, **kw) -> UidResult:
        return UidResult(options=self.opts, **kw)

    def process(self, res: UidResult):
        mapper = UidMapper()
        written = []
        root = self.scan.root
        if self.scan.n_skipped:
            self.log("info", f"跳过 {self.scan.n_skipped} 个非图像文件（如 DICOMDIR），它们引用的是旧 UID")
        for s in self.scan.series:
            n_ok = 0
            for p, _key, _m in s.files:
                self.check_cancel()
                res.n_files += 1
                rel = p.relative_to(root)
                try:
                    ds = pydicom.dcmread(p, force=True)
                    old = (str(ds.StudyInstanceUID) if "StudyInstanceUID" in ds else "",
                           str(ds.SeriesInstanceUID), str(ds.SOPInstanceUID))
                    mapper.remap(ds)
                    meta = getattr(ds, "file_meta", None)
                    if meta is not None and "MediaStorageSOPInstanceUID" in meta:
                        meta.MediaStorageSOPInstanceUID = ds.SOPInstanceUID
                    dest = self.out_dir / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    ds.save_as(dest)
                    written.append(dest)
                    n_ok += 1
                    new_study = str(ds.get("StudyInstanceUID", ""))
                    if old[0]:
                        res.study_map[old[0]] = new_study
                    res.series_map[old[1]] = str(ds.SeriesInstanceUID)
                    res.rows.append({
                        "file": str(rel), "series_number": s.number, "series_description": s.description,
                        "old_study": old[0], "new_study": new_study,
                        "old_series": old[1], "new_series": str(ds.SeriesInstanceUID),
                        "old_sop": old[2], "new_sop": str(ds.SOPInstanceUID),
                    })
                except Exception as e:
                    res.errors.append((str(p), str(e)))
                    self.log("error", f"处理失败 {rel}: {e}")
                self.tick(f"改写 {s.display_name}")
            self.log("ok" if n_ok == len(s.files) else "warn", f"{s.display_name}：{n_ok} / {len(s.files)} 张")
        res.n_written = len(written)
        if self.opts.make_zip and written:
            res.zip_path = self._zip(written)

    def _zip(self, files: list) -> Path:
        # 只打包本次写出的 DICOM，不含报告；放在输出文件夹旁边
        path = self.out_dir.with_name(self.out_dir.name + ".zip")
        self.log("info", f"正在打包 {len(files)} 个文件…")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for f in files:
                self.check_cancel()
                z.write(f, f.relative_to(self.out_dir))
        self.log("ok", f"压缩包：{path}")
        return path

    def summary(self, res: UidResult) -> str:
        return (f"结束：{len(res.study_map)} 个检查、{len(res.series_map)} 个序列，"
                f"改写 {res.n_written} 张，错误 {res.n_errors} 个，用时 {res.seconds:.1f} 秒")

    def write_reports(self, res: UidResult, stamp: str):
        from .report import write_mapping_csv, write_report
        res.mapping_path = write_mapping_csv(res, self.out_dir / f"UID对照表_{stamp}.csv")
        res.report_path = write_report(res, self.out_dir / f"处理报告_{stamp}.html",
                                       self.scan.patients, self.scan.study_dates)
        if res.zip_path:
            res.extra_outputs.append(("压缩包", res.zip_path, "改写后的 DICOM，便于发送或上传"))
