"""重新生成 UID：处理报告（HTML）与 UID 对照表（CSV）。"""
from __future__ import annotations

from pathlib import Path

from ...core.report import base_info_rows, dur, e, render_report, table, write_csv

MAPPING_HEADERS = [
    ("file", "文件"),
    ("series_number", "序列号"),
    ("series_description", "序列描述"),
    ("old_study", "原 StudyInstanceUID"),
    ("new_study", "新 StudyInstanceUID"),
    ("old_series", "原 SeriesInstanceUID"),
    ("new_series", "新 SeriesInstanceUID"),
    ("old_sop", "原 SOPInstanceUID"),
    ("new_sop", "新 SOPInstanceUID"),
]


def write_mapping_csv(res, path: Path) -> Path:
    return write_csv(path, MAPPING_HEADERS, res.rows)


def write_report(res, path: Path, patients: list, dates: list) -> Path:
    mono = "<span class='mono'>{}</span>".format
    studies = [[mono(e(o)), mono(e(n))] for o, n in res.study_map.items()]
    errors = [[mono(e(p)), e(m)] for p, m in res.errors]
    if res.fatal_error:
        errors.append(["—", e(res.fatal_error)])
    info = base_info_rows(res, patients, dates) + [
        ("处理参数", "生成新的 Study / Series / SOP Instance UID，同步替换内部引用；"
                     + ("同时打包为 ZIP" if res.options and res.options.make_zip else "不打包")),
    ]
    if res.zip_path:
        info.append(("压缩包", mono(e(res.zip_path))))
    return render_report(
        path, res, "重新生成 UID 处理报告",
        cards=[(len(res.study_map), "检查 (Study)"), (len(res.series_map), "序列 (Series)"),
               (f"{res.n_written:,}", "已改写图像"), (dur(res.seconds), "处理用时")],
        info_rows=info,
        sections=[
            ("检查 UID 对照", table(["原 StudyInstanceUID", "新 StudyInstanceUID"], studies)),
            ("错误", table(["文件", "内容"], errors)),
        ],
        note="处理说明：同一个旧 UID 在整批文件中映射到同一个新 UID，ReferencedSOPInstanceUID 等内部引用同步替换，"
             "文件头 MediaStorageSOPInstanceUID 与 SOPInstanceUID 保持一致；像素数据与其它字段不变。"
             "新 UID 随机生成，同一份数据每次处理都会得到不同的新检查。"
             "原始数据只读，未做任何修改。逐个文件的 UID 对应关系见同目录下的「UID对照表」CSV 文件。",
    )
