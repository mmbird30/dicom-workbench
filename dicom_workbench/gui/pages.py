"""公共页面：首页 / 选择数据 / 确认（骨架）/ 处理 / 完成。"""
from __future__ import annotations

import html
import time
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QGridLayout, QHBoxLayout, QLineEdit,
                               QPlainTextEdit, QProgressBar, QPushButton, QTableWidget, QVBoxLayout, QWidget)

from .. import APP_NAME
from ..core import ScanResult, fmt_date
from . import theme as T
from . import widgets as W
from .widgets import StatCard, StatusIcon, ToolIcon, card, label, soft, tween


def button(text, kind="", parent=None) -> QPushButton:
    b = QPushButton(text, parent)
    if kind:
        b.setProperty("kind", kind)
    b.setCursor(Qt.PointingHandCursor)
    return b


def fmt_dur(sec: float) -> str:
    sec = int(max(0, sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _clear(layout):
    while layout.count():
        it = layout.takeAt(0)
        if it.widget():
            it.widget().deleteLater()


# ====================================================================== 1. 选择

class SelectPage(QWidget):
    """首页：整个页面都可拖入文件夹或 .zip 压缩包；底部列出最近处理过的检查。"""
    folderSelected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self._hover = False
        self._busy = False
        self._dash = 0.0                  # 拖入时虚线边框流动
        self._drop = 0.0                  # 松手后边框向内收、淡出
        self._ants = QTimer(self, interval=40)
        self._ants.timeout.connect(self._march)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(48, 0, 48, 24)
        lay.setSpacing(0)
        lay.addStretch(2)
        self.art = QVBoxLayout()
        self.art.setContentsMargins(0, 0, 0, 30)
        lay.addLayout(self.art)
        self.head = label("", "Hero")
        self.head.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.head)
        lay.addSpacing(10)
        self.sub = label("", "Muted")
        self.sub.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.sub)
        lay.addSpacing(28)

        # 操作区：空闲时是按钮，扫描时是进度条
        self.actions = QWidget()
        al = QHBoxLayout(self.actions)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(14)
        al.addStretch(1)
        self.btn_pick = button("选择文件夹", "primary")
        self.btn_pick.setMinimumWidth(130)
        self.btn_pick.clicked.connect(self._pick)
        al.addWidget(self.btn_pick)
        self.btn_zip = button("选择压缩包", "link")
        self.btn_zip.clicked.connect(self._pick_zip)
        al.addWidget(self.btn_zip)
        al.addWidget(label("或直接拖入", "Muted"))
        al.addStretch(1)
        self.busy = QWidget()
        bl = QVBoxLayout(self.busy)
        bl.setContentsMargins(0, 4, 0, 0)
        bl.setSpacing(10)
        self.bar = QProgressBar()
        self.bar.setFixedWidth(360)
        self.busy_text = label("", "Muted")
        self.busy_text.setAlignment(Qt.AlignCenter)
        bl.addWidget(self.bar, 0, Qt.AlignHCenter)
        bl.addWidget(self.busy_text)
        self.busy.setVisible(False)
        h = max(self.btn_pick.sizeHint().height(), 40)
        self.actions.setFixedHeight(h)
        self.busy.setFixedHeight(h)
        lay.addWidget(self.actions)
        lay.addWidget(self.busy)
        lay.addSpacing(12)
        self.error = label("", "Error")
        self.error.setAlignment(Qt.AlignCenter)
        self.error.setVisible(False)
        lay.addWidget(self.error)
        lay.addSpacing(36)

        lay.addStretch(2)

        # 最近处理
        self.recent_box = QWidget()
        self.recent_box.setFixedWidth(660)
        self.recent_lay = QVBoxLayout(self.recent_box)
        self.recent_lay.setContentsMargins(0, 0, 0, 0)
        self.recent_lay.setSpacing(2)
        self.recent_box.setVisible(False)
        lay.addWidget(self.recent_box, 0, Qt.AlignHCenter)

    def set_tool(self, tool):
        _clear(self.art)
        if tool.hero_art:
            self.art.addWidget(tool.hero_art(), 0, Qt.AlignHCenter)
        self.head.setText(tool.hero)
        self.sub.setText(tool.hero_sub)

    # ---- 最近处理
    def set_recent(self, items: list):
        _clear(self.recent_lay)
        self.recent_box.setVisible(bool(items))
        if not items:
            return
        t = label("最近处理", "Faint")
        t.setContentsMargins(12, 0, 0, 6)
        self.recent_lay.addWidget(t)
        for it in items[:3]:
            path = it.get("path", "")
            b = button("", "recent")
            row = QHBoxLayout(b)
            row.setContentsMargins(12, 0, 12, 0)
            name = label(Path(path).name or path)
            name.setStyleSheet(f"color:{T.TEXT}; font-weight:600; font-size:12.5px;")
            p_lb = label("", "Faint")
            p_lb.setText(p_lb.fontMetrics().elidedText(path, Qt.ElideMiddle, 330))
            meta = label(it.get("meta", ""), "Faint")
            for w in (name, p_lb, meta):
                w.setAttribute(Qt.WA_TransparentForMouseEvents)
            row.addWidget(name)
            row.addSpacing(10)
            row.addWidget(p_lb, 1)
            row.addWidget(meta)
            b.setFixedHeight(36)
            b.setToolTip(path)
            b.clicked.connect(lambda _=False, x=path: self.folderSelected.emit(x))
            self.recent_lay.addWidget(b)

    # ---- 状态
    def set_busy(self, busy: bool, text: str = ""):
        self._busy = busy
        self.error.setVisible(False)
        self.actions.setVisible(not busy)
        self.busy.setVisible(busy)
        self.bar.setRange(0, 0)
        self.busy_text.setText("正在扫描检查…" if busy else "")
        self.setCursor(Qt.BusyCursor if busy else Qt.ArrowCursor)

    def set_progress(self, done: int, total: int):
        self.bar.setRange(0, max(1, total))
        self.bar.setValue(done)
        self.busy_text.setText(f"正在扫描检查 · 已读取 {done:,} / {total:,} 个文件")

    def set_unzip_progress(self, done: int, total: int):
        self.bar.setRange(0, max(1, total))
        self.bar.setValue(done)
        self.busy_text.setText(f"正在解压 · {done:,} / {total:,} 个文件")

    def show_error(self, msg: str):
        self.error.setText(msg)
        self.error.setVisible(True)

    def _pick_zip(self):
        f, _ = QFileDialog.getOpenFileName(self, "选择压缩包", "", "ZIP 压缩包 (*.zip)")
        if f:
            self.folderSelected.emit(f)

    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "选择检查文件夹")
        if d:
            self.folderSelected.emit(d)

    # ---- 拖放
    def _set_hover(self, on: bool):
        self._hover = on
        self._drop = 0.0
        if on and W.MOTION:
            self._ants.start()
        else:
            self._ants.stop()
        self.update()

    def _march(self):
        self._dash = (self._dash - 1) % 11
        self.update()

    def _set_drop(self, t):
        self._drop = t
        self.update()

    def dragEnterEvent(self, e):
        if not self._busy and e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._set_hover(True)

    def dragLeaveEvent(self, _):
        self._set_hover(False)

    def dropEvent(self, e):
        self._set_hover(True)
        self._ants.stop()
        tween(self, self._set_drop, 0, 1, 260, key="_drop_anim")
        urls = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if urls:
            self.folderSelected.emit(urls[0])

    def paintEvent(self, _):
        if not self._hover or self._drop >= 1:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(1 - self._drop)
        d = 16 + 14 * self._drop
        r = QRectF(self.rect()).adjusted(d, d, -d, -d)
        p.setBrush(soft(T.ACCENT, 22))
        pen = QPen(QColor(T.ACCENT_HI), 1.6, Qt.DashLine)
        pen.setDashPattern([6, 5])
        pen.setDashOffset(self._dash)
        p.setPen(pen)
        p.drawRoundedRect(r, 16, 16)


# ====================================================================== 2. 确认（各功能继承）

class ReviewBase(QWidget):
    """确认页骨架：顶部检查信息一行、中间由子类填充、底部输出位置与开始按钮。

    子类：设置 INFO / OUT_SUFFIX / START_TEXT，往 self.body 加内容、往 self.opts_row 加选项，
    在 load() 里填数据，实现 job_factory()。
    """
    back = Signal()
    start = Signal(str, object)          # 输出目录, 工厂 f(out_dir, progress=, log=, cancelled=) -> Job

    INFO = (("patient", "患者编号"), ("date", "检查日期"))
    ACCENT_INFO = ()
    OUT_SUFFIX = "_out"
    START_TEXT = "开始处理"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scan: ScanResult | None = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        body = QWidget()
        self.body = QVBoxLayout(body)
        self.body.setContentsMargins(24, 18, 24, 16)
        self.body.setSpacing(16)
        outer.addWidget(body, 1)

        il = QHBoxLayout()
        il.setSpacing(36)
        self.info_fields = {}
        for key, title in self.INFO:
            box = QVBoxLayout()
            box.setSpacing(2)
            box.addWidget(label(title, "Key"))
            v = label("—", "ValueAccent" if key in self.ACCENT_INFO else "Value")
            box.addWidget(v)
            self.info_fields[key] = v
            il.addLayout(box)
        il.addStretch(1)
        self.skipped = label("", "Warn")
        self.skipped.setToolTip("如 DICOMDIR、非 DICOM 文件，或被占用、无读取权限、已损坏的文件。它们不会出现在输出中。")
        il.addWidget(self.skipped, 0, Qt.AlignBottom)
        il.addSpacing(16)
        self.path_label = label("", "Faint")
        il.addWidget(self.path_label, 0, Qt.AlignBottom)
        il.addSpacing(-18)
        self.btn_back = button("重新选择", "link")
        self.btn_back.clicked.connect(self.back)
        il.addWidget(self.btn_back, 0, Qt.AlignBottom)
        self.body.addLayout(il)

        bottom = QWidget()
        bottom.setObjectName("BottomBar")
        bottom.setAttribute(Qt.WA_StyledBackground, True)
        self.bottom = QVBoxLayout(bottom)
        self.bottom.setContentsMargins(24, 14, 24, 14)
        self.bottom.setSpacing(12)
        r1 = QHBoxLayout()
        r1.setSpacing(12)
        r1.addWidget(label("输出到", "Muted"))
        self.out_edit = QLineEdit()
        self.out_edit.setMinimumWidth(320)
        r1.addWidget(self.out_edit, 3)
        b = button("更改", "link")
        b.clicked.connect(self._browse)
        r1.addWidget(b)
        r1.addSpacing(8)
        self.opts_row = QHBoxLayout()
        self.opts_row.setSpacing(12)
        r1.addLayout(self.opts_row)
        r1.addStretch(1)
        self.estimate = label("", "Muted")
        r1.addWidget(self.estimate)
        r1.addSpacing(6)
        self.btn_start = button(self.START_TEXT, "primary")
        self.btn_start.setMinimumWidth(128)
        self.btn_start.clicked.connect(lambda: self.start.emit(self.out_edit.text().strip(), self.job_factory()))
        r1.addWidget(self.btn_start)
        self.bottom.addLayout(r1)
        outer.addWidget(bottom)

    def load(self, scan: ScanResult):
        self.scan = scan
        base = scan.origin.resolve()
        if scan.source:                   # 压缩包：输出放在它旁边，去掉 .zip
            base = base.with_suffix("")
        self.out_edit.setText(str(base) + self.OUT_SUFFIX)
        self.out_edit.setCursorPosition(0)
        pats = scan.patients
        self.info_fields["patient"].setText(pats[0] + (f" 等 {len(pats)} 人" if len(pats) > 1 else "") if pats else "—")
        dates = scan.study_dates
        self.info_fields["date"].setText(fmt_date(dates[0]) + (" 等" if len(dates) > 1 else "") if dates else "—")
        self.path_label.setText(self.path_label.fontMetrics().elidedText(str(scan.origin), Qt.ElideMiddle, 420))
        self.path_label.setToolTip(str(scan.origin))
        self.skipped.setText(f"已跳过 {scan.n_skipped} 个无法识别的文件" if scan.n_skipped else "")

    def job_factory(self):
        raise NotImplementedError

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "选择输出文件夹", self.out_edit.text())
        if d:
            self.out_edit.setText(d)


def series_table(cols: list) -> QTableWidget:
    """确认页序列表的统一外观。"""
    t = QTableWidget(0, len(cols))
    t.setHorizontalHeaderLabels(cols)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(42)
    t.setShowGrid(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setFocusPolicy(Qt.NoFocus)
    t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    hh = t.horizontalHeader()
    hh.setHighlightSections(False)
    hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    return t


# ====================================================================== 0. 首页

class HomePage(QWidget):
    """功能选择：每个功能一张卡片。"""
    toolSelected = Signal(object)

    def __init__(self, tools: list, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(48, 0, 48, 24)
        lay.addStretch(2)
        head = label(APP_NAME, "Hero")
        head.setAlignment(Qt.AlignCenter)
        lay.addWidget(head)
        lay.addSpacing(12)
        sub = label("本机处理 · 原始数据只读", "Muted")
        sub.setAlignment(Qt.AlignCenter)
        lay.addWidget(sub)
        lay.addSpacing(44)
        grid = QGridLayout()
        grid.setSpacing(20)
        for i, tool in enumerate(tools):
            b = button("", "toolcard")
            b.setFixedSize(400, 196)
            cl = QVBoxLayout(b)
            cl.setContentsMargins(28, 26, 28, 22)
            cl.setSpacing(0)
            name = label(tool.name, "CardTitle")
            desc = label(tool.summary, "Muted", wrap=True)
            go = label("开始  →", "CardGo")
            icon = ToolIcon(tool.icon)
            for w in (icon, name, desc, go):
                w.setAttribute(Qt.WA_TransparentForMouseEvents)
            cl.addWidget(icon)
            cl.addSpacing(18)
            cl.addWidget(name)
            cl.addSpacing(6)
            cl.addWidget(desc, 1, Qt.AlignTop)
            cl.addWidget(go, 0, Qt.AlignRight)
            b.clicked.connect(lambda _=False, t=tool: self.toolSelected.emit(t))
            grid.addWidget(b, i // 2, i % 2)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addLayout(grid)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(3)


# ====================================================================== 3. 处理

class ProcessPage(QWidget):
    cancel = Signal()

    LEVEL_COLORS = {"info": T.MUTED, "ok": T.SUCCESS, "warn": T.WARN, "error": T.ERROR}

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 28, 0, 32)
        c = QWidget()
        c.setFixedWidth(760)
        cl = QVBoxLayout(c)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(14)
        top = QHBoxLayout()
        tl = QVBoxLayout()
        tl.setSpacing(4)
        self.title = label("正在处理", "H1")
        self.current = label("准备中…", "Muted")
        tl.addWidget(self.title)
        tl.addWidget(self.current)
        top.addLayout(tl, 1)
        self.percent = label("0%", "Big")
        self.percent.setStyleSheet(f"font-size: 40px; font-weight: 600; color: {T.ACCENT_HI};")
        top.addWidget(self.percent, 0, Qt.AlignRight | Qt.AlignBottom)
        cl.addLayout(top)
        self.bar = QProgressBar()
        self.bar.setMaximum(1000)
        # 百分比跟着进度条的动画数，而不是直接跳
        self.bar.valueChanged.connect(lambda v: self.percent.setText(f"{v // 10}%"))
        cl.addWidget(self.bar)
        stats = QHBoxLayout()
        self.lb_count = label("", "Muted")
        self.lb_time = label("", "Muted")
        stats.addWidget(self.lb_count)
        stats.addStretch(1)
        stats.addWidget(self.lb_time)
        cl.addLayout(stats)
        cl.addSpacing(16)
        br = QHBoxLayout()
        self.btn_log = button("显示详情", "ghost")
        self.btn_log.clicked.connect(lambda: self._show_log(not self.log.isVisible()))
        br.addWidget(self.btn_log)
        br.addStretch(1)
        self.btn_cancel = button("取消", "danger")
        self.btn_cancel.clicked.connect(self._cancel)
        br.addWidget(self.btn_cancel)
        cl.addLayout(br)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        self.log.setFixedHeight(260)
        self.log.setVisible(False)
        cl.addWidget(self.log)
        lay.addStretch(2)
        lay.addWidget(c, 0, Qt.AlignHCenter)
        lay.addStretch(3)
        self._t0 = 0.0
        self._timer = QTimer(self, interval=1000)
        self._timer.timeout.connect(self._tick_time)
        self._done = self._total = 0

    def _show_log(self, on: bool):
        self.log.setVisible(on)
        self.btn_log.setText("隐藏详情" if on else "显示详情")

    def begin(self, total: int, title: str):
        self._t0 = time.monotonic()
        self._done, self._total = 0, total
        self.title.setText(title)
        self.current.setText("准备中…")
        tween(self, lambda v: None, 0, 0, 0, key="_bar_anim")  # 停掉上一轮的进度动画
        self.bar.setValue(0)
        self.percent.setText("0%")
        self.log.clear()
        self.btn_cancel.setEnabled(True)
        self.btn_cancel.setText("取消")
        self._timer.start()
        self._tick_time()

    def on_progress(self, done: int, total: int, msg: str):
        self._done, self._total = done, total
        frac = done / max(1, total)
        tween(self, lambda v: self.bar.setValue(int(v)), self.bar.value(), int(frac * 1000), 250,
              key="_bar_anim")
        if msg:
            self.current.setText(msg)
        self._tick_time()

    def _tick_time(self):
        el = time.monotonic() - self._t0
        self.lb_count.setText(f"已处理 {self._done:,} / {self._total:,} 张")
        if self._done > 0 and self._done < self._total:
            remain = el / self._done * (self._total - self._done)
            self.lb_time.setText(f"已用时 {fmt_dur(el)}   ·   预计剩余 {fmt_dur(remain)}")
        else:
            self.lb_time.setText(f"已用时 {fmt_dur(el)}")

    def on_log(self, level: str, msg: str):
        color = self.LEVEL_COLORS.get(level, T.MUTED)
        stamp = time.strftime("%H:%M:%S")
        self.log.appendHtml(f"<span style='color:{T.FAINT}'>{stamp}</span>&nbsp;&nbsp;"
                            f"<span style='color:{color}'>{html.escape(msg)}</span>")

    def finish(self):
        self._timer.stop()

    def _cancel(self):
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.setText("正在取消…")
        self.cancel.emit()


# ====================================================================== 4. 完成

class DonePage(QWidget):
    restart = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(80, 8, 80, 32)
        lay.addStretch(1)
        head = QHBoxLayout()
        head.setSpacing(20)
        self.icon = StatusIcon()
        head.addWidget(self.icon, 0, Qt.AlignTop)
        hl = QVBoxLayout()
        hl.setSpacing(4)
        self.title = label("处理完成", "H1")
        self.subtitle = label("", "Muted", wrap=True)
        self.path = label("", "Mono")
        self.path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        hl.addWidget(self.title)
        hl.addWidget(self.subtitle)
        hl.addWidget(self.path)
        head.addLayout(hl, 1)
        lay.addLayout(head)
        lay.addSpacing(24)

        self.cards = QHBoxLayout()
        self.cards.setSpacing(14)
        lay.addLayout(self.cards)
        lay.addSpacing(24)

        files = self.files = card()
        fl = QVBoxLayout(files)
        fl.setContentsMargins(20, 14, 20, 14)
        fl.setSpacing(6)
        fl.addWidget(label("结果", "SectionTitle"))
        self.file_rows = QGridLayout()
        self.file_rows.setHorizontalSpacing(16)
        self.file_rows.setVerticalSpacing(4)
        self.file_rows.setColumnStretch(3, 1)
        fl.addLayout(self.file_rows)
        lay.addWidget(files)
        lay.addSpacing(24)

        btns = QHBoxLayout()
        btns.setSpacing(10)
        self.btn_open = button("打开输出文件夹", "primary")
        self.btn_report = button("查看处理报告")
        self.btn_new = button("处理新的检查")
        btns.addWidget(self.btn_open)
        btns.addWidget(self.btn_report)
        btns.addStretch(1)
        btns.addWidget(self.btn_new)
        lay.addLayout(btns)
        lay.addStretch(2)
        self.btn_new.clicked.connect(self.restart)

    def show_result(self, res, tool, open_path):
        self.result = res
        if res.fatal_error:
            kind, title = "error", "处理中断"
            sub = f"发生错误：{res.fatal_error}。已完成的部分保留在输出目录中。"
        elif res.cancelled:
            kind, title = "warn", "已取消"
            sub = "处理已被取消，已完成的部分保留在输出目录中。"
        elif res.n_errors:
            kind, title = "warn", f"处理完成，但有 {res.n_errors} 个错误"
            sub = "错误明细见下方。"
        else:
            kind, title = "ok", f"{tool.verb}完成"
            sub = tool.done_sub
        self.icon.set_kind(kind)
        self.title.setText(title)
        self.subtitle.setText(sub)
        self.path.setText(str(res.output_dir))
        _clear(self.cards)
        for t, v, accent in res.stat_cards() + [("处理用时", fmt_dur(res.seconds), False)]:
            c = StatCard(t, v, accent=T.ACCENT_HI if accent else T.TEXT)
            self.cards.addWidget(c)
            c.count_up()

        _clear(self.file_rows)
        i = 0
        for title, p, desc in [("处理报告", res.report_path, "处理参数、明细与错误，可打印存档"),
                               ("UID 对照表", res.mapping_path, "新旧 UID 对应关系，可用 Excel 打开"),
                               ("处理日志", res.log_path, "完整运行记录")] + res.extra_outputs:
            if not p:
                continue
            b = button(Path(p).name, "link")
            b.clicked.connect(lambda _=False, x=p: open_path(x))
            self.file_rows.addWidget(label(title, "Muted"), i, 0)
            self.file_rows.addWidget(b, i, 1, Qt.AlignLeft)
            self.file_rows.addWidget(label(desc, "Faint"), i, 2)
            i += 1
        errors = res.error_list()
        for p, msg in errors[:10]:
            self.file_rows.addWidget(label("错误", "Error"), i, 0)
            self.file_rows.addWidget(label(Path(p).name, "Muted"), i, 1)
            self.file_rows.addWidget(label(msg, "Faint", wrap=True), i, 2)
            i += 1
        if len(errors) > 10:
            self.file_rows.addWidget(label(f"… 共 {len(errors)} 个错误", "Faint"), i, 1)
            i += 1
        self.files.setVisible(i > 0)
        self.btn_report.setVisible(bool(res.report_path))
