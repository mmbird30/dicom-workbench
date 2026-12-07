"""自绘控件。"""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from . import theme as T


def card(parent=None) -> QFrame:
    f = QFrame(parent)
    f.setObjectName("Card")
    return f


def label(text="", obj="", parent=None, wrap=False) -> QLabel:
    lb = QLabel(text, parent)
    if obj:
        lb.setObjectName(obj)
    lb.setWordWrap(wrap)
    return lb


def font(px: float, weight=QFont.Normal) -> QFont:
    f = QFont(T.FONT_FAMILY)
    f.setPixelSize(int(round(px)))
    f.setWeight(weight)
    return f


def soft(color: str, alpha: int) -> QColor:
    c = QColor(color)
    c.setAlpha(alpha)
    return c


# ------------------------------------------------------------------ 品牌字标

class BrandMark(QWidget):
    """HOLAcare 字标：字母 O 用实心圆点表示，与公司 logo 一致。"""

    def __init__(self, px: int = 14, color: str = T.ACCENT_HI, parent=None):
        super().__init__(parent)
        self.f = font(px, QFont.ExtraBold)
        self.color = QColor(color)
        fm = QFontMetricsF(self.f)
        self._dot = fm.capHeight() * 0.98
        self._w = fm.horizontalAdvance("H") + self._dot + px * 0.16 + fm.horizontalAdvance("LAcare")
        self.setFixedSize(QSize(math.ceil(self._w) + 2, math.ceil(fm.height()) + 2))
        self.setToolTip("HOLAcare")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        fm = QFontMetricsF(self.f)
        base = (self.height() + fm.capHeight()) / 2
        p.setFont(self.f)
        p.setPen(self.color)
        x = 1.0
        p.drawText(QPointF(x, base), "H")
        x += fm.horizontalAdvance("H") + self.f.pixelSize() * 0.08
        p.setPen(Qt.NoPen)
        p.setBrush(self.color)
        p.drawEllipse(QRectF(x, base - self._dot, self._dot, self._dot))
        x += self._dot + self.f.pixelSize() * 0.08
        p.setPen(self.color)
        p.drawText(QPointF(x, base), "LAcare")


# ------------------------------------------------------------------ 步骤条（顶栏内的紧凑版）

class StepIndicator(QWidget):
    PAD, DOT, GAP, SEP = 10, 20, 7, 28

    def __init__(self, steps, parent=None):
        super().__init__(parent)
        self.steps, self.current = steps, 0
        self.f = font(13)
        self.fb = font(13, QFont.DemiBold)
        fm = QFontMetricsF(self.fb)
        self._tw = [fm.horizontalAdvance(s) for s in steps]
        w = sum(self.PAD * 2 + self.DOT + self.GAP + t for t in self._tw) + self.SEP * (len(steps) - 1)
        self.setFixedSize(math.ceil(w), 32)

    def set_current(self, i: int):
        self.current = i
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        h = self.height()
        cy = h / 2
        x = 0.0
        for i, (name, tw) in enumerate(zip(self.steps, self._tw)):
            if i:
                p.setPen(QPen(QColor(T.BORDER_HI), 1))
                p.drawLine(QPointF(x + 4, cy), QPointF(x + self.SEP - 4, cy))
                x += self.SEP
            pill_w = self.PAD * 2 + self.DOT + self.GAP + tw
            cur, done = i == self.current, i < self.current
            if cur:
                p.setPen(Qt.NoPen)
                p.setBrush(soft(T.ACCENT, 46))
                p.drawRoundedRect(QRectF(x, 0, pill_w, h), h / 2, h / 2)
            dot = QRectF(x + self.PAD, cy - self.DOT / 2, self.DOT, self.DOT)
            if cur:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T.ACCENT))
                p.drawEllipse(dot)
            else:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(T.ACCENT_HI if done else T.BORDER_HI), 1.5))
                p.drawEllipse(dot.adjusted(.75, .75, -.75, -.75))
            if done:
                p.setPen(QPen(QColor(T.ACCENT_HI), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                c = dot.center()
                path = QPainterPath(QPointF(c.x() - 4, c.y()))
                path.lineTo(c.x() - 1, c.y() + 3)
                path.lineTo(c.x() + 4.5, c.y() - 3)
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)
            else:
                p.setPen(QColor("white") if cur else QColor(T.FAINT))
                p.setFont(font(11, QFont.DemiBold))
                p.drawText(dot, Qt.AlignCenter, str(i + 1))
            p.setFont(self.fb if cur else self.f)
            p.setPen(QColor(T.TEXT if cur else (T.MUTED if done else T.FAINT)))
            p.drawText(QRectF(dot.right() + self.GAP, 0, tw + 4, h), Qt.AlignVCenter | Qt.AlignLeft, name)
            x += pill_w


# ------------------------------------------------------------------ 模拟切片绘制（首页示意图用）

def draw_slice(p: QPainter, r: QRectF, k: int, n: int):
    f = math.sin(math.pi * (k + .7) / (n + .4))
    rx, ry = r.width() * .40 * f ** .6, r.height() * .46 * f ** .6
    if rx < 1:
        return
    c = r.center()
    g = QRadialGradient(c, max(rx, ry))
    b = 160
    g.setColorAt(0, QColor(int(b * .75), int(b * .75), int(b * .75)))
    g.setColorAt(.82, QColor(b, b, b))
    g.setColorAt(1, QColor(60, 60, 60))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawEllipse(c, rx, ry)
    if f > .55:
        p.setBrush(QColor(235, 235, 235, 230))
        vw, vh = rx * .12, ry * .34 * f
        p.drawEllipse(QPointF(c.x() - rx * .17, c.y()), vw, vh)
        p.drawEllipse(QPointF(c.x() + rx * .17, c.y()), vw, vh)


class HeroArt(QWidget):
    """首页示意图：Mosaic 拼图 → 层叠的单层图像。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(440, 160)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        n, g, size = 36, 6, 150.0
        box = QRectF(0.5, 5.5, size, size)
        p.setPen(QPen(QColor(T.BORDER_HI), 1))
        p.setBrush(QColor("#000"))
        p.drawRoundedRect(box, 10, 10)
        cell = (size - 12) / g
        for k in range(n):
            x = box.x() + 6 + (k % g) * cell
            y = box.y() + 6 + (k // g) * cell
            draw_slice(p, QRectF(x + cell * .08, y + cell * .08, cell * .84, cell * .84), k, n)
            if k == 20:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(T.ACCENT_HI), 1.5))
                p.drawRect(QRectF(x + .5, y + .5, cell - 1, cell - 1))
        # 箭头
        ax = box.right() + 32
        p.setPen(QPen(QColor(T.ACCENT_HI), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(QPointF(ax, 80), QPointF(ax + 52, 80))
        p.drawPolyline([QPointF(ax + 45, 74), QPointF(ax + 53, 80), QPointF(ax + 45, 86)])
        # 层叠的单层
        sx = ax + 90
        for i in range(4):
            r = QRectF(sx + i * 16, 8 + i * 10, 110, 110)
            p.setOpacity(.45 + i * .18)
            p.setPen(QPen(QColor(T.ACCENT_HI if i == 3 else T.BORDER_HI), 1.2))
            p.setBrush(QColor("#000"))
            p.drawRoundedRect(r, 8, 8)
            draw_slice(p, r.adjusted(4, 4, -4, -4), 20 - (3 - i), n)
        p.setOpacity(1)


class ToolIcon(QWidget):
    """功能图标：品牌紫底的圆角方块 + 线条图形。kind: mosaic / uid。"""

    def __init__(self, kind: str, size: int = 44, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self.width()
        p.setPen(Qt.NoPen)
        p.setBrush(soft(T.ACCENT, 46))
        p.drawRoundedRect(QRectF(0, 0, s, s), s * .26, s * .26)
        c = QColor(T.ACCENT_HI)
        if self.kind == "mosaic":       # 3×3 拼图，中间一格高亮
            cell, gap = s * .15, s * .05
            x0 = (s - 3 * cell - 2 * gap) / 2
            for k in range(9):
                r = QRectF(x0 + (k % 3) * (cell + gap), x0 + (k // 3) * (cell + gap), cell, cell)
                p.setBrush(c if k == 4 else soft(T.ACCENT_HI, 110))
                p.drawRoundedRect(r, cell * .25, cell * .25)
        else:                           # 两段循环箭头：重新生成
            p.setPen(QPen(c, s * .065, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            r = QRectF(s * .28, s * .28, s * .44, s * .44)
            p.drawArc(r, 30 * 16, 150 * 16)
            p.drawArc(r, 210 * 16, 150 * 16)
            h = s * .09
            for ang in (30, 210):       # 箭头尖：画在每段弧的起点
                a = math.radians(ang)
                tip = QPointF(r.center().x() + r.width() / 2 * math.cos(a), r.center().y() - r.height() / 2 * math.sin(a))
                d = -1 if ang == 30 else 1
                p.drawPolyline([QPointF(tip.x() - h, tip.y() + d * h * .2), tip, QPointF(tip.x() + h * .2 * d, tip.y() + d * h)])


# ------------------------------------------------------------------ 图像视图

class ImageView(QWidget):
    def __init__(self, caption="", parent=None):
        super().__init__(parent)
        self.caption = caption
        self.detail = ""
        self._img: QImage | None = None
        self._buf = None
        self._hl: tuple | None = None
        self.placeholder = "无预览"
        self.setMinimumSize(220, 220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_image(self, arr: np.ndarray | None, highlight: tuple | None = None, detail: str = ""):
        self.detail = detail
        if arr is None:
            self._img, self._buf = None, None
        else:
            self._buf = np.ascontiguousarray(arr)
            h, w = self._buf.shape
            self._img = QImage(self._buf.data, w, h, w, QImage.Format_Grayscale8)
        self._hl = highlight
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#000"))
        p.drawRoundedRect(r, 8, 8)
        if self._img is None:
            p.setPen(QColor(T.FAINT))
            p.setFont(font(12.5))
            p.drawText(r, Qt.AlignCenter, self.placeholder)
        else:
            area = r.adjusted(12, 34, -12, -12)
            iw, ih = self._img.width(), self._img.height()
            s = min(area.width() / iw, area.height() / ih)
            tw, th = iw * s, ih * s
            target = QRectF(area.center().x() - tw / 2, area.center().y() - th / 2, tw, th)
            p.drawImage(target, self._img)
            if self._hl:
                x, y, w, h = self._hl
                hr = QRectF(target.x() + x * s, target.y() + y * s, w * s, h * s)
                p.setBrush(soft(T.ACCENT_HI, 40))
                p.setPen(QPen(QColor(T.ACCENT_HI), 1.6))
                p.drawRect(hr)
        p.setPen(QColor(255, 255, 255, 190))
        p.setFont(font(12))
        p.drawText(QRectF(12, 8, r.width() - 24, 20), Qt.AlignLeft | Qt.AlignVCenter, self.caption)
        if self.detail:
            p.setPen(QColor(255, 255, 255, 115))
            p.setFont(font(11))
            p.drawText(QRectF(12, 8, r.width() - 24, 20), Qt.AlignRight | Qt.AlignVCenter, self.detail)


# ------------------------------------------------------------------ 其它

class StatCard(QFrame):
    def __init__(self, title: str, value: str = "—", accent: str = T.TEXT, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(4)
        self.value = label(value)
        self.value.setStyleSheet(f"font-size: 26px; font-weight: 600; color: {accent};")
        self.title = label(title, "Muted")
        lay.addWidget(self.value)
        lay.addWidget(self.title)

    def set_value(self, v: str):
        self.value.setText(v)


class Badge(QWidget):
    STYLES = {
        "mosaic": ("MOSAIC", T.ACCENT_SOFT, T.ACCENT_HI, "600", "0 7px"),
        "plain": ("普通", "transparent", T.FAINT, "400", "0"),
    }

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        text, bg, fg, weight, pad = self.STYLES[kind]
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 6, 0)
        lb = QLabel(text)
        lb.setFixedHeight(20)
        lb.setAlignment(Qt.AlignCenter)
        lb.setFont(font(11, QFont.DemiBold if kind == "mosaic" else QFont.Normal))
        lb.setFixedWidth(math.ceil(QFontMetricsF(lb.font()).horizontalAdvance(text)) + (16 if kind == "mosaic" else 2))
        lb.setStyleSheet(f"background:{bg}; color:{fg}; border-radius:4px; padding:{pad};"
                         f" font-size:11px; font-weight:{weight};")
        lay.addWidget(lb, 0, Qt.AlignVCenter)
        lay.addStretch(1)


class StatusIcon(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.kind = "ok"
        self.setFixedSize(64, 64)

    def set_kind(self, kind: str):
        self.kind = kind
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QColor({"ok": T.SUCCESS, "warn": T.WARN, "error": T.ERROR}[self.kind])
        p.setPen(Qt.NoPen)
        p.setBrush(soft(c.name(), 36))
        p.drawEllipse(QRectF(0, 0, 64, 64))
        p.setPen(QPen(c, 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if self.kind == "ok":
            path = QPainterPath(QPointF(21, 33))
            path.lineTo(28.5, 40)
            path.lineTo(43, 25)
            p.drawPath(path)
        else:
            p.drawLine(QPointF(32, 21), QPointF(32, 35))
            p.drawPoint(QPointF(32, 43))
