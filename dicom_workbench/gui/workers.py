"""后台线程。"""
from __future__ import annotations

import shutil
import tempfile
import traceback
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from ..core import Cancelled, extract_zip, is_zip, scan

TEMP_PREFIX = "DicomWorkbench_"


def drop_temp(res) -> None:
    """删掉压缩包解压出的临时目录（文件夹导入时什么也不做）。"""
    if res is not None and res.source is not None:
        shutil.rmtree(res.root, ignore_errors=True)


class ScanWorker(QThread):
    progress = Signal(int, int)
    unzipping = Signal(int, int)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, folder: str, parent=None):
        super().__init__(parent)
        self.folder = folder
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        src, tmp = self.folder, None
        try:
            if is_zip(src):
                tmp = tempfile.mkdtemp(prefix=TEMP_PREFIX)
                extract_zip(src, tmp, progress=lambda d, t: self.unzipping.emit(d, t),
                            cancelled=lambda: self._cancel)
            res = scan(tmp or src, progress=lambda d, t: self.progress.emit(d, t),
                       cancelled=lambda: self._cancel)
            if tmp:
                res.source = Path(src)
                if not res.series:
                    shutil.rmtree(tmp, ignore_errors=True)
            self.done.emit(res)
        except Cancelled:
            self._drop(tmp)
            self.failed.emit("")
        except Exception as e:
            self._drop(tmp)
            traceback.print_exc()
            self.failed.emit(str(e))

    @staticmethod
    def _drop(tmp):
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


class ProcessWorker(QThread):
    progress = Signal(int, int, str)
    log = Signal(str, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, factory, out_dir: str, parent=None):
        """factory 由确认页给出：f(out_dir, progress=, log=, cancelled=) -> core.job.Job"""
        super().__init__(parent)
        self._cancel = False
        self.job = factory(out_dir, progress=self._on_progress, log=self.log.emit,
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

    def run(self):
        try:
            self.done.emit(self.job.run())
        except Exception as e:
            traceback.print_exc()
            self.failed.emit(str(e))
