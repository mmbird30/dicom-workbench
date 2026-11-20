"""主窗口。"""
from __future__ import annotations

import ctypes
import json
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QStackedWidget,
                               QVBoxLayout, QWidget)

from .. import APP_ID, APP_NAME, APP_NAME_EN, ORG_NAME, VERSION
from ..core import ScanResult, total_units
from . import theme as T
from .pages import DonePage, ProcessPage, ReviewPage, SelectPage, button
from .widgets import BrandMark, StepIndicator, label
from .workers import ProcessWorker, ScanWorker


def open_path(p):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))


def dark_title_bar(widget):
    """Windows 10/11 深色标题栏。"""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(widget.winId())
        val = ctypes.c_int(1)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE（新/旧版本）
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                break
    except Exception:
        pass


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("关于")
        self.setFixedWidth(460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 26, 28, 22)
        lay.setSpacing(6)
        top = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(QPixmap(str(T.asset("app.png"))).scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        top.addWidget(ic)
        top.addSpacing(12)
        tl = QVBoxLayout()
        tl.setSpacing(2)
        tl.addWidget(label(APP_NAME, "H2"))
        tl.addWidget(label(f"{APP_NAME_EN}  ·  版本 {VERSION}", "Muted"))
        top.addLayout(tl, 1)
        lay.addLayout(top)
        lay.addSpacing(12)
        lay.addWidget(label(
            "将 Siemens MR 设备以 Mosaic 拼图方式导出的 BOLD / DTI 等序列，"
            "无损拆分为标准的单层 DICOM 图像，并重新计算每层的空间位置，"
            "便于在任意 DICOM 阅片软件中逐层浏览。", "Muted", wrap=True))
        lay.addSpacing(8)
        lay.addWidget(label(
            "· 像素数据无损保留，原始数据只读\n"
            "· 基于 CSA 头 SliceNormalVector 重算 ImagePositionPatient\n"
            "· 新 UID 由原 UID 确定性派生，并通过 SourceImageSequence 引用原图\n"
            "· 每次处理生成 HTML 处理报告、UID 对照表与运行日志", "Faint", wrap=True))
        lay.addSpacing(14)
        row = QHBoxLayout()
        if ORG_NAME:
            row.addWidget(BrandMark(16))
            row.addSpacing(8)
        row.addWidget(label(f"© {datetime.now().year}", "Faint"))
        row.addStretch(1)
        ok = button("确定", "primary")
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        lay.addLayout(row)

    def showEvent(self, e):
        super().showEvent(e)
        dark_title_bar(self)


class Header(QWidget):
    """顶栏：左侧程序名，正中步骤条，右侧品牌字标与「关于」。"""

    def __init__(self, steps, on_about, parent=None):
        super().__init__(parent)
        self.setObjectName("Header")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(56)
        hl = QHBoxLayout(self)
        hl.setContentsMargins(22, 0, 14, 0)
        hl.setSpacing(0)
        ic = QLabel()
        pm = QPixmap(str(T.asset("app@2x.png")))
        dpr = self.devicePixelRatioF() or 1
        pm = pm.scaled(int(26 * dpr), int(26 * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        ic.setPixmap(pm)
        hl.addWidget(ic)
        hl.addSpacing(10)
        hl.addWidget(label("Mosaic 序列拆分", "AppName"))
        hl.addStretch(1)
        if ORG_NAME:
            hl.addWidget(BrandMark(14))
            hl.addSpacing(10)
        about = button("关于", "ghost")
        about.clicked.connect(on_about)
        hl.addWidget(about)
        self.steps = StepIndicator(steps, self)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.steps.move((self.width() - self.steps.width()) // 2, (self.height() - self.steps.height()) // 2)


class MainWindow(QMainWindow):
    STEPS = ["选择数据", "确认序列", "拆分", "完成"]

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME}  v{VERSION}")
        self.setWindowIcon(QIcon(str(T.asset("app.ico"))))
        self.resize(1280, 840)
        self.setMinimumSize(1100, 740)
        self.scan_worker: ScanWorker | None = None
        self.proc_worker: ProcessWorker | None = None
        self.scan_result: ScanResult | None = None

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        header = Header(self.STEPS, lambda: AboutDialog(self).exec())
        self.steps = header.steps
        lay.addWidget(header)

        self.stack = QStackedWidget()
        self.p_select = SelectPage()
        self.p_review = ReviewPage()
        self.p_process = ProcessPage()
        self.p_done = DonePage()
        for p in (self.p_select, self.p_review, self.p_process, self.p_done):
            self.stack.addWidget(p)
        lay.addWidget(self.stack, 1)

        self.p_select.folderSelected.connect(self.start_scan)
        self.settings = QSettings(APP_ID, APP_ID)
        self.p_select.set_recent(self._recent())
        self.p_review.back.connect(lambda: self.go(0))
        self.p_review.start.connect(self.start_process)
        self.p_process.cancel.connect(self._cancel_process)
        self.p_done.restart.connect(lambda: self.go(0))
        self.p_done.btn_open.clicked.connect(lambda: open_path(self.p_done.result.output_dir))
        self.p_done.btn_report.clicked.connect(
            lambda: self.p_done.result.report_path and open_path(self.p_done.result.report_path))
        self.setAcceptDrops(True)

    def showEvent(self, e):
        super().showEvent(e)
        dark_title_bar(self)

    def go(self, i: int):
        self.stack.setCurrentIndex(i)
        self.steps.set_current(i)
        if i == 0:
            self.p_select.set_busy(False)
            self.p_select.set_recent(self._recent())

    # 整个窗口都可以拖入文件夹（仅在第一步）
    def dragEnterEvent(self, e):
        if self.stack.currentIndex() == 0 and e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        urls = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if urls:
            self.start_scan(urls[0])

    # ------------------------------------------------------------ 扫描
    def start_scan(self, folder: str):
        if self.scan_worker and self.scan_worker.isRunning():
            return
        p = Path(folder)
        if p.is_file():
            p = p.parent
        if not p.is_dir():
            self.p_select.show_error("请拖入文件夹，而不是压缩包或单个文件")
            return
        self.go(0)
        self.p_select.set_busy(True, str(p))
        self.scan_worker = ScanWorker(str(p), self)
        self.scan_worker.progress.connect(self.p_select.set_progress)
        self.scan_worker.done.connect(self._scan_done)
        self.scan_worker.failed.connect(self._scan_failed)
        self.scan_worker.start()

    def _scan_done(self, res: ScanResult):
        self.p_select.set_busy(False)
        if not res.series:
            self.p_select.show_error("该文件夹中没有找到 DICOM 图像")
            return
        self.scan_result = res
        self._remember(res)
        self.p_review.load(res)
        self.go(1)
        if not res.mosaic_series:
            QMessageBox.information(self, APP_NAME,
                                    "该检查中没有检测到 Mosaic 序列，无需拆分。\n\n"
                                    "Mosaic 序列通常来自 Siemens 设备的 BOLD / DTI 扫描。")

    def _scan_failed(self, msg: str):
        self.p_select.set_busy(False)
        if msg:
            self.p_select.show_error(f"扫描失败：{msg}")

    # ------------------------------------------------------------ 最近处理
    def _recent(self) -> list:
        try:
            items = json.loads(self.settings.value("recent", "[]"))
            return [x for x in items if isinstance(x, dict) and x.get("path") and Path(x["path"]).is_dir()]
        except Exception:
            return []

    def _remember(self, res: ScanResult):
        path = str(res.root)
        n = len(res.mosaic_series)
        meta = f"{n} 个 Mosaic 序列 · {datetime.now():%m-%d %H:%M}" if n else f"无 Mosaic · {datetime.now():%m-%d %H:%M}"
        items = [x for x in self._recent() if x["path"] != path]
        items.insert(0, {"path": path, "meta": meta})
        try:
            self.settings.setValue("recent", json.dumps(items[:5], ensure_ascii=False))
        except Exception:
            pass

    # ------------------------------------------------------------ 处理
    def start_process(self, selected: list, out_dir: str, opts):
        if not out_dir:
            QMessageBox.warning(self, APP_NAME, "请填写输出位置")
            return
        out = Path(out_dir)
        root = self.scan_result.root.resolve()
        try:
            out_res = out.resolve()
        except OSError:
            QMessageBox.warning(self, APP_NAME, "输出位置无效")
            return
        if out_res == root or root in out_res.parents:
            QMessageBox.warning(self, APP_NAME, "输出文件夹不能放在检查文件夹里面，请选择其它位置。")
            return
        if out.exists() and any(out.iterdir()):
            r = QMessageBox.question(self, APP_NAME,
                                     f"输出文件夹已存在且不为空：\n{out}\n\n同名文件将被覆盖，是否继续？",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                return
        self.go(2)
        self.proc_worker = ProcessWorker(self.scan_result, selected, str(out), opts, self)
        self.p_process.begin(total_units(self.scan_result, selected, opts))
        self.proc_worker.progress.connect(self.p_process.on_progress)
        self.proc_worker.log.connect(self.p_process.on_log)
        self.proc_worker.done.connect(self._process_done)
        self.proc_worker.failed.connect(self._process_failed)
        self.proc_worker.start()

    def _cancel_process(self):
        if self.proc_worker:
            self.proc_worker.cancel()

    def _process_done(self, res):
        self.p_process.finish()
        self.p_done.show_result(res, open_path)
        self.go(3)
        if not (res.cancelled or res.fatal_error):
            self.steps.set_current(4)      # 全部步骤打勾
        QApplicationAlert(self)

    def _process_failed(self, msg: str):
        self.p_process.finish()
        QMessageBox.critical(self, APP_NAME, f"处理失败：\n{msg}")
        self.go(1)

    def closeEvent(self, e):
        if self.proc_worker and self.proc_worker.isRunning():
            r = QMessageBox.question(self, APP_NAME, "正在处理中，确定要退出吗？\n已完成的部分会保留在输出目录中。",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                e.ignore()
                return
            self.proc_worker.cancel()
            self.proc_worker.wait(15000)
        if self.scan_worker and self.scan_worker.isRunning():
            self.scan_worker.cancel()
            self.scan_worker.wait(5000)
        e.accept()


def QApplicationAlert(w):
    """任务栏闪烁提醒（窗口不在前台时）。"""
    from PySide6.QtWidgets import QApplication
    QApplication.alert(w, 0)
