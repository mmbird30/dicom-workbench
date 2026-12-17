"""自动走完整个流程并截图每个页面（也用作 GUI 冒烟测试）。

python tools/screenshot.py <输出截图目录> [--offscreen] [--motion]
"""
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

if "--offscreen" in sys.argv:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    if sys.platform == "win32":
        os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

from PySide6.QtCore import QSettings, QTimer  # noqa: E402
from PySide6.QtGui import QFont, QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from dicom_workbench.gui import theme as T  # noqa: E402
from dicom_workbench.gui import widgets as W  # noqa: E402
from synth import make_demo_study  # noqa: E402


def wait(app, cond, timeout=120):
    t0 = time.time()
    while not cond():
        app.processEvents()
        time.sleep(0.01)
        if time.time() - t0 > timeout:
            raise TimeoutError
    for _ in range(20):
        app.processEvents()


def main():
    shots = Path([a for a in sys.argv[1:] if not a.startswith("--")][0])
    shots.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="msplit_"))
    study = work / "Subject_05S007_V11"
    make_demo_study(study, n_times=40)
    # 设置写到临时目录，不影响本机真实的「最近处理」记录
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(work / "settings"))

    W.MOTION = "--motion" in sys.argv     # 截图默认关动效，否则会截到过渡中的画面
    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setFont(QFont(T.FONT_FAMILY, 10))
    app.setWindowIcon(QIcon(str(T.asset("app.ico"))))
    app.setStyleSheet(T.qss())
    QMessageBox.information = staticmethod(lambda *a, **k: None)
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

    from dicom_workbench.gui.main_window import AboutDialog, MainWindow
    from dicom_workbench.gui.registry import MOSAIC, UID_REMAP
    w = MainWindow()
    # 主窗口用的是注册表；换成临时文件，截图里不出现本机真实的最近处理记录，也不写入它
    w.settings = QSettings(str(work / "settings.ini"), QSettings.IniFormat)
    w.p_select.set_recent(w._recent())    # 只有一个功能时窗口一创建就进了选择页，用临时设置重画最近列表
    w.resize(1280, 840)
    w.show()
    wait(app, lambda: True)
    w.grab().save(str(shots / "0_home.png"))
    # Mosaic 已从界面隐藏，这里仍直接打开它，保证拆分流程继续被测试
    w.open_tool(MOSAIC)
    wait(app, lambda: True)
    w.grab().save(str(shots / "1_select.png"))

    w.start_scan(str(study))
    wait(app, lambda: w.stack.currentWidget() is w.p_review)
    w.p_review.sl_time.setValue(7)
    w.p_review.sl_slice.setValue(20)
    wait(app, lambda: True)
    time.sleep(0.2)
    wait(app, lambda: True)
    w.grab().save(str(shots / "2_review.png"))
    w.p_review._toggle_adv()
    wait(app, lambda: True)
    w.grab().save(str(shots / "2b_review_adv.png"))
    w.p_review._toggle_adv()

    out = work / "Subject_05S007_V11_split"
    w.p_review.out_edit.setText(str(out))
    grabbed = {"mid": False}

    def grab_mid():
        if w.stack.currentIndex() == 2 and not grabbed["mid"] and w.p_process._done > 0:
            grabbed["mid"] = True
            w.grab().save(str(shots / "3_process.png"))
    timer = QTimer()
    timer.timeout.connect(grab_mid)
    timer.start(30)
    # 放慢处理以便截到进度页
    import dicom_workbench.core.job as J
    orig = J.Job.tick

    def slow_tick(self, msg="", n=1):
        if self.done % 40 == 0:
            time.sleep(0.01)
        return orig(self, msg, n)
    J.Job.tick = slow_tick
    w.p_review.btn_start.click()
    wait(app, lambda: w.stack.currentWidget() is w.p_done, timeout=300)
    J.Job.tick = orig
    timer.stop()
    w.grab().save(str(shots / "4_done.png"))
    res = w.p_done.result
    print("result:", res.n_split_series, res.n_split_images, res.n_copied, res.n_errors, res.cancelled)
    shutil.copy(res.report_path, shots / "report.html")

    assert res.n_errors == 0 and not res.cancelled

    # 第二个功能：重新生成 UID
    w.go_home()
    w.open_tool(UID_REMAP)
    w.start_scan(str(study))
    wait(app, lambda: w.stack.currentWidget() is w.p_review)
    w.grab().save(str(shots / "6_uid_review.png"))
    w.p_review.out_edit.setText(str(work / "Subject_05S007_V11_newuid"))
    w.p_review.btn_start.click()
    wait(app, lambda: w.stack.currentWidget() is w.p_done, timeout=300)
    w.grab().save(str(shots / "7_uid_done.png"))
    res2 = w.p_done.result
    print("uid result:", len(res2.study_map), len(res2.series_map), res2.n_written, res2.n_errors, res2.zip_path)
    assert res2.n_errors == 0 and res2.n_written == res2.n_files > 0

    # 从 .zip 压缩包导入：默认输出在压缩包旁边，处理完删掉解压出的临时目录
    zpath = Path(shutil.make_archive(str(work / "Subject_zip"), "zip", study))
    w.go(0)
    w.start_scan(str(zpath))
    wait(app, lambda: w.stack.currentWidget() is w.p_review)
    tmp_root = w.scan_result.root
    assert w.scan_result.source == zpath and tmp_root.is_dir()
    assert w.p_review.out_edit.text() == str(work.resolve() / "Subject_zip_newuid"), w.p_review.out_edit.text()
    w.p_review.btn_start.click()
    wait(app, lambda: w.stack.currentWidget() is w.p_done, timeout=300)
    res3 = w.p_done.result
    assert res3.n_errors == 0 and res3.n_written == res2.n_written and not tmp_root.exists()
    print("zip result:", res3.n_written, res3.input_dir)

    dlg = AboutDialog(w)
    dlg.show()
    wait(app, lambda: True)
    dlg.grab().save(str(shots / "5_about.png"))
    dlg.close()
    w.close()
    shutil.rmtree(work, ignore_errors=True)
    print("screenshots ->", shots)


if __name__ == "__main__":
    main()
