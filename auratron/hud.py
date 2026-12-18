"""Holographic HUD: transparent, frameless, always-on-top overlay.

Cyan-on-dark arc-reactor rings (rotating, breathing core), voice waveform,
status line, spoken-text line, and result cards. Never steals focus.
Requires PySide6 (Windows wheel installs cleanly).
"""
from __future__ import annotations

import math

from .textutil import escape_card_body, escape_card_title

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (QApplication, QLabel, QVBoxLayout, QWidget)

CYAN = QColor(56, 189, 248)
LIGHT = QColor(125, 211, 252)
PALE = QColor(230, 247, 255)


class ReactorWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(240, 240)
        self.angle = 0.0
        self.level = 0.0          # 0..1 voice level, drives core + wave
        self._timer = QTimer(self, timeout=self._tick)
        self._timer.start(33)     # ~30fps, light on CPU

    def _tick(self):
        self.angle = (self.angle + 1.4) % 360
        self.level *= 0.88        # decay toward idle breathing
        self.update()

    def set_level(self, level: float):
        self.level = max(self.level, min(level * 2.2, 1.0))

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = self.rect().center()
        breathe = 1.0 + 0.05 * math.sin(self.angle * math.pi / 90) \
            + 0.12 * self.level

        def ring(radius, color, width, start, span, dashed=False):
            pen = QPen(color, width)
            if dashed:
                pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            r = radius * breathe
            p.drawArc(int(c.x() - r), int(c.y() - r), int(2 * r), int(2 * r),
                      int(start * 16), int(span * 16))

        ring(112, CYAN, 2, self.angle, 260)
        ring(112, QColor(56, 189, 248, 70), 2, self.angle + 260, 100)
        ring(92, QColor(125, 211, 252, 140), 1, -self.angle * 0.7, 360,
             dashed=True)
        ring(72, LIGHT, 2, -self.angle * 1.6, 200)
        ring(54, QColor(56, 189, 248, 110), 1, 0, 360)

        # Ticks around the outer ring.
        p.setPen(QPen(QColor(125, 211, 252, 160), 2))
        for i in range(24):
            a = math.radians(i * 15 + self.angle * 0.3)
            r1, r2 = 104 * breathe, 112 * breathe
            p.drawLine(int(c.x() + r1 * math.cos(a)),
                       int(c.y() + r1 * math.sin(a)),
                       int(c.x() + r2 * math.cos(a)),
                       int(c.y() + r2 * math.sin(a)))

        # Glowing core.
        core_r = 34 * breathe
        grad = QRadialGradient(c, core_r)
        grad.setColorAt(0.0, QColor(224, 247, 255))
        grad.setColorAt(0.4, LIGHT)
        grad.setColorAt(0.75, QColor(2, 132, 199))
        grad.setColorAt(1.0, QColor(2, 132, 199, 30))
        p.setBrush(grad)
        p.setPen(Qt.NoPen)
        glow_r = core_r * (1.7 + self.level)
        glow = QRadialGradient(c, glow_r)
        glow.setColorAt(0.0, QColor(56, 189, 248, 110))
        glow.setColorAt(1.0, QColor(56, 189, 248, 0))
        p.setBrush(glow)
        p.drawEllipse(c, int(glow_r), int(glow_r))
        p.setBrush(grad)
        p.drawEllipse(c, int(core_r), int(core_r))

        # Waveform under the core.
        p.setPen(QPen(LIGHT, 3))
        base_y = self.height() - 14
        for i in range(41):
            x = int(c.x() - 100 + i * 5)
            h = 3 + (10 + 22 * self.level) * abs(math.sin(i / 6.5
                                                          + self.angle / 28))
            p.drawLine(x, int(base_y - h / 2), x, int(base_y + h / 2))


class HUD(QWidget):
    """Overlay window. Thread-safe via Qt signals from the app core."""

    sig_show = Signal(str)        # status text
    sig_status = Signal(str)
    sig_line = Signal(str)        # spoken / heard text
    sig_card = Signal(str, str)   # title, body
    sig_level = Signal(float)
    sig_hide = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                            | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.resize(460, 560)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 16)
        self.reactor = ReactorWidget()
        layout.addWidget(self.reactor, alignment=Qt.AlignHCenter)

        self.status = QLabel("BABYGIRL · IDLE")
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setFont(QFont("Segoe UI", 10))
        self.status.setStyleSheet(
            "color:#7dd3fc; letter-spacing:4px; background:transparent;")
        layout.addWidget(self.status)

        self.line = QLabel("")
        self.line.setTextFormat(Qt.PlainText)
        self.line.setAlignment(Qt.AlignCenter)
        self.line.setWordWrap(True)
        self.line.setFont(QFont("Segoe UI", 14, QFont.Light))
        self.line.setStyleSheet("color:#e6f7ff; background:transparent;")
        layout.addWidget(self.line)

        self.cards = QVBoxLayout()
        layout.addLayout(self.cards)
        layout.addStretch()

        self.sig_show.connect(self._show)
        self.sig_status.connect(
            lambda s: self.status.setText(f"BABYGIRL · {s.upper()}"))
        self.sig_line.connect(self.line.setText)
        self.sig_card.connect(self._add_card)
        self.sig_level.connect(self.reactor.set_level)
        self.sig_hide.connect(self.hide)

    def _show(self, status: str):
        self.status.setText(f"BABYGIRL · {status.upper()}")
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.width() - 24,
                  screen.bottom() - self.height() - 24)
        self.show()
        self.raise_()

    def _add_card(self, title: str, body: str):
        safe_body = escape_card_body(body)
        label = QLabel(f"<b style='color:#38bdf8'>{escape_card_title(title)}</b><br>{safe_body}")
        label.setWordWrap(True)
        label.setFont(QFont("Segoe UI", 11))
        label.setStyleSheet(
            "color:#d9f3ff; background:rgba(2,32,48,170);"
            "border:1px solid rgba(56,189,248,90); border-radius:10px;"
            "padding:10px 12px;")
        self.cards.addWidget(label)
        while self.cards.count() > 3:  # keep newest 3
            old = self.cards.takeAt(0).widget()
            if old:
                old.deleteLater()
