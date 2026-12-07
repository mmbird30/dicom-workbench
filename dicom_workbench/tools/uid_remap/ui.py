"""重新生成 UID：确认页与功能描述。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QHeaderView, QTableWidgetItem, QVBoxLayout

from ...core import ScanResult
from ...gui import theme as T
from ...gui.pages import ReviewBase, series_table
from ...gui.tool import Tool
from ...gui.widgets import ToolIcon, card, label
from .processor import Options, UidRemapJob


class ReviewPage(ReviewBase):
    INFO = (("patient", "患者编号"), ("date", "检查日期"), ("studies", "检查"),
            ("series", "序列"), ("files", "DICOM 文件"))
    ACCENT_INFO = ("files",)
    OUT_SUFFIX = "_newuid"
    START_TEXT = "开始生成"

    COLS = ["序号", "描述", "模态", "张数", "所在检查"]

    def __init__(self, parent=None):
        super().__init__(parent)
        box = card()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 14, 0, 8)
        bl.setSpacing(6)
        title = label("以下所有序列都会生成新的 Study / Series / SOP UID", "SectionTitle")
        title.setContentsMargins(16, 0, 16, 0)
        bl.addWidget(title)
        hint = label("同一检查、同一序列内的图像仍然归在一起；内部引用同步更新；像素和其它信息不变；原始文件不会被修改。",
                     "Muted", wrap=True)
        hint.setContentsMargins(16, 0, 16, 4)
        bl.addWidget(hint)
        self.table = series_table(self.COLS)
        hh = self.table.horizontalHeader()
        for i, mode in enumerate([QHeaderView.ResizeToContents, QHeaderView.Stretch, QHeaderView.ResizeToContents,
                                  QHeaderView.ResizeToContents, QHeaderView.ResizeToContents]):
            hh.setSectionResizeMode(i, mode)
        bl.addWidget(self.table, 1)
        self.body.addWidget(box, 1)

        self.cb_zip = QCheckBox("同时打包为 ZIP")
        self.cb_zip.setToolTip("在输出文件夹旁边生成同名 .zip，只包含改写后的 DICOM，便于发送或上传")
        self.cb_zip.setChecked(True)
        self.opts_row.addWidget(self.cb_zip)

    def load(self, scan: ScanResult):
        super().load(scan)
        studies = {s.study_uid for s in scan.series}
        self.info_fields["studies"].setText(str(len(studies)))
        self.info_fields["series"].setText(str(len(scan.series)))
        self.info_fields["files"].setText(f"{scan.n_dicom:,}")
        study_no = {u: i + 1 for i, u in enumerate(dict.fromkeys(s.study_uid for s in scan.series))}
        self.table.setRowCount(len(scan.series))
        for i, s in enumerate(scan.series):
            date = s.study_date
            date = f"{date[:4]}-{date[4:6]}-{date[6:8]}" if len(date) == 8 else date
            vals = [str(s.number), s.description or "(无描述)", s.modality or "—", f"{len(s.files):,}",
                    f"#{study_no[s.study_uid]}  {date} {s.study_description}".strip()]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setToolTip(v)
                if c == 3:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(i, c, it)
        self.estimate.setText(f"将改写 <b style='color:{T.TEXT}'>{scan.n_dicom:,}</b> 张")
        self.btn_start.setEnabled(scan.n_dicom > 0)

    def job_factory(self):
        scan, opts = self.scan, Options(make_zip=self.cb_zip.isChecked())
        return lambda out_dir, **cb: UidRemapJob(scan, out_dir, opts, **cb)


TOOL = Tool(
    key="uid_remap",
    name="重新生成 UID",
    summary="为整个检查生成新的 Study / Series / SOP UID，可作为新检查重新导入 PACS 或上传平台。",
    hero="为检查生成新的 UID",
    hero_sub="把检查文件夹拖入窗口任意位置，改写后的副本输出到新文件夹，原始数据不变",
    verb="生成",
    done_sub="已为所有图像生成新的 UID，可作为新检查导入 PACS 或上传。",
    review_page=ReviewPage,
    icon="uid",
    hero_art=lambda: ToolIcon("uid", 112),
)
