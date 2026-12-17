"""程序入口。"""
from __future__ import annotations

import sys

from PySide6.QtCore import QLibraryInfo, Qt, QTranslator
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication

from .. import APP_ID, APP_NAME, VERSION
from . import theme as T


def run_cli(args: list) -> int:
    """无界面批处理（Mosaic 拆分）：DicomWorkbench.exe --cli <输入目录> [输出目录] [--order time|slice] [--no-copy]"""
    import argparse
    from pathlib import Path

    from ..core import scan
    from ..tools.mosaic.processor import Options, Processor
    ap = argparse.ArgumentParser(prog="DicomWorkbench.exe --cli")
    ap.add_argument("src")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--order", choices=("time", "slice"), default="time")
    ap.add_argument("--no-copy", action="store_true")
    try:
        a = ap.parse_args(args)
    except SystemExit:
        return 2
    src = Path(a.src)
    out = Path(a.out) if a.out else Path(str(src.resolve()) + "_split")
    res_scan = scan(src)
    res = Processor(res_scan, [s.series_uid for s in res_scan.mosaic_series], out,
                    Options(order=a.order, copy_others=not a.no_copy),
                    log=lambda lv, m: sys.stdout and print(m, flush=True)).run()
    return 0 if not (res.n_errors or res.cancelled) else 3


def main(argv=None) -> int:
    argv = sys.argv if argv is None else argv
    if "--cli" in argv:
        try:
            return run_cli([a for a in argv[1:] if a != "--cli"])
        except Exception as e:
            if sys.stderr:
                print(f"错误：{e}", file=sys.stderr)
            return 1
    if sys.platform == "win32":
        try:  # 让任务栏使用本程序图标而不是 python.exe 的
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"{APP_ID}.{VERSION}")
        except Exception:
            pass
    app = QApplication(argv)
    if sys.platform == "darwin" and hasattr(Qt, "ColorScheme"):
        app.styleHints().setColorScheme(Qt.ColorScheme.Dark)   # 系统为浅色时标题栏也跟界面一样用深色
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setStyle("Fusion")
    app.setFont(QFont(T.FONT_FAMILY, 10))
    app.setWindowIcon(QIcon(str(T.asset("app.ico"))))
    app.setStyleSheet(T.qss())
    # 标准对话框（是/否、取消、文件选择）使用中文
    tr = QTranslator(app)
    if tr.load("qtbase_zh_CN", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(tr)

    from .main_window import MainWindow
    w = MainWindow()
    w.show()
    # 支持把文件夹或压缩包拖到 exe 图标上
    args = [a for a in argv[1:] if not a.startswith("-")]
    if args:
        w.open_arg(args[0])
    return app.exec()
