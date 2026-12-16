"""把 .zip 压缩包解压到临时目录，供扫描与处理使用。"""
from __future__ import annotations

import shutil
import zipfile
from pathlib import Path, PurePosixPath
from typing import Callable

from .scanner import Cancelled


def is_zip(p: str | Path) -> bool:
    p = Path(p)
    return p.suffix.lower() == ".zip" and p.is_file()


def _entry_name(info: zipfile.ZipInfo) -> str:
    """没有 UTF-8 标记的条目，Python 按 cp437 解码；Windows 自带压缩实际用的是 GBK，这里还原。"""
    if info.flag_bits & 0x800:
        return info.filename
    raw = info.filename.encode("cp437")
    for enc in ("utf-8", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return info.filename


def _safe_parts(name: str) -> tuple:
    """去掉 ..、盘符和绝对路径，防止解压到目标目录之外。"""
    return tuple(x for x in PurePosixPath(name.replace("\\", "/")).parts
                 if x not in ("", ".", "..", "/") and not x.endswith(":"))


def extract_zip(src: str | Path, dest: str | Path,
                progress: Callable[[int, int], None] | None = None,
                cancelled: Callable[[], bool] | None = None) -> None:
    dest = Path(dest)
    try:
        z = zipfile.ZipFile(src)
    except zipfile.BadZipFile:
        raise ValueError("压缩包已损坏或不是 zip 格式") from None
    with z:
        files = [i for i in z.infolist() if not i.is_dir()]
        if any(i.flag_bits & 0x1 for i in files):
            raise ValueError("压缩包有密码，请先解压后再导入文件夹")
        need = sum(i.file_size for i in files)
        dest.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(dest).free < need * 1.05:
            raise ValueError(f"临时目录所在磁盘空间不足，解压需要约 {need / 2**30:.1f} GB")
        for k, info in enumerate(files):
            if cancelled and cancelled():
                raise Cancelled()
            parts = _safe_parts(_entry_name(info))
            if parts:
                out = dest.joinpath(*parts)
                out.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as fi, open(out, "wb") as fo:
                    shutil.copyfileobj(fi, fo, 1 << 20)
            if progress and (k % 20 == 0 or k == len(files) - 1):
                progress(k + 1, len(files))
