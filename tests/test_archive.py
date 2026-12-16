import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from dicom_workbench.core import extract_zip, scan  # noqa: E402
from synth import make_plain_series  # noqa: E402


def _gbk_zip(path: Path, files: dict):
    """模拟 Windows 自带压缩：中文文件名按 GBK 存、不带 UTF-8 标记。"""
    orig = zipfile.ZipInfo._encodeFilenameFlags
    zipfile.ZipInfo._encodeFilenameFlags = lambda self: (self.filename.encode("cp437"), self.flag_bits)
    try:
        with zipfile.ZipFile(path, "w") as z:
            for name, data in files.items():
                z.writestr(name.encode("gbk").decode("cp437"), data)
    finally:
        zipfile.ZipInfo._encodeFilenameFlags = orig


def test_extract_gbk_names_and_scan(tmp_path):
    src = tmp_path / "src"
    make_plain_series(src / "T1", n=3)
    files = {f"检查/序列 {p.name}": p.read_bytes() for p in (src / "T1").iterdir()}
    files["../../逃逸.txt"] = b"x"            # 不能写到解压目录之外
    _gbk_zip(tmp_path / "a.zip", files)
    out = tmp_path / "x"
    extract_zip(tmp_path / "a.zip", out)
    assert len(list((out / "检查").iterdir())) == 3
    assert (out / "逃逸.txt").exists() and not (tmp_path / "逃逸.txt").exists()
    res = scan(out)
    assert res.n_dicom == 3 and len(res.series) == 1


def test_encrypted_and_broken(tmp_path):
    p = tmp_path / "enc.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("a.dcm", b"x")
    b = bytearray(p.read_bytes())             # zipfile 写不出加密包：直接在中央目录里置上加密标记
    b[b.index(b"PK\x01\x02") + 8] |= 0x1
    p.write_bytes(b)
    with pytest.raises(ValueError, match="密码"):
        extract_zip(p, tmp_path / "o1")
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not a zip")
    with pytest.raises(ValueError, match="损坏"):
        extract_zip(bad, tmp_path / "o2")
