"""Mosaic 拆分：处理报告（HTML）与 UID 对照表（CSV）。"""
from __future__ import annotations

from pathlib import Path

from ...core.report import base_info_rows, dur, e, render_report, table, write_csv

MAPPING_HEADERS = [
    ("series_number", "原序列号"),
    ("series_description", "序列描述"),
    ("time_point", "时间点"),
    ("slice", "层号"),
    ("instance_number", "新图像号"),
    ("source_series_instance_uid", "原 SeriesInstanceUID"),
    ("source_sop_instance_uid", "原 SOPInstanceUID"),
    ("new_series_instance_uid", "新 SeriesInstanceUID"),
    ("new_sop_instance_uid", "新 SOPInstanceUID"),
    ("output_file", "输出文件"),
]


def write_mapping_csv(res, path: Path) -> Path:
    return write_csv(path, MAPPING_HEADERS, res.uid_rows)


def write_report(res, path: Path) -> Path:
    o = res.options
    order = "按时间点逐个体积编号" if o.order == "time" else "同一层面的所有时间点连续编号"

    rows = []
    for r in res.series_results:
        s = r.series
        if r.action == "split":
            detail, action = f"{r.n_times} 个时间点 × {r.n_slices} 层", '<span class="tag split">拆分</span>'
        else:
            detail, action = "原样复制", '<span class="tag copy">复制</span>'
        err = f'<span class="err">{len(r.errors)}</span>' if r.errors else "0"
        uid = f"<span class='mono'>{e(r.new_series_uid)}</span>" if r.action == "split" else "—"
        rows.append([str(s.number), e(s.description), e(s.manufacturer), action, detail,
                     str(r.n_input), str(r.n_output), err, uid])

    errors = []
    for r in res.series_results:
        errors += [[e(r.series.display_name), f"<span class='mono'>{e(p)}</span>", e(msg)] for p, msg in r.errors]
        errors += [[e(r.series.display_name), "—", e(w)] for w in r.warnings]
    if res.fatal_error:
        errors.append(["—", "—", e(res.fatal_error)])

    patients = sorted({r.series.patient_id for r in res.series_results if r.series.patient_id})
    dates = sorted({r.series.study_date for r in res.series_results if r.series.study_date})
    info = base_info_rows(res, patients, dates) + [
        ("处理参数", f"{e(order)}；序列描述后缀「{e(o.suffix)}」；序列号偏移 {o.series_offset}；"
                     f"{'复制' if o.copy_others else '不复制'}非 Mosaic 序列")]
    return render_report(
        path, res, "Mosaic 序列拆分处理报告",
        cards=[(res.n_split_series, "拆分序列"), (f"{res.n_split_images:,}", "拆分输出图像"),
               (f"{res.n_copied:,}", "原样复制图像"), (dur(res.seconds), "处理用时")],
        info_rows=info,
        sections=[
            ("序列明细", table(["序列号", "序列描述", "厂商", "处理", "说明", "输入张数", "输出张数", "错误",
                                "新 SeriesInstanceUID"], rows)),
            ("错误与提示", table(["序列", "文件", "内容"], errors)),
        ],
        note="处理说明：Siemens Mosaic 图像按 NumberOfImagesInMosaic 方阵切分为单层图像，像素数据无损保留；"
             "每层 ImagePositionPatient 依据 CSA 头 SliceNormalVector 与 SpacingBetweenSlices 重新计算；"
             "拆分图像使用由原 UID 确定性派生的新 SeriesInstanceUID / SOPInstanceUID，"
             "并在 SourceImageSequence 中引用原始 Mosaic 图像。"
             "原始数据只读，未做任何修改。逐张 UID 对应关系见同目录下的「UID对照表」CSV 文件。",
    )
