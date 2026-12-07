"""Mosaic 序列拆分：确认页与功能描述。"""
from __future__ import annotations

from collections import OrderedDict

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLineEdit,
                               QSlider, QSpinBox, QSplitter, QTableWidgetItem, QVBoxLayout)

from ...core import ScanResult, SeriesInfo
from ...gui import theme as T
from ...gui.pages import ReviewBase, button, series_table
from ...gui.tool import Tool
from ...gui.widgets import Badge, HeroArt, ImageView, card, label
from .preview import MosaicPreview, load_mosaic
from .processor import Options, Processor


class ReviewPage(ReviewBase):
    INFO = (("patient", "患者编号"), ("date", "检查日期"), ("series", "序列"),
            ("mosaic", "Mosaic 序列"), ("files", "DICOM 文件"))
    ACCENT_INFO = ("mosaic",)
    OUT_SUFFIX = "_split"
    START_TEXT = "开始拆分"

    COLS = ["", "序号", "描述", "原始张数", "类型", "拆分后"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: list[SeriesInfo] = []
        self._cache: OrderedDict = OrderedDict()
        self._current: SeriesInfo | None = None
        self._preview: MosaicPreview | None = None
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
        self.table = series_table(self.COLS)
        hh = self.table.horizontalHeader()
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
        self.body.addWidget(split, 1)

        self.cb_copy = QCheckBox("同时复制其他序列")
        self.cb_copy.setToolTip("把非 Mosaic 序列原样复制到输出目录，保持检查完整，便于整体导入阅片软件")
        self.cb_copy.setChecked(True)
        self.cb_copy.toggled.connect(self._refresh_estimates)
        self.opts_row.addWidget(self.cb_copy)
        self.btn_adv = button("高级", "ghost")
        self.btn_adv.setIcon(QIcon(str(T.asset("chevron.svg"))))
        self.btn_adv.setLayoutDirection(Qt.RightToLeft)
        self.btn_adv.clicked.connect(self._toggle_adv)
        self.opts_row.addWidget(self.btn_adv)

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
        self.bottom.addWidget(self.adv)

    # ------------------------------------------------------------ 填充数据
    def load(self, scan: ScanResult):
        super().load(scan)
        self._cache.clear()
        self._rows = list(scan.series)
        self.info_fields["series"].setText(str(len(scan.series)))
        n_m = len(scan.mosaic_series)
        self.info_fields["mosaic"].setText(str(n_m))
        self.info_fields["mosaic"].setStyleSheet("" if n_m else f"color: {T.WARN};")
        self.info_fields["files"].setText(f"{scan.n_dicom:,}")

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
    def _toggle_adv(self):
        v = not self.adv.isVisible()
        self.adv.setVisible(v)
        self.btn_adv.setText("收起" if v else "高级")

    def options(self) -> Options:
        return Options(order=self.cmb_order.currentData(), suffix=self.ed_suffix.text().strip(),
                       series_offset=self.sp_offset.value(), copy_others=self.cb_copy.isChecked())

    def job_factory(self):
        scan, selected, opts = self.scan, self.selected_uids(), self.options()
        return lambda out_dir, **cb: Processor(scan, selected, out_dir, opts, **cb)


def _notice(scan: ScanResult) -> str:
    if scan.mosaic_series:
        return ""
    return "该检查中没有检测到 Mosaic 序列，无需拆分。\n\nMosaic 序列通常来自 Siemens 设备的 BOLD / DTI 扫描。"


TOOL = Tool(
    key="mosaic",
    name="Mosaic 序列拆分",
    summary="把 Siemens BOLD / DTI 的 Mosaic 拼图无损拆分为标准单层 DICOM，重算层面位置。",
    hero="把 Mosaic 拼图拆分为单层 DICOM",
    hero_sub="把检查文件夹拖入窗口任意位置，自动识别 Siemens BOLD / DTI 等 Mosaic 序列",
    facts=("像素无损", "层面位置精确重算", "自动生成处理报告与 UID 对照表", "原始数据只读"),
    verb="拆分",
    done_sub="所有选中的 Mosaic 序列已成功拆分为单层 DICOM，可直接导入阅片软件。",
    review_page=ReviewPage,
    hero_art=HeroArt,
    scan_notice=_notice,
)


