# -*- mode: python ; coding: utf-8 -*-
# 打包：pyinstaller --noconfirm DicomWorkbench.spec   （或运行 build.ps1）
# 产物（Windows）：dist/DicomWorkbench/（目录版，供安装包使用）与 dist/DicomWorkbench_portable.exe（单文件便携版）
# 产物（macOS）：dist/DICOM Workbench.app，由 .github/workflows/build-mac.yml 再做成 .dmg
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH)
VERSION = re.search(r'VERSION = "([^"]+)"', (ROOT / "dicom_workbench" / "__init__.py").read_text("utf-8")).group(1)

datas = [(str(ROOT / "dicom_workbench" / "assets"), "dicom_workbench/assets")]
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

MAC = sys.platform == "darwin"

# Windows 文件属性中的版本信息（versioninfo 依赖 pefile，只在 Windows 上导入）
version_info = None
if not MAC:
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                     VarFileInfo, VarStruct, VSVersionInfo)
    _v = tuple(int(x) for x in (VERSION.split(".") + ["0", "0", "0"])[:4])
    version_info = VSVersionInfo(
        ffi=FixedFileInfo(filevers=_v, prodvers=_v),
        kids=[
            StringFileInfo([StringTable("080404b0", [
                StringStruct("FileDescription", "DICOM Workbench"),
                StringStruct("ProductName", "DICOM Workbench"),
                StringStruct("FileVersion", VERSION),
                StringStruct("ProductVersion", VERSION),
                StringStruct("InternalName", "DicomWorkbench"),
                StringStruct("OriginalFilename", "DicomWorkbench.exe"),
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
    if "/imageformats/" in d and not any(x in d for x in ("qsvg", "qico")):   # Windows .dll / macOS .dylib
        return False
    return True


a.binaries = [b for b in a.binaries if _keep(b[0])]
a.datas = [d for d in a.datas if _keep(d[0])]

pyz = PYZ(a.pure)

if MAC:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="DicomWorkbench", console=False, upx=False)
    coll = COLLECT(exe, a.binaries, a.datas, name="DicomWorkbench", upx=False)
    app = BUNDLE(coll, name="DICOM Workbench.app",
                 icon=str(ROOT / "dicom_workbench" / "assets" / "app@2x.png"),   # 有 Pillow 时自动转 .icns
                 bundle_identifier="com.holacare.dicomworkbench",
                 info_plist={"CFBundleShortVersionString": VERSION, "CFBundleVersion": VERSION,
                             # 最低系统版本由构建流程按 Qt / numpy 的实际要求写入
                             "NSHighResolutionCapable": True, "NSRequiresAquaSystemAppearance": False})
else:
    icon = str(ROOT / "dicom_workbench" / "assets" / "app.ico")

    # 目录版
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="DicomWorkbench", console=False,
              icon=icon, version=version_info, upx=False)
    coll = COLLECT(exe, a.binaries, a.datas, name="DicomWorkbench", upx=False)

    # 单文件便携版
    exe_portable = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="DicomWorkbench_portable",
                       console=False, icon=icon, version=version_info, upx=False, runtime_tmpdir=None)
