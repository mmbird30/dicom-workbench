"""所有功能共用的处理框架：进度、取消、日志、报告落盘。

新功能只需继承 Job，实现 count_units / process / summary / write_reports，
并让结果类继承 JobResult、实现 stat_cards。
"""
from __future__ import annotations

import getpass
import platform
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from .. import APP_NAME, VERSION
from .scanner import Cancelled, ScanResult

ProgressFn = Callable[[int, int, str], None]
LogFn = Callable[[str, str], None]          # (level, message) level: info/ok/warn/error


@dataclass
class JobResult:
    input_dir: Path
    output_dir: Path
    started: datetime
    finished: datetime | None = None
    cancelled: bool = False
    fatal_error: str = ""
    operator: str = ""
    host: str = ""
    log_path: Path | None = None
    report_path: Path | None = None
    mapping_path: Path | None = None
    extra_outputs: list = field(default_factory=list)   # [(标题, 路径, 说明)]，显示在完成页

    @property
    def n_errors(self) -> int:
        return 1 if self.fatal_error else 0

    @property
    def seconds(self) -> float:
        end = self.finished or datetime.now()
        return (end - self.started).total_seconds()

    def stat_cards(self) -> list:
        """完成页的统计卡片：[(标题, 值, 是否强调)]，由各功能实现。"""
        return []

    def error_list(self) -> list:
        """[(文件, 错误信息)]，显示在完成页。"""
        return []


class Job:
    """一次处理任务。在后台线程里调用 run()，通过回调汇报进度与日志。"""
    WRITE_FILES = True        # False：不在输出目录写报告和日志，只在界面显示结果

    def __init__(self, scan: ScanResult, out_dir: str | Path,
                 progress: ProgressFn | None = None, log: LogFn | None = None,
                 cancelled: Callable[[], bool] | None = None):
        self.scan = scan
        self.out_dir = Path(out_dir)
        self._progress, self._log_cb = progress, log
        self._cancelled = cancelled or (lambda: False)
        self.done = 0
        self.total = max(1, self.count_units())
        self._log_lines: list = []

    # ---------------------------------------------------------------- 子类实现
    def count_units(self) -> int:
        """进度条总量（通常是要写出的图像张数）。"""
        raise NotImplementedError

    def new_result(self, **kw) -> JobResult:
        return JobResult(**kw)

    def process(self, res: JobResult):
        raise NotImplementedError

    def summary(self, res: JobResult) -> str:
        return f"结束：错误 {res.n_errors} 个，用时 {res.seconds:.1f} 秒"

    def write_reports(self, res: JobResult, stamp: str):
        """写 HTML 报告、对照表等，路径填回 res。"""

    # ---------------------------------------------------------------- 工具
    def log(self, level: str, msg: str):
        stamp = datetime.now().strftime("%H:%M:%S")
        self._log_lines.append(f"[{stamp}] [{level.upper():5}] {msg}")
        if self._log_cb:
            self._log_cb(level, msg)

    def tick(self, msg: str = "", n: int = 1):
        self.done += n
        if self._progress:
            self._progress(self.done, self.total, msg)

    def check_cancel(self):
        if self._cancelled():
            raise Cancelled()

    # ---------------------------------------------------------------- 主流程
    def run(self) -> JobResult:
        res = self.new_result(input_dir=self.scan.origin, output_dir=self.out_dir, started=datetime.now())
        try:
            res.operator = getpass.getuser()
        except Exception:
            res.operator = ""
        res.host = platform.node()
        in_res = self.scan.root.resolve()
        out_res = self.out_dir.resolve()
        if out_res == in_res or in_res in out_res.parents:
            raise ValueError("输出文件夹不能是输入文件夹或其子文件夹")
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.log("info", f"{APP_NAME} v{VERSION}")
        self.log("info", f"输入：{self.scan.origin.resolve()}")
        self.log("info", f"输出：{out_res}")
        try:
            self.process(res)
        except Cancelled:
            res.cancelled = True
            self.log("warn", "用户已取消，已处理的文件保留在输出目录中")
        except Exception as e:  # 致命错误也要落盘日志与报告
            res.fatal_error = str(e)
            self.log("error", f"处理中断：{e}")
        res.finished = datetime.now()
        self.log("ok" if not res.n_errors else "warn", self.summary(res))
        if not self.WRITE_FILES:
            return res
        stamp = res.started.strftime("%Y%m%d_%H%M%S")
        try:
            self.write_reports(res, stamp)
        except Exception as e:
            self.log("error", f"生成报告失败：{e}")
        res.log_path = self.out_dir / f"处理日志_{stamp}.txt"
        res.log_path.write_text("\n".join(self._log_lines) + "\n", encoding="utf-8")
        return res
