"""自绘控件。"""
from __future__ import annotations

import ctypes
import math
import sys

import numpy as np
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSequentialAnimationGroup, QSize, Qt, QVariantAnimation
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from . import theme as T


# ------------------------------------------------------------------ 动效

def _system_motion() -> bool:
    """Windows「显示动画」关闭时不播放动效。"""
    if sys.platform != "win32":
        return True
    try:
        on = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)  # SPI_GETCLIENTAREAANIMATION
        return bool(on.value)
    except Exception:
        return True


MOTION = _system_motion()


def tween(owner, setter, start: float, end: float, ms: int = 220, delay: int = 0, key: str = "_anim",
          curve=QEasingCurve.OutCubic):
    """把 setter 从 start 过渡到 end；同一 owner/key 的上一段动画会被打断。动效关闭时直接取终值。"""
    old = getattr(owner, key, None)
    if old is not None:
        old.stop()
        old.deleteLater()
        setattr(owner, key, None)
    if not MOTION or ms <= 0:
        setter(end)
        return
    a = QVariantAnimation(owner, startValue=float(start), endValue=float(end), duration=ms, easingCurve=curve)
    a.valueChanged.connect(setter)
    run = a
    if delay:
        run = QSequentialAnimationGroup(owner)
        run.addPause(delay)
        run.addAnimation(a)
    setter(start)
    setattr(owner, key, run)
    run.start()


def check_pen(color, width: float, length: float, t: float) -> QPen:
    """只画出前 t 比例的对勾（用虚线长度截断路径），t=1 为完整对勾。"""
    pen = QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    if t < 1:
        pen.setDashPattern([max(1e-3, length * t / width), length * 2 / width])
    return pen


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
        self.steps, self.current, self._from, self._t = steps, 0, 0, 1.0
        self.f = font(13)
        self.fb = font(13, QFont.DemiBold)
        fm = QFontMetricsF(self.fb)
        self._tw = [fm.horizontalAdvance(s) for s in steps]
        self._x = []                      # 每步胶囊的左边与宽度
        x = 0.0
        for tw in self._tw:
            w = self.PAD * 2 + self.DOT + self.GAP + tw
            self._x.append((x, w))
            x += w + self.SEP
        self.setFixedSize(math.ceil(x - self.SEP), 32)

    def set_current(self, i: int, animate: bool = True):
        """i == len(steps) 表示全部完成。胶囊滑到新的一步，新完成的步骤画出对勾。"""
        if i == self.current:
            return
        if self._t >= 1:                  # 上一段还没播完时保留起点，连续两步一起过渡
            self._from = self.current
        self.current = i
        tween(self, self._set_t, 0, 1, 320 if animate and self.isVisible() else 0)

    def _set_t(self, t):
        self._t = t
        self.update()

    def _pill(self):
        """返回 (左, 宽, 透明度)。"""
        n, a, b, t = len(self.steps), self._from, self.current, self._t
        if b >= n and a >= n:
            return 0, 0, 0
        if b >= n:                        # 全部完成：胶囊原地淡出
            return *self._x[a], 1 - t
        if a >= n:
            return *self._x[b], t
        (xa, wa), (xb, wb) = self._x[a], self._x[b]
        return xa + (xb - xa) * t, wa + (wb - wa) * t, 1

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        h = self.height()
        cy = h / 2
        px, pw, pa = self._pill()
        if pa > 0:
            p.setPen(Qt.NoPen)
            p.setBrush(soft(T.ACCENT, int(46 * pa)))
            p.drawRoundedRect(QRectF(px, 0, pw, h), h / 2, h / 2)
        for i, (name, tw) in enumerate(zip(self.steps, self._tw)):
            x = self._x[i][0]
            if i:
                p.setPen(QPen(QColor(T.BORDER_HI), 1))
                p.drawLine(QPointF(x - self.SEP + 4, cy), QPointF(x - 4, cy))
            cur, done = i == self.current, i < self.current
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
                fresh = i >= self._from        # 这次才完成的步骤：对勾逐笔画出
                p.setPen(check_pen(T.ACCENT_HI, 1.8, 12, self._t if fresh else 1))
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

    def count_up(self, delay: int = 250):
        """整数值从 0 数到终值。"""
        txt = self.value.text()
        try:
            n = int(txt.replace(",", ""))
        except ValueError:
            return
        tween(self, lambda x: self.value.setText(f"{round(x):,}"), 0, n, 650, delay)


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
        self._t = 1.0
        self.setFixedSize(64, 64)

    def set_kind(self, kind: str):
        """圆底先放大出现，对勾随后逐笔画出。"""
        self.kind = kind
        tween(self, self._set_t, 0, 1, 650, curve=QEasingCurve.Linear)

    def _set_t(self, t):
        self._t = t
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QColor({"ok": T.SUCCESS, "warn": T.WARN, "error": T.ERROR}[self.kind])
        ring = .6 + .4 * QEasingCurve(QEasingCurve.OutCubic).valueForProgress(min(1, self._t / .5))
        stroke = QEasingCurve(QEasingCurve.OutCubic).valueForProgress(max(0, (self._t - .3) / .7))
        p.setPen(Qt.NoPen)
        p.setBrush(soft(c.name(), int(36 * min(1, self._t / .3))))
        p.drawEllipse(QPointF(32, 32), 32 * ring, 32 * ring)
        p.setPen(check_pen(c, 3.2, 31, stroke))
        p.setBrush(Qt.NoBrush)
        if stroke <= 0:
            return
        if self.kind == "ok":
            path = QPainterPath(QPointF(21, 33))
            path.lineTo(28.5, 40)
            path.lineTo(43, 25)
            p.drawPath(path)
        else:
            p.drawLine(QPointF(32, 21), QPointF(32, 35))
            p.drawPoint(QPointF(32, 43))
