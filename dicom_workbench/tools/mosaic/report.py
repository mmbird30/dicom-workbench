"""Mosaic 拆分：处理报告（HTML）与 UID 对照表（CSV）。"""
from __future__ import annotations

import csv
import html
from pathlib import Path

from ... import APP_NAME, ORG_NAME, VERSION
from ...core import fmt_date


def e(s) -> str:
    return html.escape("" if s is None else str(s))


def dur(sec: float) -> str:
    sec = int(round(sec))
    return f"{sec // 60} 分 {sec % 60} 秒" if sec >= 60 else f"{sec} 秒"


def write_csv(path: Path, headers: list, rows: list) -> Path:
    """headers: [(字段名, 表头)]。utf-8-sig：Excel 直接双击打开不乱码。"""
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow([h for _, h in headers])
        for row in rows:
            w.writerow([row[k] for k, _ in headers])
    return path


def status_of(res) -> tuple:
    if res.cancelled:
        return "已取消（部分完成）", "warn"
    if res.n_errors:
        return f"完成，存在 {res.n_errors} 个错误", "warn"
    return "全部成功", "ok"


def base_info_rows(res, patients: list, dates: list) -> list:
    """所有报告都有的「基本信息」行：[(标题, html)]。"""
    return [
        ("患者编号", e("、".join(patients) or "—")),
        ("检查日期", e("、".join(fmt_date(d) for d in dates) or "—")),
        ("输入目录", f"<span class='mono'>{e(res.input_dir)}</span>"),
        ("输出目录", f"<span class='mono'>{e(res.output_dir)}</span>"),
        ("开始时间", f"{res.started:%Y-%m-%d %H:%M:%S}"),
        ("结束时间", f"{(res.finished or res.started):%Y-%m-%d %H:%M:%S}"),
        ("操作人 / 计算机", f"{e(res.operator)} / {e(res.host)}"),
    ]


def table(headers: list, rows: list) -> str:
    """rows 里的单元格是已转义的 html。"""
    head = "".join(f"<th>{e(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    body = body or f'<tr><td colspan="{len(headers)}">无</td></tr>'
    return f'<div class="tbl"><table><tr>{head}</tr>{body}</table></div>'


def render_report(path: Path, res, title: str, cards: list, info_rows: list,
                  sections: list, note: str) -> Path:
    """cards: [(值, 标题)]；info_rows: [(标题, html)]；sections: [(小标题, html)]；note: html。"""
    status, cls = status_of(res)
    cards_html = "".join(f'<div class="card"><div class="v">{e(v)}</div><div class="k">{e(k)}</div></div>'
                         for v, k in cards)
    info_html = "".join(f"<tr><th>{e(k)}</th><td>{v}</td></tr>" for k, v in info_rows)
    sections_html = "".join(f"<h2>{e(t)}</h2>{body}" for t, body in sections)
    doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} - {e(APP_NAME)}</title>
<style>
:root {{ --fg:#1f2933; --muted:#62707d; --line:#e3e8ee; --accent:#8300D8; --ok:#15803d; --warn:#b45309; --bg:#f6f8fa; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--fg);
       font:14px/1.6 "Microsoft YaHei UI","Microsoft YaHei","PingFang SC",sans-serif; }}
.page {{ max-width:1100px; margin:32px auto; background:#fff; border:1px solid var(--line);
        border-radius:10px; padding:36px 44px; }}
header {{ display:flex; justify-content:space-between; align-items:flex-start;
          border-bottom:2px solid var(--accent); padding-bottom:16px; margin-bottom:24px; }}
h1 {{ font-size:22px; margin:0 0 4px; }}
.sub {{ color:var(--muted); font-size:13px; }}
.status {{ font-weight:600; padding:6px 14px; border-radius:999px; font-size:13px; white-space:nowrap; }}
.status.ok {{ color:var(--ok); background:#dcfce7; }}
.status.warn {{ color:var(--warn); background:#fef3c7; }}
h2 {{ font-size:15px; margin:28px 0 10px; padding-left:10px; border-left:3px solid var(--accent); }}
.cards {{ display:grid; grid-template-columns:repeat({max(1, len(cards))},1fr); gap:12px; }}
.card {{ border:1px solid var(--line); border-radius:8px; padding:12px 16px; }}
.card .v {{ font-size:22px; font-weight:700; }}
.card .k {{ color:var(--muted); font-size:12px; }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th, td {{ border-bottom:1px solid var(--line); padding:7px 8px; text-align:left; vertical-align:top; }}
th {{ background:#f3f5f8; font-weight:600; color:#3e4c59; }}
table.kv th {{ width:150px; background:none; color:var(--muted); font-weight:normal; }}
td.num {{ text-align:right; font-variant-numeric:tabular-nums; }}
.mono {{ font-family:Consolas,"Courier New",monospace; font-size:12px; word-break:break-all; }}
.tag {{ font-size:12px; padding:1px 8px; border-radius:4px; }}
.tag.split {{ background:#F1E6FC; color:#6A00B4; }}
.tag.copy {{ background:#eef0f3; color:#52606d; }}
.err {{ color:#b91c1c; font-weight:600; }}
.note {{ color:var(--muted); font-size:12px; margin-top:28px; border-top:1px solid var(--line); padding-top:12px; }}
@media (max-width:760px) {{ .page {{ margin:0; border-radius:0; padding:20px 16px; }} .cards {{ grid-template-columns:repeat(2,1fr); }}
  .tbl {{ overflow-x:auto; }} }}
@media print {{ body {{ background:#fff; }} .page {{ border:none; margin:0; max-width:none; }} }}
</style></head><body><div class="page">
<header>
  <div><h1>{e(title)}</h1>
  <div class="sub">{e(APP_NAME)} v{e(VERSION)}{(' · ' + e(ORG_NAME)) if ORG_NAME else ''}</div></div>
  <div class="status {cls}">{e(status)}</div>
</header>
<div class="cards">{cards_html}</div>
<h2>基本信息</h2>
<table class="kv">{info_html}</table>
{sections_html}
<div class="note">{note}</div>
</div></body></html>
"""
    path.write_text(doc, encoding="utf-8")
    return path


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
