"""处理报告（HTML）与 UID 对照表（CSV）。"""
from __future__ import annotations

import csv
import html
from pathlib import Path

from .. import APP_NAME, ORG_NAME, VERSION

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
    # utf-8-sig：Excel 直接双击打开不乱码
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow([h for _, h in MAPPING_HEADERS])
        for row in res.uid_rows:
            w.writerow([row[k] for k, _ in MAPPING_HEADERS])
    return path


def _e(s) -> str:
    return html.escape("" if s is None else str(s))


def _dur(sec: float) -> str:
    sec = int(round(sec))
    return f"{sec // 60} 分 {sec % 60} 秒" if sec >= 60 else f"{sec} 秒"


def _fmt_date(d: str) -> str:
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) == 8 and d.isdigit() else d


def write_report(res, path: Path) -> Path:
    if res.cancelled:
        status, cls = "已取消（部分完成）", "warn"
    elif res.n_errors:
        status, cls = f"完成，存在 {res.n_errors} 个错误", "warn"
    else:
        status, cls = "全部成功", "ok"
    o = res.options
    order = "按时间点逐个体积编号" if o.order == "time" else "同一层面的所有时间点连续编号"

    rows = []
    for r in res.series_results:
        s = r.series
        if r.action == "split":
            detail = f"{r.n_times} 个时间点 × {r.n_slices} 层"
            action = '<span class="tag split">拆分</span>'
        else:
            detail = "原样复制"
            action = '<span class="tag copy">复制</span>'
        err = (f'<span class="err">{len(r.errors)}</span>' if r.errors else "0")
        rows.append(
            f"<tr><td>{s.number}</td><td>{_e(s.description)}</td><td>{_e(s.manufacturer)}</td>"
            f"<td>{action}</td><td>{detail}</td><td class='num'>{r.n_input}</td>"
            f"<td class='num'>{r.n_output}</td><td class='num'>{err}</td>"
            f"<td class='mono'>{_e(r.new_series_uid) if r.action == 'split' else '—'}</td></tr>")

    errors = []
    for r in res.series_results:
        for p, msg in r.errors:
            errors.append(f"<tr><td>{_e(r.series.display_name)}</td><td class='mono'>{_e(p)}</td><td>{_e(msg)}</td></tr>")
        for w in r.warnings:
            errors.append(f"<tr><td>{_e(r.series.display_name)}</td><td>—</td><td>{_e(w)}</td></tr>")
    if res.fatal_error:
        errors.append(f"<tr><td>—</td><td>—</td><td>{_e(res.fatal_error)}</td></tr>")

    patients = sorted({r.series.patient_id for r in res.series_results if r.series.patient_id})
    dates = sorted({_fmt_date(r.series.study_date) for r in res.series_results if r.series.study_date})

    doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>处理报告 - {_e(APP_NAME)}</title>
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
.cards {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; }}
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
  <div><h1>Mosaic 序列拆分处理报告</h1>
  <div class="sub">{_e(APP_NAME)} v{_e(VERSION)}{(' · ' + _e(ORG_NAME)) if ORG_NAME else ''}</div></div>
  <div class="status {cls}">{_e(status)}</div>
</header>

<div class="cards">
  <div class="card"><div class="v">{res.n_split_series}</div><div class="k">拆分序列</div></div>
  <div class="card"><div class="v">{res.n_split_images:,}</div><div class="k">拆分输出图像</div></div>
  <div class="card"><div class="v">{res.n_copied:,}</div><div class="k">原样复制图像</div></div>
  <div class="card"><div class="v">{_dur(res.seconds)}</div><div class="k">处理用时</div></div>
</div>

<h2>基本信息</h2>
<table class="kv">
<tr><th>患者编号</th><td>{_e('、'.join(patients) or '—')}</td></tr>
<tr><th>检查日期</th><td>{_e('、'.join(dates) or '—')}</td></tr>
<tr><th>输入目录</th><td class="mono">{_e(res.input_dir)}</td></tr>
<tr><th>输出目录</th><td class="mono">{_e(res.output_dir)}</td></tr>
<tr><th>开始时间</th><td>{res.started:%Y-%m-%d %H:%M:%S}</td></tr>
<tr><th>结束时间</th><td>{(res.finished or res.started):%Y-%m-%d %H:%M:%S}</td></tr>
<tr><th>操作人 / 计算机</th><td>{_e(res.operator)} / {_e(res.host)}</td></tr>
<tr><th>处理参数</th><td>{_e(order)}；序列描述后缀「{_e(o.suffix)}」；序列号偏移 {o.series_offset}；{'复制' if o.copy_others else '不复制'}非 Mosaic 序列</td></tr>
</table>

<h2>序列明细</h2>
<div class="tbl"><table>
<tr><th>序列号</th><th>序列描述</th><th>厂商</th><th>处理</th><th>说明</th><th>输入张数</th><th>输出张数</th><th>错误</th><th>新 SeriesInstanceUID</th></tr>
{''.join(rows) or '<tr><td colspan="9">无</td></tr>'}
</table></div>

<h2>错误与提示</h2>
<div class="tbl"><table>
<tr><th>序列</th><th>文件</th><th>内容</th></tr>
{''.join(errors) or '<tr><td colspan="3">无</td></tr>'}
</table></div>

<div class="note">
处理说明：Siemens Mosaic 图像按 NumberOfImagesInMosaic 方阵切分为单层图像，像素数据无损保留；
每层 ImagePositionPatient 依据 CSA 头 SliceNormalVector 与 SpacingBetweenSlices 重新计算；
拆分图像使用由原 UID 确定性派生的新 SeriesInstanceUID / SOPInstanceUID，并在 SourceImageSequence 中引用原始 Mosaic 图像。
原始数据只读，未做任何修改。逐张 UID 对应关系见同目录下的「UID对照表」CSV 文件。
</div>
</div></body></html>
"""
    path.write_text(doc, encoding="utf-8")
    return path
