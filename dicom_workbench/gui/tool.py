"""功能描述。每个功能在 tools/<名称>/ui.py 里定义一个 TOOL，并登记到 gui/registry.py。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Tool:
    key: str
    name: str                    # 首页卡片标题，如「Mosaic 序列拆分」
    summary: str                 # 首页卡片说明
    hero: str                    # 选择数据页大标题
    hero_sub: str                # 选择数据页说明
    verb: str                    # 动作名：「正在{verb}」「{verb}完成」
    done_sub: str                # 全部成功时完成页的说明
    review_page: type            # gui.pages.ReviewBase 的子类
    icon: str                    # widgets.ToolIcon 的图形：mosaic / uid
    hero_art: type | None = None
    scan_notice: Callable | None = None   # f(ScanResult) -> str，非空时扫描后弹出提示
