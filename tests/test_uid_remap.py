import sys
import zipfile
from pathlib import Path

import pydicom
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from dicom_workbench.core import scan  # noqa: E402
from dicom_workbench.tools.uid_remap.processor import Options, UidRemapJob, dcm_path  # noqa: E402
from synth import make_plain_series, make_series  # noqa: E402


def _study(root: Path):
    make_series(root / "BOLD", n_slices=4, tile=16, n_times=2)          # 无扩展名文件
    make_plain_series(root / "T1", n=3, series_number=2)
    make_plain_series(root / "LOC", n=2, series_number=1)
    # T1 第 2 张引用第 1 张，用来验证嵌套引用同步替换
    f0, f1 = sorted((root / "T1").iterdir())[:2]
    ref_sop = pydicom.dcmread(f0).SOPInstanceUID
    ds = pydicom.dcmread(f1)
    item = Dataset()
    item.ReferencedSOPInstanceUID = ref_sop
    ds.ReferencedImageSequence = Sequence([item])
    ds.save_as(f1)
    (root / "readme.txt").write_text("not dicom")
    return f0, f1


def test_remap(tmp_path):
    root = tmp_path / "in"
    f0, f1 = _study(root)
    before = {p.relative_to(root): pydicom.dcmread(p) for p in root.rglob("*") if p.is_file() and p.suffix != ".txt"}
    progress = []
    job = UidRemapJob(scan(root), tmp_path / "out", Options(make_zip=True),
                      progress=lambda d, t, m: progress.append((d, t)))
    res = job.run()
    assert not res.n_errors and res.n_written == len(before) == 7
    assert progress[-1][0] == progress[-1][1] == job.total

    # 输出文件名统一以 .dcm 结尾：原来没后缀的追加，原来就是 .dcm 的不变
    out_rel = {rel: rel if rel.suffix == ".dcm" else rel.with_name(rel.name + ".dcm") for rel in before}
    assert any(r != o for r, o in out_rel.items())
    after = {rel: pydicom.dcmread(tmp_path / "out" / out_rel[rel]) for rel in before}
    old_studies = {str(d.StudyInstanceUID) for d in before.values()}
    new_studies = {str(d.StudyInstanceUID) for d in after.values()}
    assert len(old_studies) == len(new_studies) == 1 and not old_studies & new_studies
    for rel, old in before.items():
        new = after[rel]
        assert new.SeriesInstanceUID != old.SeriesInstanceUID
        assert new.SOPInstanceUID != old.SOPInstanceUID
        assert new.file_meta.MediaStorageSOPInstanceUID == new.SOPInstanceUID
        assert new.PixelData == old.PixelData
    # 同序列共用同一新 Series UID，序列间不同
    by_old_series = {}
    for rel, old in before.items():
        by_old_series.setdefault(old.SeriesInstanceUID, set()).add(after[rel].SeriesInstanceUID)
    assert all(len(v) == 1 for v in by_old_series.values())
    assert len({next(iter(v)) for v in by_old_series.values()}) == 3
    # 嵌套引用指向新的 SOP UID
    r0, r1 = f0.relative_to(root), f1.relative_to(root)
    assert after[r1].ReferencedImageSequence[0].ReferencedSOPInstanceUID == after[r0].SOPInstanceUID

    # 原始数据未被修改
    assert pydicom.dcmread(f0).SOPInstanceUID == before[r0].SOPInstanceUID
    # 输出目录只有改写后的 DICOM，不写报告和日志；压缩包内容相同
    out_files = sorted(p.relative_to(tmp_path / "out") for p in (tmp_path / "out").rglob("*") if p.is_file())
    assert out_files == sorted(out_rel.values())
    assert res.report_path is res.mapping_path is res.log_path is None
    with zipfile.ZipFile(res.zip_path) as z:
        assert len(z.namelist()) == 7


def test_each_run_is_new(tmp_path):
    root = tmp_path / "in"
    make_plain_series(root, n=2)
    r1 = UidRemapJob(scan(root), tmp_path / "a", Options(make_zip=False)).run()
    r2 = UidRemapJob(scan(root), tmp_path / "b", Options(make_zip=False)).run()
    assert r1.zip_path is None
    assert set(r1.study_map.values()).isdisjoint(r2.study_map.values())


def test_cancel_while_zipping_leaves_no_zip(tmp_path):
    root = tmp_path / "in"
    make_plain_series(root, n=4)
    calls = {"n": 0}

    def cancelled():                    # 4 次改写后放行，打包到第 2 个文件时取消
        calls["n"] += 1
        return calls["n"] > 6
    res = UidRemapJob(scan(root), tmp_path / "out", Options(make_zip=True), cancelled=cancelled).run()
    assert res.cancelled and res.zip_path is None
    assert not list(tmp_path.glob("out.zip*"))


def test_dcm_path():
    used, out = set(), Path("o")
    assert dcm_path(out, Path("a/1.2.840.99"), used) == out / "a/1.2.840.99.dcm"   # UID 文件名：追加，不替换
    assert dcm_path(out, Path("a/IM1"), used) == out / "a/IM1.dcm"
    assert dcm_path(out, Path("a/IM1.DCM"), used) == out / "a/IM1_2.DCM"           # 和上一个重名，不覆盖
    assert dcm_path(out, Path("b/IM1.dcm"), used) == out / "b/IM1.dcm"
