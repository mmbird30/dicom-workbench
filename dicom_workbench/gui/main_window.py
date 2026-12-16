"""主窗口。"""
from __future__ import annotations

import ctypes
import json
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (QDialog, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QStackedWidget,
                               QVBoxLayout, QWidget)

from .. import APP_ID, APP_NAME, ORG_NAME, VERSION
from ..core import ScanResult, is_zip
from . import theme as T
from .pages import DonePage, HomePage, ProcessPage, SelectPage, button
from .registry import TOOLS
from .widgets import BrandMark, StepIndicator, label, tween
from .workers import ProcessWorker, ScanWorker, drop_temp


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
        tl.addWidget(label(f"版本 {VERSION}", "Muted"))
        top.addLayout(tl, 1)
        lay.addLayout(top)
        lay.addSpacing(12)
        lay.addWidget(label("DICOM 影像处理工具集。所有处理在本机完成，原始数据只读。", "Muted", wrap=True))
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
    """顶栏：左侧当前功能，正中步骤条，右侧「全部功能」、品牌字标与「关于」。"""

    def __init__(self, steps, on_about, on_home, parent=None):
        super().__init__(parent)
        self.setObjectName("Header")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(56)
        hl = QHBoxLayout(self)
        hl.setContentsMargins(22, 0, 14, 0)
        hl.setSpacing(0)
        # 程序名和图标已在系统标题栏，这里只显示当前功能
        self.tool_name = label("", "AppName")
        hl.addWidget(self.tool_name)
        hl.addStretch(1)
        self.btn_home = button("全部功能", "ghost")
        self.btn_home.clicked.connect(on_home)
        hl.addWidget(self.btn_home)
        hl.addSpacing(6)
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
    STEPS = ["选择数据", "确认", "处理", "完成"]

    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(T.asset("app.ico"))))
        self.resize(1280, 840)
        self.setMinimumSize(1100, 740)
        self.scan_worker: ScanWorker | None = None
        self.proc_worker: ProcessWorker | None = None
        self.scan_result: ScanResult | None = None
        self.tool = None
        self.pending_folder = ""          # 拖到 exe 上的文件夹，选好功能后扫描
        self._step = 0

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.header = Header(self.STEPS, lambda: AboutDialog(self).exec(), self.go_home)
        self.steps = self.header.steps
        lay.addWidget(self.header)

        self.stack = QStackedWidget()
        self.p_home = HomePage(TOOLS)
        self.p_select = SelectPage()
        self.p_process = ProcessPage()
        self.p_done = DonePage()
        self.reviews = {}                 # tool.key -> 确认页，用到时再创建
        for p in (self.p_home, self.p_select, self.p_process, self.p_done):
            self.stack.addWidget(p)
        lay.addWidget(self.stack, 1)

        self.p_home.toolSelected.connect(self.open_tool)
        self.p_select.folderSelected.connect(self.start_scan)
        self.settings = QSettings(APP_ID, APP_ID)
        self.p_process.cancel.connect(self._cancel_process)
        self.p_done.restart.connect(lambda: self.go(0))
        self.p_done.btn_open.clicked.connect(lambda: open_path(self.p_done.result.output_dir))
        self.p_done.btn_report.clicked.connect(
            lambda: self.p_done.result.report_path and open_path(self.p_done.result.report_path))
        self.setAcceptDrops(True)
        self.single = len(TOOLS) == 1     # 只有一个功能：不显示首页和「全部功能」
        if self.single:
            self.open_tool(TOOLS[0])
        else:
            self.go_home()

    def showEvent(self, e):
        super().showEvent(e)
        dark_title_bar(self)

    @property
    def p_review(self):
        return self.reviews[self.tool.key]

    def go_home(self):
        if self.single:
            return
        if (self.proc_worker and self.proc_worker.isRunning()) or (self.scan_worker and self.scan_worker.isRunning()):
            return
        self.show_page(self.p_home, -1)
        self.steps.setVisible(False)
        self.header.btn_home.setVisible(False)
        self.header.tool_name.setText("")

    def show_page(self, page, direction: int):
        """切页：新页面淡入并从右侧（返回时从左侧）滑入少许。"""
        if self.stack.currentWidget() is page:
            return
        old = self.stack.currentWidget()
        if old is not None:
            old.setGraphicsEffect(None)
            old.move(0, 0)
        self.stack.setCurrentWidget(page)
        if not self.isVisible():
            return
        fx = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(fx)

        def step(t):
            if t >= 1:
                page.setGraphicsEffect(None)          # 动画结束即移除，避免一直离屏绘制
                page.move(0, 0)
                return
            fx.setOpacity(t)
            page.move(int(28 * direction * (1 - t)), 0)
        tween(self, step, 0, 1, 220, key="_page_anim")

    def open_arg(self, path: str):
        """命令行或拖到 exe 上的文件夹 / 压缩包：已在某个功能里就直接扫描，否则等选好功能。"""
        if self.tool:
            self.start_scan(path)
        else:
            self.pending_folder = path

    def open_tool(self, tool):
        self.tool = tool
        if tool.key not in self.reviews:
            page = self.reviews[tool.key] = tool.review_page()
            page.back.connect(lambda: self.go(0))
            page.start.connect(self.start_process)
            self.stack.addWidget(page)
        self.p_select.set_tool(tool)
        self.header.tool_name.setText(tool.name)
        self.go(0)
        if self.pending_folder:
            folder, self.pending_folder = self.pending_folder, ""
            self.start_scan(folder)

    def go(self, i: int):
        """功能内的四步：0 选择数据 / 1 确认 / 2 处理 / 3 完成。"""
        page = (self.p_select, self.p_review, self.p_process, self.p_done)[i]
        cur = self.stack.currentWidget()
        back = cur is not self.p_home and i < self._step
        self._step = i
        self.show_page(page, -1 if back else 1)
        self.steps.set_current(i, animate=self.steps.isVisible())
        self.steps.setVisible(True)
        self.header.btn_home.setVisible(not self.single and i in (0, 1, 3))
        if i == 0:
            self.p_select.set_busy(False)
            self.p_select.set_recent(self._recent())

    # 整个窗口都可以拖入文件夹（仅在选择数据页）
    def dragEnterEvent(self, e):
        if self.stack.currentWidget() is self.p_select and e.mimeData().hasUrls():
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
        if p.is_file() and not is_zip(p):
            p = p.parent                  # 拖入单个 DICOM 文件：用它所在的文件夹
        if not (p.is_dir() or is_zip(p)):
            self.p_select.show_error("请拖入文件夹或 .zip 压缩包")
            return
        self.go(0)
        self.p_select.set_busy(True, str(p))
        self.scan_worker = ScanWorker(str(p), self)
        self.scan_worker.progress.connect(self.p_select.set_progress)
        self.scan_worker.unzipping.connect(self.p_select.set_unzip_progress)
        self.scan_worker.done.connect(self._scan_done)
        self.scan_worker.failed.connect(self._scan_failed)
        self.scan_worker.start()

    def _scan_done(self, res: ScanResult):
        self.p_select.set_busy(False)
        if not res.series:
            self.p_select.show_error("该文件夹中没有找到 DICOM 图像")
            return
        self._set_scan(res)
        self._remember(res)
        self.p_review.load(res)
        self.go(1)
        notice = self.tool.scan_notice(res) if self.tool.scan_notice else ""
        if notice:
            QMessageBox.information(self, APP_NAME, notice)

    def _set_scan(self, res):
        """换成新的扫描结果；上一个压缩包解压出的临时目录随之删除。"""
        if self.scan_result is not res:
            drop_temp(self.scan_result)
        self.scan_result = res

    def _scan_failed(self, msg: str):
        self.p_select.set_busy(False)
        if msg:
            self.p_select.show_error(f"扫描失败：{msg}")

    # ------------------------------------------------------------ 最近处理
    def _recent(self) -> list:
        try:
            items = json.loads(self.settings.value("recent", "[]"))
            return [x for x in items if isinstance(x, dict) and x.get("path") and Path(x["path"]).exists()]
        except Exception:
            return []

    def _remember(self, res: ScanResult):
        path = str(res.origin)
        meta = f"{len(res.series)} 个序列 · {datetime.now():%m-%d %H:%M}"
        items = [x for x in self._recent() if x["path"] != path]
        items.insert(0, {"path": path, "meta": meta})
        try:
            self.settings.setValue("recent", json.dumps(items[:5], ensure_ascii=False))
        except Exception:
            pass

    # ------------------------------------------------------------ 处理
    def start_process(self, out_dir: str, factory):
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
        if out.exists() and not out.is_dir():
            QMessageBox.warning(self, APP_NAME, "输出位置是一个已存在的文件，请选择文件夹。")
            return
        if out.exists() and any(out.iterdir()):
            r = QMessageBox.question(self, APP_NAME,
                                     f"输出文件夹已存在且不为空：\n{out}\n\n同名文件将被覆盖，是否继续？",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                return
        self.go(2)
        self.proc_worker = ProcessWorker(factory, str(out), self)
        self.p_process.begin(self.proc_worker.job.total, f"正在{self.tool.verb}")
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
        self._set_scan(None)              # 处理完不再需要解压出的临时文件
        self.p_done.show_result(res, self.tool, open_path)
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
        self._set_scan(None)
        e.accept()


def QApplicationAlert(w):
    """任务栏闪烁提醒（窗口不在前台时）。"""
    from PySide6.QtWidgets import QApplication
    QApplication.alert(w, 0)
