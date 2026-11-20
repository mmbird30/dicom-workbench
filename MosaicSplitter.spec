# -*- mode: python ; coding: utf-8 -*-
# 打包：pyinstaller --noconfirm MosaicSplitter.spec   （或运行 build.ps1）
# 产物：dist/MosaicSplitter/（目录版，供安装包使用）与 dist/MosaicSplitter_portable.exe（单文件便携版）
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH)
VERSION = re.search(r'VERSION = "([^"]+)"', (ROOT / "mosaic_splitter" / "__init__.py").read_text("utf-8")).group(1)

datas = [(str(ROOT / "mosaic_splitter" / "assets"), "mosaic_splitter/assets")]
binaries = []
hiddenimports = collect_submodules("pydicom")
for pkg in ("pylibjpeg", "libjpeg", "openjpeg"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

excludes = ["tkinter", "matplotlib", "pytest", "PIL", "nibabel", "scipy",
            "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf",
            "PySide6.QtWebEngineCore", "PySide6.QtMultimedia", "PySide6.Qt3DCore"]

# Windows 文件属性中的版本信息
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                 VarFileInfo, VarStruct, VSVersionInfo)
_v = tuple(int(x) for x in (VERSION.split(".") + ["0", "0", "0"])[:4])
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=_v, prodvers=_v),
    kids=[
        StringFileInfo([StringTable("080404b0", [
            StringStruct("FileDescription", "Mosaic 序列拆分工具"),
            StringStruct("ProductName", "Mosaic 序列拆分工具"),
            StringStruct("FileVersion", VERSION),
            StringStruct("ProductVersion", VERSION),
            StringStruct("InternalName", "MosaicSplitter"),
            StringStruct("OriginalFilename", "MosaicSplitter.exe"),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0804, 1200])]),
    ],
)

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)

# 精简体积：去掉软件 OpenGL、非中文翻译、用不到的图片格式插件
def _keep(dest: str) -> bool:
    d = dest.replace("\\", "/").lower()
    if d.endswith("opengl32sw.dll"):
        return False
    if "/translations/" in d and not d.endswith("qtbase_zh_cn.qm"):
        return False
    if "/plugins/imageformats/" in d and not any(d.endswith(x) for x in ("qsvg.dll", "qico.dll")):
        return False
    return True


a.binaries = [b for b in a.binaries if _keep(b[0])]
a.datas = [d for d in a.datas if _keep(d[0])]

pyz = PYZ(a.pure)
icon = str(ROOT / "mosaic_splitter" / "assets" / "app.ico")

# 目录版
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="MosaicSplitter", console=False,
          icon=icon, version=version_info, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="MosaicSplitter", upx=False)

# 单文件便携版
exe_portable = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="MosaicSplitter_portable",
                   console=False, icon=icon, version=version_info, upx=False, runtime_tmpdir=None)
