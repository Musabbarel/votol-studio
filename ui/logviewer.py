"""Kayıt görüntüleyici: Gösterge sayfasında 'Kaydı başlat' ile alınan telemetri CSV'sini açar.

Ayrıştırma ve özet Qt gerektirmez (load_log, summarize); pencere LogViewerDialog.
Grafik: fare tekerleği yakınlaştırır, sürükleme kaydırır, imleç değerleri gösterir,
çift tık tüm kaydı gösterir. Uzun kayıtlarda her piksel sütunu için min/max çizilir.
"""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QSplitter, QTextBrowser,
    QVBoxLayout, QWidget,
)

from backend import protocol as P
from ui import theme as T
from ui.livestats import MAX_GAP_S, energy_wh
from ui.widgets import px_font

# anahtar, CSV sütunu, ad, birim, renk, ondalık
SERIES = [
    ("rpm", "rpm", "Devir", "rpm", T.ACCENT, 0),
    ("voltage", "voltaj_V", "Voltaj", "V", "#8ab4f8", 1),
    ("current", "akim_A", "Akım", "A", T.WARN, 1),
    ("ctrl_temp", "surucu_C", "Sürücü", "°C", "#c58af9", 0),
    ("motor_temp", "motor_C", "Motor", "°C", "#f28b82", 0),
]


@dataclass
class LogData:
    path: str = ""
    t: List[float] = field(default_factory=list)              # kayıt başından saniye
    clock: List[str] = field(default_factory=list)            # orijinal saat metni
    values: Dict[str, List[float]] = field(default_factory=dict)
    fault: List[int] = field(default_factory=list)
    skipped: int = 0

    def __len__(self):
        return len(self.t)


def _parse_clock(s: str) -> float:
    hh, mm, rest = s.strip().split(":")
    return int(hh) * 3600 + int(mm) * 60 + float(rest)


def load_log(path: str) -> LogData:
    """CSV'yi okur. Bozuk satırlar atlanır ve sayılır; hiç geçerli satır yoksa ValueError."""
    log = LogData(path=path, values={k: [] for k, *_ in SERIES})
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as fh:
        rows = list(csv.reader(fh))
    if not rows:
        raise ValueError("Dosya boş.")
    header = [h.strip() for h in rows[0]]
    if "zaman" not in header:
        raise ValueError("Bu dosya VotolStudio telemetri kaydı değil (başlıkta 'zaman' sütunu yok).")
    idx = {h: i for i, h in enumerate(header)}
    need = ["zaman"] + [c for _, c, *_ in SERIES]
    missing = [c for c in need if c not in idx]
    if missing:
        raise ValueError("Eksik sütun: " + ", ".join(missing))
    base = None
    prev = None
    day = 0.0
    for r in rows[1:]:
        if not r or all(not c.strip() for c in r):
            continue
        try:
            sec = _parse_clock(r[idx["zaman"]])
            vals = {k: float(r[idx[c]]) for k, c, *_ in SERIES}
            fault = int(r[idx["ariza"]], 16) if "ariza" in idx and r[idx["ariza"]].strip() else 0
        except (ValueError, IndexError):
            log.skipped += 1
            continue
        if prev is not None and sec + day < prev - 3600:      # gece yarısı geçişi
            day += 86400
        sec += day
        if base is None:
            base = sec
        prev = sec
        log.t.append(sec - base)
        log.clock.append(r[idx["zaman"]].strip())
        for k, v in vals.items():
            log.values[k].append(v)
        log.fault.append(fault)
    if not log.t:
        raise ValueError("Dosyada okunabilir veri satırı yok." + (f" ({log.skipped} bozuk satır atlandı)"
                                                                  if log.skipped else ""))
    return log


def _fault_names(code: int) -> str:
    names = [d for bit, (_n, d) in P.ERROR_CODES.items() if code & bit]
    return ", ".join(names) if names else "Arıza yok"


def summarize(log: LogData) -> dict:
    v, a = log.values["voltage"], log.values["current"]
    power = [x * y for x, y in zip(v, a)]
    dur = log.t[-1] - log.t[0] if len(log.t) > 1 else 0.0
    nz = [x for x in v if x > 0]
    changes: List[Tuple[float, str, int, str]] = []
    last = None
    for t, clk, f in zip(log.t, log.clock, log.fault):
        if f != last:
            changes.append((t, clk, f, _fault_names(f)))
            last = f
    if changes and changes[0][2] == 0:
        changes = changes[1:]               # başlangıçtaki 'arıza yok' durumu değişim sayılmaz
    gaps = sum(1 for i in range(1, len(log.t)) if log.t[i] - log.t[i - 1] > MAX_GAP_S)
    return {
        "samples": len(log), "duration_s": dur, "skipped": log.skipped, "gaps": gaps,
        "max_current": max(a), "max_regen": max((-x for x in a if x < 0), default=0.0),
        "min_voltage": min(nz) if nz else 0.0, "max_rpm": max(abs(x) for x in log.values["rpm"]),
        "max_ctrl_temp": max(log.values["ctrl_temp"]), "max_motor_temp": max(log.values["motor_temp"]),
        "max_power": max(power), "avg_power": sum(power) / len(power),
        "energy_wh": energy_wh(log.t, v, a), "fault_changes": changes,
    }


def decimate(t: List[float], y: List[float], x0: float, x1: float, buckets: int) -> List[Tuple[float, float]]:
    """[x0, x1] aralığını 'buckets' sütuna böler; her sütundan min ve max noktası (sıralı) döner.
    Az örnek varsa (<= 2*buckets) tüm noktalar döner."""
    import bisect
    i0 = max(0, bisect.bisect_left(t, x0) - 1)
    i1 = min(len(t), bisect.bisect_right(t, x1) + 1)
    if i1 - i0 <= 2 * buckets:
        return list(zip(t[i0:i1], y[i0:i1]))
    out = []
    span = (x1 - x0) / buckets if x1 > x0 else 1.0
    j = i0
    for b in range(buckets):
        hi_t = x0 + (b + 1) * span
        k = j
        while k < i1 and (t[k] < hi_t or b == buckets - 1):
            k += 1
        if k > j:
            seg = range(j, k)
            mn = min(seg, key=lambda i: y[i])
            mx = max(seg, key=lambda i: y[i])
            for i in sorted({mn, mx}):
                out.append((t[i], y[i]))
        j = k
    return out


# ===================================================================== grafik
class LogChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.log: Optional[LogData] = None
        self.visible = {k: k in ("rpm", "current") for k, *_ in SERIES}
        self.x0 = self.x1 = 0.0
        self._drag: Optional[Tuple[float, float, float]] = None
        self._hover: Optional[float] = None
        self.setMouseTracking(True)
        self.setMinimumHeight(300)

    PAD = (56, 12, 26, 24)          # sol, sağ, üst, alt

    def set_log(self, log: LogData):
        self.log = log
        self.reset_view()

    def reset_view(self):
        if self.log and len(self.log) > 1:
            self.x0, self.x1 = self.log.t[0], self.log.t[-1]
        else:
            self.x0, self.x1 = 0.0, 1.0
        self.update()

    def _pw(self):
        l, r, _t, _b = self.PAD
        return max(1, self.width() - l - r)

    def _x_to_t(self, x):
        return self.x0 + (x - self.PAD[0]) / self._pw() * (self.x1 - self.x0)

    def wheelEvent(self, e):
        if not self.log:
            return
        c = self._x_to_t(e.position().x())
        f = 0.8 if e.angleDelta().y() > 0 else 1.25
        full = self.log.t[-1] - self.log.t[0]
        span = min(max((self.x1 - self.x0) * f, 1.0), max(full, 1.0))
        r = (c - self.x0) / (self.x1 - self.x0) if self.x1 > self.x0 else 0.5
        self.x0 = c - r * span
        self.x1 = self.x0 + span
        self._clamp()
        self.update()

    def _clamp(self):
        lo, hi = self.log.t[0], self.log.t[-1]
        span = self.x1 - self.x0
        if self.x0 < lo:
            self.x0, self.x1 = lo, lo + span
        if self.x1 > hi:
            self.x0, self.x1 = max(lo, hi - span), hi

    def mousePressEvent(self, e):
        self._drag = (e.position().x(), self.x0, self.x1)

    def mouseReleaseEvent(self, e):
        self._drag = None

    def mouseDoubleClickEvent(self, e):
        self.reset_view()

    def mouseMoveEvent(self, e):
        x = e.position().x()
        if self._drag and self.log:
            dx = (x - self._drag[0]) / self._pw() * (self._drag[2] - self._drag[1])
            self.x0, self.x1 = self._drag[1] - dx, self._drag[2] - dx
            self._clamp()
        self._hover = x
        self.update()

    def leaveEvent(self, e):
        self._hover = None
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        l, r, t_, b = self.PAD
        pw, ph = w - l - r, h - t_ - b
        p.fillRect(self.rect(), QColor(T.PANEL))
        p.setPen(QPen(QColor(T.BORDER), 1))
        for i in range(5):
            y = t_ + ph * i / 4
            p.drawLine(QPointF(l, y), QPointF(w - r, y))
        p.setFont(px_font(self, 12))
        shown = [s for s in SERIES if self.visible.get(s[0])]
        if not self.log or not shown:
            p.setPen(QColor(T.DIM))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "Kayıt açılmadı" if not self.log else "En az bir seri seçin")
            return
        x0, x1 = self.x0, self.x1 if self.x1 > self.x0 else self.x0 + 1

        def X(tv):
            return l + (tv - x0) / (x1 - x0) * pw
        import bisect
        i0 = max(0, bisect.bisect_left(self.log.t, x0) - 1)
        i1 = min(len(self.log), bisect.bisect_right(self.log.t, x1) + 1)
        legend_x = l
        hover_i = None
        if self._hover is not None and l <= self._hover <= w - r:
            ht = self._x_to_t(self._hover)
            hover_i = min(range(i0, max(i0 + 1, i1)), key=lambda i: abs(self.log.t[i] - ht))
        for si, (key, _c, name, unit, color, dec) in enumerate(shown):
            ys = self.log.values[key]
            win = ys[i0:i1] or ys
            lo, hi = min(win), max(win)
            if hi - lo < 1e-6:
                hi, lo = hi + 1, lo - 1
            pad = (hi - lo) * 0.08
            lo, hi = lo - pad, hi + pad

            def Y(v):
                return t_ + ph * (1 - (v - lo) / (hi - lo))
            if si == 0:
                p.setPen(QColor(color))
                for i in range(5):
                    v = hi - (hi - lo) * i / 4
                    p.drawText(QRectF(0, t_ + ph * i / 4 - 8, l - 6, 16),
                               Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{v:.{dec}f}")
            pts = decimate(self.log.t, ys, x0, x1, max(50, int(pw)))
            if len(pts) >= 2:
                path = QPainterPath(QPointF(X(pts[0][0]), Y(pts[0][1])))
                prev_t = pts[0][0]
                for tv, v in pts[1:]:
                    if tv - prev_t > MAX_GAP_S:
                        path.moveTo(QPointF(X(tv), Y(v)))   # kayıt boşluğunda çizgiyi kes
                    else:
                        path.lineTo(QPointF(X(tv), Y(v)))
                    prev_t = tv
                p.setPen(QPen(QColor(color), 1.6))
                p.drawPath(path)
            p.setPen(QColor(color))
            txt = name + (f": {ys[hover_i]:.{dec}f} {unit}" if hover_i is not None else f" ({unit})")
            p.drawText(QRectF(legend_x, 4, 300, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, txt)
            legend_x += p.fontMetrics().horizontalAdvance(txt) + 18
        if hover_i is not None:
            hx = X(self.log.t[hover_i])
            p.setPen(QPen(QColor(T.MUTED), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(hx, t_), QPointF(hx, t_ + ph))
            p.setPen(QColor(T.MUTED))
            p.drawText(QRectF(0, 4, w - r, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       f"{self.log.clock[hover_i]}  ({self.log.t[hover_i]:.1f} s)")
        p.setPen(QColor(T.DIM))
        for i in range(5):
            tv = x0 + (x1 - x0) * i / 4
            al = (Qt.AlignmentFlag.AlignLeft if i == 0 else
                  Qt.AlignmentFlag.AlignRight if i == 4 else Qt.AlignmentFlag.AlignHCenter)
            cx = l + pw * i / 4
            rect = (QRectF(l, h - 20, 120, 16) if i == 0 else QRectF(w - r - 120, h - 20, 120, 16) if i == 4
                    else QRectF(cx - 60, h - 20, 120, 16))
            p.drawText(rect, al, f"{tv:.1f} s" if x1 - x0 < 60 else f"{tv:.0f} s")


# ===================================================================== pencere
class LogViewerDialog(QDialog):
    def __init__(self, parent=None, path: Optional[str] = None):
        super().__init__(parent)
        self.setWindowTitle("Kayıt görüntüleyici")
        self.resize(1100, 700)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(10)
        top = QHBoxLayout()
        self.title = QLabel("Telemetri kaydı açın")
        self.title.setObjectName("cardTitle")
        top.addWidget(self.title, 1)
        self.btns = {}
        for key, _c, name, _u, _col, _d in SERIES:
            b = QPushButton(name)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setChecked(key in ("rpm", "current"))
            b.toggled.connect(lambda on, k=key: self._toggle(k, on))
            self.btns[key] = b
            top.addWidget(b)
        b_open = QPushButton("Aç…")
        b_open.setObjectName("primary")
        b_open.clicked.connect(self._open)
        top.addWidget(b_open)
        lay.addLayout(top)
        hint = QLabel("Tekerlek: yakınlaştır · Sürükle: kaydır · Çift tık: tüm kayıt")
        hint.setObjectName("dim")
        lay.addWidget(hint)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.chart = LogChart()
        split.addWidget(self.chart)
        self.summary = QTextBrowser()
        self.summary.setMinimumWidth(260)
        self.summary.setStyleSheet(f"background:{T.INPUT}; border:1px solid {T.BORDER}; border-radius:10px;")
        split.addWidget(self.summary)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        lay.addWidget(split, 1)
        if path:
            self.load(path)

    def _toggle(self, key, on):
        self.chart.visible[key] = on
        self.chart.update()

    def _open(self):
        path, _ = QFileDialog.getOpenFileName(self, "Telemetri kaydı aç", "", "CSV (*.csv);;Tüm dosyalar (*)")
        if path:
            self.load(path)

    def load(self, path: str) -> bool:
        try:
            log = load_log(path)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Kayıt açılamadı", str(e))
            return False
        self.log = log
        self.chart.set_log(log)
        self.title.setText(os.path.basename(path))
        self.summary.setHtml(self._summary_html(summarize(log)))
        return True

    @staticmethod
    def _summary_html(s: dict) -> str:
        m, sec = divmod(int(round(s["duration_s"])), 60)
        rows = [
            ("Süre", f"{m} dk {sec} sn"), ("Örnek", f"{s['samples']}"),
            ("Maks. akım", f"{s['max_current']:.1f} A"), ("Maks. rejen", f"{s['max_regen']:.1f} A"),
            ("En düşük voltaj", f"{s['min_voltage']:.1f} V"), ("Maks. devir", f"{s['max_rpm']:.0f} rpm"),
            ("Maks. sürücü", f"{s['max_ctrl_temp']:.0f} °C"), ("Maks. motor", f"{s['max_motor_temp']:.0f} °C"),
            ("Maks. güç", f"{s['max_power']:.0f} W"), ("Ort. güç", f"{s['avg_power']:.0f} W"),
            ("Net enerji", f"{s['energy_wh']:.2f} Wh"),
        ]
        html = "<table cellpadding='3'>" + "".join(
            f"<tr><td style='color:{T.MUTED}'>{a}</td><td style='padding-left:10px'><b>{b}</b></td></tr>"
            for a, b in rows) + "</table>"
        notes = []
        if s["skipped"]:
            notes.append(f"{s['skipped']} bozuk satır atlandı.")
        if s["gaps"]:
            notes.append(f"{s['gaps']} kayıt boşluğu (> {MAX_GAP_S:.0f} sn) enerjiye katılmadı.")
        if notes:
            html += f"<p style='color:{T.WARN}'>" + " ".join(notes) + "</p>"
        ch = s["fault_changes"]
        html += f"<p style='margin-top:10px'><b>Arıza değişimleri</b> ({len(ch)})</p>"
        if not ch:
            html += f"<p style='color:{T.MUTED}'>Kayıt boyunca arıza değişmedi.</p>"
        else:
            html += "".join(f"<p style='margin:2px 0'><span style='color:{T.MUTED}'>{clk}</span> "
                            f"<span style='color:{T.DANGER if code else T.OK}'>{names}</span></p>"
                            for _t, clk, code, names in ch[:200])
            if len(ch) > 200:
                html += f"<p style='color:{T.MUTED}'>… ve {len(ch) - 200} değişim daha</p>"
        return html
