from __future__ import annotations

import math
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget


class VoiceWaveWidget(QWidget):
    """Ultra-lightweight 7-bar voice-synced waveform indicator (< 1 MB RAM)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(28)
        self.setMinimumWidth(120)
        self._target_level = 0.0
        self._smooth_level = 0.0
        self._phase = 0.0
        self._mode = "idle"  # "idle" | "listening" | "thinking" | "off"
        self._timer = QTimer(self)
        self._timer.setInterval(45)  # ~22 fps smooth animation
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_level(self, level: float) -> None:
        self._target_level = max(0.0, min(1.0, float(level)))
        if self._mode != "thinking" and self._mode != "off":
            self._mode = "listening" if self._target_level > 0.08 else "idle"

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        if mode in ("off", "idle"):
            self._target_level = 0.0
        self.update()

    def _tick(self) -> None:
        self._phase += 0.24
        self._smooth_level = self._smooth_level * 0.62 + self._target_level * 0.38
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        cy = h / 2.0
        num_bars = 7
        bar_w = 5.0
        gap = 5.0
        total_w = num_bars * bar_w + (num_bars - 1) * gap
        start_x = (w - total_w) / 2.0

        if self._mode == "off":
            base_color = QColor("#C4CEDB")
        elif self._mode == "thinking":
            base_color = QColor("#F59E0B")
        elif self._mode == "listening":
            base_color = QColor("#2563EB")
        else:
            base_color = QColor("#60A5FA")

        weights = (0.45, 0.72, 0.92, 1.0, 0.92, 0.72, 0.45)
        for i in range(num_bars):
            if self._mode == "off":
                bar_h = 4.0
            elif self._mode == "thinking":
                wave = (math.sin(self._phase * 1.4 + i * 0.7) + 1.0) * 0.5
                bar_h = 5.0 + wave * 12.0 * weights[i]
            elif self._mode == "listening":
                wave = (math.sin(self._phase * 2.2 + i * 0.9) + 1.0) * 0.5
                amp = max(0.18, self._smooth_level)
                bar_h = 6.0 + (h - 8.0) * amp * weights[i] * (0.55 + 0.45 * wave)
            else:
                wave = (math.sin(self._phase * 0.7 + i * 0.65) + 1.0) * 0.5
                bar_h = 4.0 + wave * 6.5 * weights[i]

            x = start_x + i * (bar_w + gap)
            y = cy - bar_h / 2.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(base_color)
            p.drawRoundedRect(x, y, bar_w, bar_h, 2.5, 2.5)
        p.end()
