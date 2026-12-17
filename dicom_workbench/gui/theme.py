"""深色主题（HOLAcare 品牌紫为唯一强调色）。"""
from __future__ import annotations

import sys
from pathlib import Path

BG = "#0D0C11"
SURFACE = "#15141B"
SURFACE2 = "#1C1A24"
SURFACE3 = "#24212E"
BORDER = "#24222C"
BORDER_HI = "#36333F"
TEXT = "#EDEBF2"
MUTED = "#8E8A9C"
FAINT = "#5C5868"
ACCENT = "#8300D8"          # HOLAcare 品牌紫：实心按钮、选中
ACCENT_HI = "#A54BFF"       # 提亮紫：深色背景上的文字、细线
ACCENT_SOFT = "rgba(131, 0, 216, 40)"   # Qt 样式表的 alpha 取 0-255
ACCENT_HOVER = "#9418F0"
SELECT_BG = "#29103D"        # 品牌紫 18% 叠在面板色上（表格选中行用实色，避免透明度叠加）
SUCCESS = "#3DD68C"
WARN = "#F5A524"
ERROR = "#F05252"

MAC = sys.platform == "darwin"
FONT_FAMILY = "PingFang SC" if MAC else "Microsoft YaHei UI"
MONO_FAMILY = "Menlo" if MAC else "Cascadia Mono, Consolas"


def asset(name: str) -> Path:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "dicom_workbench" / "assets"
    else:
        base = Path(__file__).resolve().parents[1] / "assets"
    return base / name


def qss() -> str:
    check = asset("check.svg").as_posix()
    chevron = asset("chevron.svg").as_posix()
    return f"""
* {{ outline: none; }}
QWidget {{ background: transparent; color: {TEXT}; font-family: "{FONT_FAMILY}"; font-size: 13px; }}
QMainWindow, QDialog, #Root {{ background: {BG}; }}
QToolTip {{ background: {SURFACE3}; color: {TEXT}; border: 1px solid {BORDER_HI}; padding: 6px 8px; border-radius: 6px; }}

#Card {{ background: {SURFACE}; border: none; border-radius: 12px; }}
#Header {{ background: {BG}; border-bottom: 1px solid {BORDER}; }}
#BottomBar {{ background: {BG}; border-top: 1px solid {BORDER}; }}
#AppName {{ font-size: 15px; font-weight: 600; }}
#Title {{ font-size: 16px; font-weight: 700; }}
#Hero {{ font-size: 28px; font-weight: 600; }}
#H1 {{ font-size: 22px; font-weight: 600; }}
#H2 {{ font-size: 15px; font-weight: 600; }}
#CardTitle {{ font-size: 17px; font-weight: 600; }}
#CardGo {{ color: {ACCENT_HI}; font-size: 12.5px; }}
#SectionTitle {{ font-size: 13.5px; font-weight: 600; }}
#Muted {{ color: {MUTED}; }}
#Faint {{ color: {FAINT}; font-size: 12px; }}
#Key {{ color: {FAINT}; font-size: 12px; }}
#Value {{ font-size: 15px; font-weight: 600; }}
#ValueAccent {{ font-size: 15px; font-weight: 600; color: {ACCENT_HI}; }}
#Big {{ font-size: 40px; font-weight: 600; }}
#Mono {{ font-family: {MONO_FAMILY}; font-size: 12px; color: {MUTED}; }}
#Error {{ color: {ERROR}; }}
#Warn {{ color: {WARN}; font-size: 12px; }}

QPushButton {{ background: {SURFACE2}; border: none; border-radius: 8px; padding: 8px 18px; color: {TEXT}; }}
QPushButton:hover {{ background: {SURFACE3}; }}
QPushButton:pressed {{ background: {SURFACE}; }}
QPushButton:disabled {{ color: {FAINT}; }}
QPushButton[kind="primary"] {{ background: {ACCENT}; color: white; font-weight: 600; padding: 9px 24px; font-size: 14px; }}
QPushButton[kind="primary"]:hover {{ background: {ACCENT_HOVER}; }}
QPushButton[kind="primary"]:pressed {{ background: #6A00B4; }}
QPushButton[kind="primary"]:disabled {{ background: #2A2433; color: #6B6578; }}
QPushButton[kind="danger"] {{ color: #FCA5A5; background: transparent; border: 1px solid #4A2530; }}
QPushButton[kind="danger"]:hover {{ background: #2E1820; }}
QPushButton[kind="ghost"] {{ background: transparent; border: none; color: {MUTED}; padding: 6px 10px; }}
QPushButton[kind="ghost"]:hover {{ color: {TEXT}; background: {SURFACE}; }}
QPushButton[kind="link"] {{ background: transparent; border: none; color: {ACCENT_HI}; padding: 2px 4px; }}
QPushButton[kind="link"]:hover {{ color: #C58BFF; }}
QPushButton[kind="recent"] {{ background: transparent; text-align: left; padding: 9px 12px; color: {MUTED}; font-size: 12.5px; }}
QPushButton[kind="recent"]:hover {{ background: {SURFACE}; color: {TEXT}; }}
QPushButton[kind="toolcard"] {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 16px; padding: 0; }}
QPushButton[kind="toolcard"]:hover {{ background: {SURFACE2}; border-color: {ACCENT}; }}
QPushButton[kind="toolcard"]:pressed {{ background: {SURFACE}; }}

QLineEdit, QSpinBox, QComboBox {{ background: {SURFACE}; border: 1px solid transparent; border-radius: 8px;
    padding: 7px 12px; selection-background-color: {ACCENT}; color: {TEXT}; }}
QLineEdit:hover, QSpinBox:hover, QComboBox:hover {{ border-color: {BORDER_HI}; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT_HI}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url("{chevron}"); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {SURFACE2}; border: 1px solid {BORDER_HI}; selection-background-color: {ACCENT_SOFT}; padding: 4px; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

QCheckBox {{ spacing: 8px; color: {MUTED}; }}
QCheckBox:hover {{ color: {TEXT}; }}
QCheckBox::indicator, QTableView::indicator {{ width: 16px; height: 16px; border: 1.5px solid {BORDER_HI}; border-radius: 4px; background: transparent; }}
QCheckBox::indicator:hover, QTableView::indicator:hover {{ border-color: {ACCENT_HI}; }}
QCheckBox::indicator:checked, QTableView::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: url("{check}"); }}
QTableView::indicator:disabled {{ background: transparent; border-color: transparent; }}

QTableWidget {{ background: transparent; border: none; gridline-color: transparent;
    selection-background-color: {SELECT_BG}; selection-color: {TEXT}; }}
QTableWidget::item {{ padding: 0 10px; border-top: 1px solid {BORDER}; }}
QTableWidget::item:selected {{ background: {SELECT_BG}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: transparent; color: {FAINT}; border: none;
    padding: 6px 10px; font-weight: 400; font-size: 12px; }}

QProgressBar {{ background: {SURFACE2}; border: none; border-radius: 3px; min-height: 6px; max-height: 6px; color: transparent; }}
QProgressBar::chunk {{ border-radius: 3px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT}, stop:1 {ACCENT_HI}); }}

QSlider::groove:horizontal {{ height: 4px; background: {SURFACE3}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT_HI}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: #ffffff; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }}
QSlider::handle:horizontal:hover {{ background: #F1E6FC; }}
QSlider::sub-page:horizontal:disabled {{ background: {SURFACE3}; }}
QSlider::handle:horizontal:disabled {{ background: {FAINT}; }}

QPlainTextEdit {{ background: {BG}; border: none; border-radius: 8px; padding: 10px;
    font-family: {MONO_FAMILY}; font-size: 12px; color: {MUTED}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {BORDER_HI}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {FAINT}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {BORDER_HI}; border-radius: 3px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QSplitter::handle {{ background: transparent; width: 14px; }}
QMessageBox {{ background: {SURFACE}; }}
QMessageBox QLabel {{ color: {TEXT}; }}
"""
