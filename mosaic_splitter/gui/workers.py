"""后台线程。"""
from __future__ import annotations

import traceback

from PySide6.QtCore import QThread, Signal

from ..core import Cancelled, Options, Processor, ScanResult, scan


class ScanWorker(QThread):
    progress = Signal(int, int)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, folder: str, parent=None):
        super().__init__(parent)
        self.folder = folder
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            res = scan(self.folder, progress=lambda d, t: self.progress.emit(d, t),
                       cancelled=lambda: self._cancel)
            self.done.emit(res)
        except Cancelled:
            self.failed.emit("")
        except Exception as e:
            traceback.print_exc()
            self.failed.emit(str(e))


class ProcessWorker(QThread):
    progress = Signal(int, int, str)
    log = Signal(str, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, scan_result: ScanResult, selected: list, out_dir: str, opts: Options, parent=None):
        super().__init__(parent)
        self._cancel = False
        self.processor = Processor(scan_result, selected, out_dir, opts,
                                   progress=self._on_progress, log=self._on_log,
                                   cancelled=lambda: self._cancel)
        self._last_emit = -1

    def cancel(self):
        self._cancel = True

    def _on_progress(self, done, total, msg):
        # 限流：大约每 0.5% 发一次信号，避免刷爆界面
        step = max(1, total // 200)
        if done == total or done - self._last_emit >= step:
            self._last_emit = done
            self.progress.emit(done, total, msg)

    def _on_log(self, level, msg):
        self.log.emit(level, msg)

    def run(self):
        try:
            self.done.emit(self.processor.run())
        except Exception as e:
            traceback.print_exc()
            self.failed.emit(str(e))
