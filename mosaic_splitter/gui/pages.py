"""四个页面：选择数据 / 确认序列 / 拆分处理 / 完成。"""
from __future__ import annotations

import html
import time
from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLineEdit, QPlainTextEdit, QProgressBar,
                               QPushButton, QSlider, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ..core import Options, ScanResult, SeriesInfo
from ..core.preview import MosaicPreview, load_mosaic
from . import theme as T
from .widgets import Badge, HeroArt, ImageView, StatCard, StatusIcon, card, label, soft


def button(text, kind="", parent=None) -> QPushButton:
    b = QPushButton(text, parent)
    if kind:
        b.setProperty("kind", kind)
    b.setCursor(Qt.PointingHandCursor)
    return b


def fmt_date(d: str) -> str:
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) == 8 and d.isdigit() else (d or "—")


def fmt_dur(sec: float) -> str:
    sec = int(max(0, sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


# ====================================================================== 1. 选择

class SelectPage(QWidget):
    """首页：整个页面都可拖入文件夹；底部列出最近处理过的检查。"""
    folderSelected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self._hover = False
        self._busy = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(48, 0, 48, 24)
        lay.setSpacing(0)
        lay.addStretch(2)
        lay.addWidget(HeroArt(), 0, Qt.AlignHCenter)
        lay.addSpacing(30)
        self.head = label("把 Mosaic 拼图拆分为单层 DICOM", "Hero")
        self.head.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.head)
        lay.addSpacing(10)
        self.sub = label("把检查文件夹拖入窗口任意位置，自动识别 Siemens BOLD / DTI 等 Mosaic 序列", "Muted")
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

        facts = QHBoxLayout()
        facts.setSpacing(28)
        facts.addStretch(1)
        for t in ("像素无损", "层面位置精确重算", "自动生成处理报告与 UID 对照表", "原始数据只读"):
            facts.addWidget(label(f"<span style='color:{T.ACCENT_HI}'>●</span>&nbsp;&nbsp;{t}", "Fact"))
        facts.addStretch(1)
        lay.addLayout(facts)
        lay.addStretch(2)

        # 最近处理
        self.recent_box = QWidget()
        self.recent_box.setFixedWidth(660)
        self.recent_lay = QVBoxLayout(self.recent_box)
        self.recent_lay.setContentsMargins(0, 0, 0, 0)
        self.recent_lay.setSpacing(2)
        self.recent_box.setVisible(False)
        lay.addWidget(self.recent_box, 0, Qt.AlignHCenter)

    # ---- 最近处理
    def set_recent(self, items: list):
        while self.recent_lay.count():
            it = self.recent_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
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

    def show_error(self, msg: str):
        self.error.setText(msg)
        self.error.setVisible(True)

    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "选择检查文件夹")
        if d:
            self.folderSelected.emit(d)

    # ---- 拖放
    def dragEnterEvent(self, e):
        if not self._busy and e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._hover = True
            self.update()

    def dragLeaveEvent(self, _):
        self._hover = False
        self.update()

    def dropEvent(self, e):
        self._hover = False
        self.update()
        urls = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if urls:
            self.folderSelected.emit(urls[0])

    def paintEvent(self, _):
        if not self._hover:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(16, 16, -16, -16)
        p.setBrush(soft(T.ACCENT, 22))
        pen = QPen(QColor(T.ACCENT_HI), 1.6, Qt.DashLine)
        pen.setDashPattern([6, 5])
        p.setPen(pen)
        p.drawRoundedRect(r, 16, 16)


# ====================================================================== 2. 确认

class ReviewPage(QWidget):
    back = Signal()
    start = Signal(list, str, object)        # selected uids, out dir, Options

    COLS = ["", "序号", "描述", "原始张数", "类型", "拆分后"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scan: ScanResult | None = None
        self._rows: list[SeriesInfo] = []
        self._cache: OrderedDict = OrderedDict()
        self._current: SeriesInfo | None = None
        self._preview: MosaicPreview | None = None
        self._out_dir_user_set = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(24, 18, 24, 16)
        lay.setSpacing(16)
        outer.addWidget(body, 1)

        # 顶部检查信息（不装卡片，直接一行）
        il = QHBoxLayout()
        il.setSpacing(36)
        self.info_fields = {}
        for key, title in (("patient", "患者编号"), ("date", "检查日期"), ("series", "序列"),
                           ("mosaic", "Mosaic 序列"), ("files", "DICOM 文件")):
            box = QVBoxLayout()
            box.setSpacing(2)
            box.addWidget(label(title, "Key"))
            v = label("—", "ValueAccent" if key == "mosaic" else "Value")
            box.addWidget(v)
            self.info_fields[key] = v
            il.addLayout(box)
        il.addStretch(1)
        self.path_label = label("", "Faint")
        il.addWidget(self.path_label, 0, Qt.AlignBottom)
        il.addSpacing(-18)
        self.btn_back = button("重新选择", "link")
        self.btn_back.clicked.connect(self.back)
        il.addWidget(self.btn_back, 0, Qt.AlignBottom)
        lay.addLayout(il)

        # 中部：序列表 + 预览
        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        left = card()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 14, 0, 8)
        ll.setSpacing(6)
        hl = QHBoxLayout()
        hl.setContentsMargins(16, 0, 16, 0)
        hl.addWidget(label("序列", "SectionTitle"))
        hl.addStretch(1)
        self.sel_hint = label("", "Muted")
        hl.addWidget(self.sel_hint)
        ll.addLayout(hl)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(42)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        hh = self.table.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for i, mode in enumerate([QHeaderView.Fixed, QHeaderView.ResizeToContents, QHeaderView.Stretch,
                                  QHeaderView.ResizeToContents, QHeaderView.Fixed, QHeaderView.ResizeToContents]):
            hh.setSectionResizeMode(i, mode)
        self.table.setColumnWidth(0, 44)
        self.table.setColumnWidth(4, 92)
        self.table.horizontalHeaderItem(3).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.itemSelectionChanged.connect(self._on_row_selected)
        ll.addWidget(self.table)
        split.addWidget(left)

        right = card()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(16, 14, 16, 14)
        rl.setSpacing(12)
        th = QHBoxLayout()
        th.addWidget(label("预览", "SectionTitle"))
        th.addStretch(1)
        self.preview_title = label("", "Muted")
        th.addWidget(self.preview_title)
        rl.addLayout(th)
        views = QHBoxLayout()
        views.setSpacing(12)
        self.view_mosaic = ImageView("原始 Mosaic")
        self.view_tile = ImageView("拆分后单层")
        self.view_mosaic.placeholder = self.view_tile.placeholder = "选择左侧 Mosaic 序列查看预览"
        views.addWidget(self.view_mosaic, 1)
        views.addWidget(self.view_tile, 1)
        rl.addLayout(views, 1)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        self.sl_time = QSlider(Qt.Horizontal)
        self.sl_slice = QSlider(Qt.Horizontal)
        self.lb_time = label("")
        self.lb_slice = label("")
        for lb in (self.lb_time, self.lb_slice):
            lb.setMinimumWidth(70)
            lb.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        grid.addWidget(label("时间点", "Muted"), 0, 0)
        grid.addWidget(self.sl_time, 0, 1)
        grid.addWidget(self.lb_time, 0, 2)
        grid.addWidget(label("层面", "Muted"), 1, 0)
        grid.addWidget(self.sl_slice, 1, 1)
        grid.addWidget(self.lb_slice, 1, 2)
        rl.addLayout(grid)
        self.geo_label = label("", "Faint", wrap=True)
        rl.addWidget(self.geo_label)
        self._time_timer = QTimer(self, singleShot=True, interval=60)
        self._time_timer.timeout.connect(self._load_time_point)
        self.sl_time.valueChanged.connect(lambda _: self._time_timer.start())
        self.sl_slice.valueChanged.connect(self._render_slice)
        split.addWidget(right)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        split.setSizes([600, 640])
        left.setMinimumWidth(520)
        right.setMinimumWidth(480)
        lay.addWidget(split, 1)

        # 底部操作栏（通栏）
        bottom = QWidget()
        bottom.setObjectName("BottomBar")
        bottom.setAttribute(Qt.WA_StyledBackground, True)
        bl = QVBoxLayout(bottom)
        bl.setContentsMargins(24, 14, 24, 14)
        bl.setSpacing(12)
        r1 = QHBoxLayout()
        r1.setSpacing(12)
        r1.addWidget(label("输出到", "Muted"))
        self.out_edit = QLineEdit()
        self.out_edit.setMinimumWidth(320)
        self.out_edit.textEdited.connect(lambda _: setattr(self, "_out_dir_user_set", True))
        r1.addWidget(self.out_edit, 3)
        b = button("更改", "link")
        b.clicked.connect(self._browse)
        r1.addWidget(b)
        r1.addSpacing(8)
        self.cb_copy = QCheckBox("同时复制其他序列")
        self.cb_copy.setToolTip("把非 Mosaic 序列原样复制到输出目录，保持检查完整，便于整体导入阅片软件")
        self.cb_copy.setChecked(True)
        self.cb_copy.toggled.connect(self._refresh_estimates)
        r1.addWidget(self.cb_copy)
        self.btn_adv = button("高级", "ghost")
        self.btn_adv.setIcon(QIcon(str(T.asset("chevron.svg"))))
        self.btn_adv.setLayoutDirection(Qt.RightToLeft)
        self.btn_adv.clicked.connect(self._toggle_adv)
        r1.addWidget(self.btn_adv)
        r1.addStretch(1)
        self.estimate = label("", "Muted")
        r1.addWidget(self.estimate)
        r1.addSpacing(6)
        self.btn_start = button("开始拆分", "primary")
        self.btn_start.setMinimumWidth(128)
        self.btn_start.clicked.connect(self._emit_start)
        r1.addWidget(self.btn_start)
        bl.addLayout(r1)

        self.adv = QFrame()
        al = QHBoxLayout(self.adv)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(10)
        al.addWidget(label("图像编号方式", "Muted"))
        self.cmb_order = QComboBox()
        self.cmb_order.addItem("按时间点逐个体积（推荐）", "time")
        self.cmb_order.addItem("同一层面的所有时间点连续", "slice")
        al.addWidget(self.cmb_order)
        al.addSpacing(20)
        al.addWidget(label("序列描述后缀", "Muted"))
        self.ed_suffix = QLineEdit("_UNMOSAIC")
        self.ed_suffix.setMaximumWidth(140)
        al.addWidget(self.ed_suffix)
        al.addSpacing(20)
        al.addWidget(label("序列号偏移", "Muted"))
        self.sp_offset = QSpinBox()
        self.sp_offset.setRange(0, 99000)
        self.sp_offset.setMaximumWidth(90)
        al.addWidget(self.sp_offset)
        al.addStretch(1)
        self.adv.setVisible(False)
        bl.addWidget(self.adv)
        outer.addWidget(bottom)

    # ------------------------------------------------------------ 填充数据
    def load(self, scan: ScanResult):
        self.scan = scan
        self._cache.clear()
        self._rows = list(scan.series)
        self._out_dir_user_set = False
        self.out_edit.setText(str(scan.root.resolve()) + "_split")
        self.out_edit.setCursorPosition(0)
        pats = scan.patients
        self.info_fields["patient"].setText(pats[0] + (f" 等 {len(pats)} 人" if len(pats) > 1 else "") if pats else "—")
        dates = scan.study_dates
        self.info_fields["date"].setText(fmt_date(dates[0]) + (" 等" if len(dates) > 1 else "") if dates else "—")
        self.info_fields["series"].setText(str(len(scan.series)))
        n_m = len(scan.mosaic_series)
        self.info_fields["mosaic"].setText(str(n_m))
        self.info_fields["mosaic"].setStyleSheet("" if n_m else f"color: {T.WARN};")
        self.info_fields["files"].setText(f"{scan.n_dicom:,}")
        self.path_label.setText(self.path_label.fontMetrics().elidedText(str(scan.root), Qt.ElideMiddle, 420))
        self.path_label.setToolTip(str(scan.root))

        self.table.blockSignals(True)
        self.table.setRowCount(len(self._rows))
        for i, s in enumerate(self._rows):
            chk = QTableWidgetItem()
            if s.is_mosaic:
                chk.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
                chk.setCheckState(Qt.Checked)
            else:
                chk.setFlags(Qt.ItemIsSelectable)
            self.table.setItem(i, 0, chk)
            vals = [str(s.number), s.description or "(无描述)", f"{len(s.files):,}"]
            for c, v in enumerate(vals, start=1):
                it = QTableWidgetItem(v)
                it.setToolTip(f"{v}\n厂商：{s.manufacturer or '—'}" if c == 2 else v)
                if c == 3:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                it.setForeground(QColor(T.TEXT if s.is_mosaic else T.MUTED))
                self.table.setItem(i, c, it)
            self.table.setCellWidget(i, 4, Badge("mosaic" if s.is_mosaic else "plain"))
            self.table.setItem(i, 5, QTableWidgetItem(""))
        self.table.blockSignals(False)
        self._refresh_estimates()
        first = next((i for i, s in enumerate(self._rows) if s.is_mosaic), 0 if self._rows else -1)
        if first >= 0:
            self.table.selectRow(first)
        else:
            self._show_preview(None)

    def selected_uids(self) -> list:
        out = []
        for i, s in enumerate(self._rows):
            it = self.table.item(i, 0)
            if s.is_mosaic and it and it.checkState() == Qt.Checked:
                out.append(s.series_uid)
        return out

    def _refresh_estimates(self):
        if not self.scan:
            return
        sel = set(self.selected_uids())
        copy = self.cb_copy.isChecked()
        total_split = total_copy = 0
        self.table.blockSignals(True)
        for i, s in enumerate(self._rows):
            it = self.table.item(i, 5)
            if s.is_mosaic:
                on = s.series_uid in sel
                it.setText(f"{s.n_times} × {s.n_slices} = {s.estimated_output:,}" if on else "不处理")
                it.setForeground(QColor(T.TEXT if on else T.FAINT))
                total_split += s.estimated_output if on else 0
            else:
                it.setText("原样复制" if copy else "不处理")
                it.setForeground(QColor(T.MUTED if copy else T.FAINT))
                total_copy += len(s.files) if copy else 0
        self.table.blockSignals(False)
        n_sel = len(sel)
        self.sel_hint.setText(f"已选 {n_sel} / {len(self.scan.mosaic_series)} 个 Mosaic 序列")
        txt = f"将输出 <b style='color:{T.TEXT}'>{total_split:,}</b> 张"
        if copy and total_copy:
            txt += f" · 复制 {total_copy:,} 张"
        self.estimate.setText(txt)
        self.btn_start.setEnabled(n_sel > 0)
        self.btn_start.setToolTip("" if n_sel else "没有选中任何 Mosaic 序列")

    def _on_item_changed(self, item):
        if item.column() == 0:
            self._refresh_estimates()

    # ------------------------------------------------------------ 预览
    def _on_row_selected(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        s = self._rows[rows[0].row()]
        self._show_preview(s)

    def _show_preview(self, s: SeriesInfo | None):
        self._current = s
        enabled = bool(s and s.is_mosaic)
        for w in (self.sl_time, self.sl_slice):
            w.setEnabled(enabled)
        if not enabled:
            self._preview = None
            msg = "该序列不是 Mosaic，无需拆分" if s else "未检测到序列"
            self.view_mosaic.placeholder = self.view_tile.placeholder = msg
            self.view_tile.caption = "拆分后单层"
            self.view_mosaic.set_image(None)
            self.view_tile.set_image(None)
            self.preview_title.setText(s.display_name if s else "")
            self.lb_time.setText("")
            self.lb_slice.setText("")
            self.geo_label.setText("")
            return
        self.preview_title.setText(s.display_name)
        for sl, n in ((self.sl_time, s.n_times), (self.sl_slice, s.n_slices)):
            sl.blockSignals(True)
            sl.setRange(0, max(0, n - 1))
            sl.setValue(0)
            sl.blockSignals(False)
        self.sl_slice.setValue(min(s.n_slices // 2, s.n_slices - 1))
        self._load_time_point()

    def _load_time_point(self):
        s = self._current
        if not s or not s.is_mosaic:
            return
        t = self.sl_time.value()
        key = (s.series_uid, t)
        pv = self._cache.get(key)
        if pv is None:
            try:
                pv = load_mosaic(s.mosaic_files[t][0])
            except Exception as e:
                self._preview = None
                self.view_mosaic.placeholder = f"预览失败：{e}"
                self.view_mosaic.set_image(None)
                self.view_tile.set_image(None)
                return
            self._cache[key] = pv
            while len(self._cache) > 12:
                self._cache.popitem(last=False)
        self._preview = pv
        self.lb_time.setText(f"{t + 1} / {s.n_times}")
        self._render_slice()

    def _render_slice(self):
        pv, s = self._preview, self._current
        if pv is None or s is None:
            return
        k = min(self.sl_slice.value(), pv.geo.n_slices - 1)
        g = pv.geo
        self.lb_slice.setText(f"{k + 1} / {g.n_slices}")
        self.view_mosaic.set_image(pv.mosaic, pv.tile_rect(k),
                                   f"{pv.mosaic.shape[1]}×{pv.mosaic.shape[0]} · {g.grid}×{g.grid}")
        self.view_tile.caption = f"第 {k + 1} 层"
        self.view_tile.set_image(pv.tile(k), None, f"{g.tile_cols}×{g.tile_rows}")
        pos = g.slice_position(k)
        self.geo_label.setText(
            f"层间距 {g.spacing:g} mm　·　位置 ({pos[0]:.1f}, {pos[1]:.1f}, {pos[2]:.1f}) mm"
            f"　·　法向 ({g.normal[0]:.3f}, {g.normal[1]:.3f}, {g.normal[2]:.3f})")

    # ------------------------------------------------------------ 其它
    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "选择输出文件夹", self.out_edit.text())
        if d:
            self.out_edit.setText(d)
            self._out_dir_user_set = True

    def _toggle_adv(self):
        v = not self.adv.isVisible()
        self.adv.setVisible(v)
        self.btn_adv.setText("收起" if v else "高级")

    def options(self) -> Options:
        return Options(order=self.cmb_order.currentData(), suffix=self.ed_suffix.text().strip(),
                       series_offset=self.sp_offset.value(), copy_others=self.cb_copy.isChecked())

    def _emit_start(self):
        self.start.emit(self.selected_uids(), self.out_edit.text().strip(), self.options())


# ====================================================================== 3. 处理

class ProcessPage(QWidget):
    cancel = Signal()

    LEVEL_COLORS = {"info": T.MUTED, "ok": T.SUCCESS, "warn": T.WARN, "error": T.ERROR}

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(80, 28, 80, 32)
        c = card()
        cl = QVBoxLayout(c)
        cl.setContentsMargins(36, 30, 36, 28)
        cl.setSpacing(12)
        top = QHBoxLayout()
        tl = QVBoxLayout()
        tl.setSpacing(4)
        self.title = label("正在拆分", "H1")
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
        cl.addWidget(self.bar)
        stats = QHBoxLayout()
        self.lb_count = label("", "Muted")
        self.lb_time = label("", "Muted")
        stats.addWidget(self.lb_count)
        stats.addStretch(1)
        stats.addWidget(self.lb_time)
        cl.addLayout(stats)
        cl.addSpacing(8)
        cl.addWidget(label("处理日志", "SectionTitle"))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        cl.addWidget(self.log, 1)
        br = QHBoxLayout()
        br.addStretch(1)
        self.btn_cancel = button("取消", "danger")
        self.btn_cancel.clicked.connect(self._cancel)
        br.addWidget(self.btn_cancel)
        cl.addLayout(br)
        lay.addWidget(c, 1)
        self._t0 = 0.0
        self._timer = QTimer(self, interval=1000)
        self._timer.timeout.connect(self._tick_time)
        self._done = self._total = 0

    def begin(self, total: int):
        self._t0 = time.monotonic()
        self._done, self._total = 0, total
        self.title.setText("正在拆分")
        self.current.setText("准备中…")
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
        self.bar.setValue(int(frac * 1000))
        self.percent.setText(f"{int(frac * 100)}%")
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
        self.title = label("拆分完成", "H1")
        self.subtitle = label("", "Muted", wrap=True)
        self.path = label("", "Mono")
        self.path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        hl.addWidget(self.title)
        hl.addWidget(self.subtitle)
        hl.addWidget(self.path)
        head.addLayout(hl, 1)
        lay.addLayout(head)
        lay.addSpacing(24)

        cards = QHBoxLayout()
        cards.setSpacing(14)
        self.c_series = StatCard("拆分序列")
        self.c_images = StatCard("拆分输出图像", accent=T.ACCENT_HI)
        self.c_copied = StatCard("原样复制图像")
        self.c_time = StatCard("处理用时")
        for c in (self.c_series, self.c_images, self.c_copied, self.c_time):
            cards.addWidget(c)
        lay.addLayout(cards)
        lay.addSpacing(24)

        files = card()
        fl = QVBoxLayout(files)
        fl.setContentsMargins(20, 14, 20, 14)
        fl.setSpacing(6)
        fl.addWidget(label("输出文件", "SectionTitle"))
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

    def _clear_files(self):
        while self.file_rows.count():
            it = self.file_rows.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def show_result(self, res, open_path):
        from .. import core  # noqa: F401
        self.result = res
        if res.fatal_error:
            kind, title = "error", "处理中断"
            sub = f"发生错误：{res.fatal_error}。已完成的部分保留在输出目录中。"
        elif res.cancelled:
            kind, title = "warn", "已取消"
            sub = "处理已被取消，已完成的部分保留在输出目录中。"
        elif res.n_errors:
            kind, title = "warn", f"处理完成，但有 {res.n_errors} 个错误"
            sub = "请查看处理报告中的错误明细。"
        else:
            kind, title = "ok", "拆分完成"
            sub = "所有选中的 Mosaic 序列已成功拆分为单层 DICOM，可直接导入阅片软件。"
        self.icon.set_kind(kind)
        self.title.setText(title)
        self.subtitle.setText(sub)
        self.path.setText(str(res.output_dir))
        self.c_series.set_value(str(res.n_split_series))
        self.c_images.set_value(f"{res.n_split_images:,}")
        self.c_copied.set_value(f"{res.n_copied:,}")
        self.c_time.set_value(fmt_dur(res.seconds))

        self._clear_files()
        i = 0
        for title, p, desc in (("处理报告", res.report_path, "处理参数、序列明细与错误，可打印存档"),
                               ("UID 对照表", res.mapping_path, "每张拆分图像与原始 Mosaic 的 UID 对应关系，可用 Excel 打开"),
                               ("处理日志", res.log_path, "完整运行记录")):
            if not p:
                continue
            b = button(Path(p).name, "link")
            b.clicked.connect(lambda _=False, x=p: open_path(x))
            self.file_rows.addWidget(label(title, "Muted"), i, 0)
            self.file_rows.addWidget(b, i, 1, Qt.AlignLeft)
            self.file_rows.addWidget(label(desc, "Faint"), i, 2)
            i += 1
        self.btn_report.setEnabled(bool(res.report_path))
