"""Sürüş modu: tezgâh başında uzaktan okunabilen tam ekran gösterge. Esc ile kapanır."""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QGridLayout, QLabel, QPushButton, QVBoxLayout, QWidget, QHBoxLayout

from backend import protocol as P
from ui import theme as T


class _Big(QWidget):
    def __init__(self, title: str, unit: str, parent=None):
        super().__init__(parent)
        self.setObjectName("bigCell")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 18, 24, 18)
        self.title = QLabel(title)
        self.title.setStyleSheet(f"color:{T.MUTED}; font-size:22px;")
        self.value = QLabel("—")
        self._px = 72
        self._color = T.TEXT
        self._restyle()
        self.unit = QLabel(unit)
        self.unit.setStyleSheet(f"color:{T.MUTED}; font-size:26px;")
        v.addWidget(self.title)
        v.addWidget(self.value, 1)
        v.addWidget(self.unit)

    def _restyle(self):
        self.value.setStyleSheet(f"color:{self._color}; font-size:{self._px}px; font-weight:600;")

    def resizeEvent(self, e):
        px = int(max(36, min(self.height() * 0.42, self.width() * 0.26)))
        if px != self._px:
            self._px = px
            self._restyle()
        super().resizeEvent(e)

    def set(self, text: str, color: str = T.TEXT):
        self.value.setText(text)
        if color != self._color:
            self._color = color
            self._restyle()


class DriveModeWindow(QWidget):
    closed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("VotolStudio — Sürüş modu")
        self.setObjectName("driveMode")
        self.setStyleSheet(f"QWidget#driveMode {{ background:{T.BG}; }}"
                           f"QWidget#bigCell {{ background:{T.PANEL}; border:1px solid {T.BORDER}; "
                           "border-radius:18px; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(18)
        top = QHBoxLayout()
        self.state = QLabel("—")
        self.state.setStyleSheet("font-size:26px; font-weight:600;")
        top.addWidget(self.state)
        top.addStretch(1)
        self.gear = QLabel("—")
        self.gear.setStyleSheet(f"font-size:40px; font-weight:700; color:{T.ACCENT};")
        top.addWidget(self.gear)
        top.addSpacing(24)
        close = QPushButton("Çık (Esc)")
        close.clicked.connect(self.close)
        top.addWidget(close)
        lay.addLayout(top)

        g = QGridLayout()
        g.setSpacing(18)
        self.c_rpm = _Big("Devir", "rpm")
        self.c_v = _Big("Voltaj", "V")
        self.c_a = _Big("Akım", "A")
        self.c_tc = _Big("Sürücü", "°C")
        self.c_tm = _Big("Motor", "°C")
        self.c_w = _Big("Güç", "W")
        for i, c in enumerate((self.c_rpm, self.c_v, self.c_a, self.c_w, self.c_tc, self.c_tm)):
            g.addWidget(c, i // 3, i % 3)
        lay.addLayout(g, 1)
        self.fault = QLabel("")
        self.fault.setWordWrap(True)
        self.fault.setStyleSheet(f"font-size:24px; font-weight:600; color:{T.TEXT};"
                                 f"background:{T.rgba(T.DANGER, 0.18)}; border:1px solid {T.DANGER};"
                                 "border-radius:12px; padding:12px 18px;")
        self.fault.hide()
        lay.addWidget(self.fault)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.close)
        self.current_limit: Optional[float] = None
        self.ctrl_temp_limits = (70, 90)
        self.motor_temp_limits = (70, 90)

    def update_telemetry(self, t: P.TelemetryData):
        self.c_rpm.set(f"{t.rpm}")
        self.c_v.set(f"{t.voltage:.1f}")
        a_col = T.OK if t.current < 0 else T.TEXT
        lim = self.current_limit
        if lim and abs(t.current) >= 0.8 * lim:
            a_col = T.DANGER if abs(t.current) > lim else T.WARN
        self.c_a.set(f"{t.current:.1f}", a_col)
        self.c_w.set(f"{t.voltage * t.current:.0f}", T.OK if t.current < 0 else T.TEXT)
        def tcol(v, lim):
            warn, danger = lim
            return T.DANGER if danger and v >= danger else (T.WARN if warn and v >= warn else T.TEXT)
        self.c_tc.set(f"{t.controller_temp}", tcol(t.controller_temp, self.ctrl_temp_limits))
        self.c_tm.set(f"{t.motor_temp}", tcol(t.motor_temp, self.motor_temp_limits))
        self.gear.setText(t.gear_name)
        st = t.state_name
        self.state.setText(P.CONTROLLER_STATES_TR.get(st, st))
        faults = [d for _, n, d in t.active_faults if n != "E_BRAKE_ON"]
        self.fault.setVisible(bool(faults))
        if faults:
            self.fault.setText("Arıza: " + ", ".join(faults))

    def closeEvent(self, e):
        self.closed.emit()
        super().closeEvent(e)
