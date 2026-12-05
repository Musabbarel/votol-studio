"""Özel arayüz bileşenleri."""

from __future__ import annotations

import math
from collections import deque
from typing import Callable, List, Optional, Sequence

from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QGraphicsOpacityEffect,
    QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSpinBox, QToolTip, QVBoxLayout, QWidget,
)

from backend import protocol as P
from ui import theme as T
from ui.schema import Field


def px_font(w: QWidget, px: int, weight=QFont.Weight.Normal) -> QFont:
    f = QFont(w.font())
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


# --------------------------------------------------------------------- yerleşim
class Card(QFrame):
    def __init__(self, title: str = "", subtitle: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(20, 18, 20, 18)
        self.lay.setSpacing(12)
        if title:
            head = QHBoxLayout()
            t = QLabel(title)
            t.setObjectName("cardTitle")
            head.addWidget(t)
            head.addStretch(1)
            self.head = head
            self.lay.addLayout(head)
        if subtitle:
            s = QLabel(subtitle)
            s.setObjectName("cardSubtitle")
            s.setWordWrap(True)
            self.lay.addWidget(s)

    def add(self, w):
        if isinstance(w, QWidget):
            self.lay.addWidget(w)
        else:
            self.lay.addLayout(w)
        return w


class InfoIcon(QLabel):
    def __init__(self, html: str, parent=None):
        super().__init__(parent)
        self.html = f"<div style='max-width:340px'>{html}</div>"
        self.setPixmap(T.icon("info", T.DIM, 15).pixmap(15, 15))
        self.setCursor(Qt.CursorShape.WhatsThisCursor)
        self.setFixedSize(18, 18)

    def enterEvent(self, e):
        QToolTip.showText(QCursor.pos() + QPoint(12, 12), self.html, self)

    def leaveEvent(self, e):
        QToolTip.hideText()


class Dot(QWidget):
    def __init__(self, color=T.ACCENT, size=8, parent=None):
        super().__init__(parent)
        self.color = QColor(color)
        self.setFixedSize(size + 4, size + 4)
        self._size = size

    def set_color(self, c):
        self.color = QColor(c)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.color)
        p.drawEllipse(QRectF(2, 2, self._size, self._size))


class Segmented(QWidget):
    changed = pyqtSignal(object)

    def __init__(self, choices: Sequence, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.values = []
        n = len(choices)
        for i, (val, label) in enumerate(choices):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setObjectName("segFirst" if i == 0 else ("segLast" if i == n - 1 else "seg"))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(b, i)
            self.values.append(val)
            lay.addWidget(b)
        self.group.idClicked.connect(lambda i: self.changed.emit(self.values[i]))

    def value(self):
        i = self.group.checkedId()
        return self.values[i] if i >= 0 else None

    def set_value(self, v):
        for i, val in enumerate(self.values):
            if val == v:
                self.group.button(i).setChecked(True)
                return
        # listede olmayan değer: hiçbir düğme seçili olmasın (eski seçim kalmasın)
        self.group.setExclusive(False)
        for b in self.group.buttons():
            b.setChecked(False)
        self.group.setExclusive(True)


class Toggle(QCheckBox):
    """Kaydırmalı aç/kapa anahtarı."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(40, 24)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        track = QColor(T.ACCENT if on else T.BORDER_2)
        if not self.isEnabled():
            track.setAlpha(90)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(1, 2, 38, 20), 10, 10)
        p.setBrush(QColor(T.ACCENT_TEXT if on else "#c9ced6"))
        x = 21 if on else 5
        p.drawEllipse(QRectF(x, 5, 14, 14))


# --------------------------------------------------------------------- alan düzenleyici
UNSELECTED = "__secilmedi__"       # seçim kutularında "Seçilmedi" öğesinin verisi


class FieldRow(QWidget):
    """Etiket + ℹ + değiştirildi noktası + düzenleyici + birim."""
    edited = pyqtSignal(str)
    revert_requested = pyqtSignal(str)   # alan anahtarı: yüklü değere dön
    # Önerilen aralık uyarısı yalnızca gerçek veri yüklendiyse gösterilir (açılıştaki 0'lar için değil)
    warn_enabled = False

    def __init__(self, f: Field, parent=None):
        super().__init__(parent)
        self.f = f
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.label = QLabel(f.label)
        lay.addWidget(self.label)
        if f.what or f.why or f.advice:
            lay.addWidget(InfoIcon(f.help_html()))
        lay.addStretch(1)
        self.dot = Dot(T.ACCENT, 7)
        self.dot.setToolTip("Sürücüdeki değerden farklı")
        self.dot.setVisible(False)
        lay.addWidget(self.dot)

        k = f.kind
        # Kutunun kabul ettiği aralık = sürücünün saklayabileceği tam aralık. Şemadaki lo/hi
        # yalnızca önerilen aralıktır; dışına çıkan değer kırpılmaz, turuncu uyarıyla gösterilir.
        hard_lo, hard_hi = P.STORAGE_RANGE.get(f.key, (f.lo, f.hi))
        hard_lo, hard_hi = min(hard_lo, f.lo), max(hard_hi, f.hi)
        if k == "int":
            ed = QSpinBox()
            ed.setRange(int(hard_lo), int(hard_hi))
            ed.setSingleStep(int(f.step))
            ed.valueChanged.connect(self._emit)
        elif k == "float":
            ed = QDoubleSpinBox()
            ed.setDecimals(f.decimals)
            ed.setRange(hard_lo, hard_hi)
            ed.setSingleStep(f.step)
            ed.valueChanged.connect(self._emit)
        elif k == "bool":
            ed = Toggle()
            ed.toggled.connect(self._emit)
        elif k == "choice":
            ed = QComboBox()
            for val, lab in f.choices:
                ed.addItem(lab, val)
            ed.currentIndexChanged.connect(self._emit)
        elif k == "radio":
            ed = Segmented(f.choices)
            ed.changed.connect(self._emit)
        else:
            raise ValueError(k)
        self.editor = ed
        if k in ("int", "float"):
            ed.setFixedWidth(112)
            ed.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            ed.setKeyboardTracking(False)
            if f.readonly:
                ed.setReadOnly(True)
        elif k == "choice":
            ed.setMinimumWidth(150)
        lay.addWidget(ed)
        u = QLabel(f.unit)
        u.setObjectName("unit")
        u.setFixedWidth(30)
        lay.addWidget(u)
        self.old_lbl = QLabel()
        self.old_lbl.setObjectName("dim")
        self.old_lbl.setVisible(False)
        lay.addWidget(self.old_lbl)
        self.revert_btn = QPushButton("Geri al")
        self.revert_btn.setObjectName("smallBtn")
        self.revert_btn.setToolTip("Bu alanı sürücüden okunan / dosyadan açılan değere döndürür.")
        self.revert_btn.clicked.connect(lambda: self.revert_requested.emit(self.f.key))
        self.revert_btn.setVisible(False)
        lay.addWidget(self.revert_btn)
        self._loading = False
        self._last = ed.value() if k in ("int", "float") else None

    def _emit(self, *_):
        ro = self.f.revert_outside
        if ro and not self._loading and self.f.kind in ("int", "float"):
            v = self.editor.value()
            if v < ro[0] or v > ro[1]:
                # orijinal EM_V60 gibi: aralık dışı giriş kabul edilmez, önceki değere dönülür
                self._loading = True
                self.editor.setValue(self._last)
                self._loading = False
                self.editor.setToolTip(f"{ro[0]} ile {ro[1]} arasında olmalı; giriş geri alındı.")
                return
        if self.f.kind in ("int", "float"):
            self._last = self.editor.value()
        self._update_warn()
        if not self._loading:
            self.edited.emit(self.f.key)

    def out_of_range(self) -> bool:
        """Değer önerilen (şema) aralığın dışında mı? Yalnızca sayısal alanlar için."""
        if self.f.kind not in ("int", "float") or not FieldRow.warn_enabled:
            return False
        v = self.editor.value()
        eps = 0.5 * 10 ** -(self.f.decimals or 0) if self.f.kind == "float" else 0
        return v < self.f.lo - eps or v > self.f.hi + eps

    def range_text(self) -> str:
        d = self.f.decimals if self.f.kind == "float" else 0
        return f"{self.f.lo:.{d}f} – {self.f.hi:.{d}f}{(' ' + self.f.unit) if self.f.unit else ''}"

    def _update_warn(self):
        if self.f.kind not in ("int", "float"):
            return
        oor = self.out_of_range()
        if bool(self.editor.property("outOfRange")) != oor:
            self.editor.setProperty("outOfRange", oor)
            self.editor.style().unpolish(self.editor)
            self.editor.style().polish(self.editor)
        self.editor.setToolTip(f"Önerilen aralığın dışında ({self.range_text()}). "
                               "Değer sürücüdeki gibi gösteriliyor, kırpılmadı." if oor else "")

    def get(self):
        k = self.f.kind
        ed = self.editor
        if k in ("int", "float"):
            return ed.value()
        if k == "bool":
            return ed.isChecked()
        if k == "choice":
            d = ed.currentData()
            return None if d == UNSELECTED else d
        return ed.value()

    def set(self, v):
        self._loading = True
        k = self.f.kind
        ed = self.editor
        try:
            if k == "int":
                ed.setValue(int(v))
            elif k == "float":
                ed.setValue(float(v))
            elif k == "bool":
                ed.setChecked(bool(v))
            elif k == "choice":
                ph = ed.count() and ed.itemData(0) == UNSELECTED
                if v is None:
                    if not ph:
                        ed.insertItem(0, "Seçilmedi", UNSELECTED)
                    ed.setCurrentIndex(0)
                else:
                    if ph:
                        ed.removeItem(0)
                    i = ed.findData(v)
                    if i < 0:   # bilinmeyen değer: kaybolmasın diye listeye ekle
                        ed.addItem(self.f.unknown_labels.get(v, f"Kod {v}"), v)
                        i = ed.count() - 1
                    ed.setCurrentIndex(i)
            elif v is None:
                ed.set_value(None)          # hiçbir seçenek işaretli değil = Seçilmedi
            else:
                ed.set_value(bool(v) if isinstance(self.f.choices[0][0], bool) else v)
        finally:
            self._loading = False
        if k in ("int", "float"):
            self._last = ed.value()
        self._update_warn()

    def flash(self, ms: int = 1600):
        """Arama sonucunu kısa süre vurgular."""
        self.setObjectName("fieldRowFlash")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QWidget#fieldRowFlash {{ background: {T.rgba(T.ACCENT, 0.16)}; border-radius: 8px; }}")
        self.label.setStyleSheet(f"color: {T.ACCENT}; font-weight: 600;")

        def off():
            self.setStyleSheet("")
            self.label.setStyleSheet("")
        QTimer.singleShot(ms, off)

    def set_dirty(self, dirty: bool, old_text: Optional[str] = None):
        """Değiştirildi işareti; old_text verilirse yanında 'Sürücüde: …' ve 'Geri al' gösterilir."""
        self.dot.setVisible(dirty)
        self.old_lbl.setVisible(dirty and old_text is not None)
        self.revert_btn.setVisible(dirty)
        if old_text is not None:
            self.old_lbl.setText(f"{old_text}")

    @staticmethod
    def format_value(f: Field, v) -> str:
        """Alan değerini kullanıcıya gösterilen biçimde yazar (eski değer etiketi için)."""
        if v is None:
            return "Seçilmedi"
        if f.kind == "bool":
            return "Açık" if v else "Kapalı"
        if f.kind == "choice":
            for val, lab in f.choices:
                if val == v:
                    return lab
            return f.unknown_labels.get(v, f"Kod {v}")
        if f.kind == "float":
            return f"{float(v):.{f.decimals}f}{(' ' + f.unit) if f.unit else ''}"
        return f"{v}{(' ' + f.unit) if f.unit else ''}"


# --------------------------------------------------------------------- göstergeler
class ArcGauge(QWidget):
    def __init__(self, title: str, unit: str, lo: float, hi: float, decimals: int = 0, parent=None):
        super().__init__(parent)
        self.title, self.unit, self.lo, self.hi, self.dec = title, unit, lo, hi, decimals
        self.value: Optional[float] = None
        self.limit: Optional[float] = None
        self.setMinimumSize(200, 170)
        self.color = QColor(T.ACCENT)

    def set_value(self, v: Optional[float], color: str = T.ACCENT):
        self.value = v
        self.color = QColor(color)
        self.update()

    def set_limit(self, v: Optional[float]):
        """Ayarlı sınır işareti. None veya ölçek dışı (<=0 ya da >=65000, sürücünün 'kapalı' değeri) ise gizlenir."""
        self.limit = v if v is not None and 0 < v < 65000 else None
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        size = min(w - 30, (h - 20) * 1.35)
        rect = QRectF((w - size) / 2, 14, size, size)
        start, span = 215, -250
        pen = QPen(QColor(T.BORDER_2), 7, cap=Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, start * 16, span * 16)
        if self.value is not None:
            frac = max(0.0, min(1.0, (abs(self.value) - self.lo) / (self.hi - self.lo)))
            if self.limit is not None and abs(self.value) >= 0.8 * self.limit:
                pen.setColor(QColor(T.DANGER if abs(self.value) > self.limit else T.WARN))
            else:
                pen.setColor(self.color)
            p.setPen(pen)
            p.drawArc(rect, start * 16, int(span * frac * 16))
        if self.limit is not None:
            lf = max(0.0, min(1.0, (self.limit - self.lo) / (self.hi - self.lo)))
            ang = math.radians(start - span * lf)
            cx, cy0 = rect.center().x(), rect.center().y()
            r_out, r_in = rect.width() / 2 + 6, rect.width() / 2 - 8
            p.setPen(QPen(QColor(T.TEXT), 2))
            p.drawLine(QPointF(cx + r_in * math.cos(ang), cy0 - r_in * math.sin(ang)),
                       QPointF(cx + r_out * math.cos(ang), cy0 - r_out * math.sin(ang)))
        p.setPen(QColor(T.MUTED))
        f = px_font(self, 14)
        p.setFont(f)
        cy = rect.center().y()
        p.drawText(QRectF(0, cy - 44, w, 22), Qt.AlignmentFlag.AlignCenter, self.title)
        p.setPen(QColor(T.TEXT))
        f2 = px_font(self, 30, QFont.Weight.DemiBold)
        p.setFont(f2)
        txt = "—" if self.value is None else f"{self.value:.{self.dec}f}"
        p.drawText(QRectF(0, cy - 22, w, 48), Qt.AlignmentFlag.AlignCenter, f"{txt} {self.unit}".strip())


class VBar(QWidget):
    def __init__(self, title: str, lo=-20, hi=150, parent=None):
        super().__init__(parent)
        self.title, self.lo, self.hi = title, lo, hi
        self.value: Optional[float] = None
        self.warn = 90
        self.danger = 120
        self.setMinimumSize(70, 170)

    def set_value(self, v):
        self.value = v
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        bw = 14
        top, bottom = 8, h - 52
        x = (w - bw) / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(T.BORDER_2))
        p.drawRoundedRect(QRectF(x, top, bw, bottom - top), 7, 7)
        if self.value is not None:
            frac = max(0.04, min(1.0, (self.value - self.lo) / (self.hi - self.lo)))
            c = T.DANGER if self.value >= self.danger else (T.WARN if self.value >= self.warn else T.ACCENT)
            p.setBrush(QColor(c))
            hh = (bottom - top) * frac
            p.drawRoundedRect(QRectF(x, bottom - hh, bw, hh), 7, 7)
        p.setPen(QColor(T.MUTED))
        p.drawText(QRectF(0, bottom + 6, w, 18), Qt.AlignmentFlag.AlignCenter, self.title)
        p.setPen(QColor(T.TEXT))
        p.setFont(px_font(self, 18, QFont.Weight.DemiBold))
        txt = "—" if self.value is None else f"{self.value:.0f}°C"
        p.drawText(QRectF(0, bottom + 24, w, 26), Qt.AlignmentFlag.AlignCenter, txt)


class Badge(QLabel):
    """Durum rozeti: açık/kapalı."""

    def __init__(self, text: str, on_color: str = T.ACCENT, parent=None):
        super().__init__(text, parent)
        self.on_color = on_color
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(30)
        self.set_on(False)

    def set_on(self, on: bool, color: Optional[str] = None):
        c = color or self.on_color
        if on:
            self.setStyleSheet(f"background:{T.rgba(c, 0.13)}; color:{c}; border:1px solid {T.rgba(c, 0.7)}; border-radius:15px;"
                               "padding:4px 12px; font-weight:600;")
        else:
            self.setStyleSheet(f"background:{T.INPUT}; color:{T.DIM}; border:1px solid {T.BORDER_2};"
                               "border-radius:15px; padding:4px 12px;")


class StatusPill(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.set_state("Bağlantı yok", T.DIM)

    def set_state(self, text: str, color: str):
        self.setText(f"<span style='color:{color}'>●</span>&nbsp; {text}")
        self.setStyleSheet(f"background:{T.rgba(color, 0.10)}; border:1px solid {T.rgba(color, 0.35)}; border-radius:16px;"
                           f"padding:6px 14px; color:{T.TEXT}; font-weight:500;")


class LineChart(QWidget):
    """Son N örneği çizen hafif canlı grafik; birden çok seri, duraklatma ve fareyle değer okuma.

    Eski tek seri kullanımı (push / clear / data) çalışmaya devam eder: bu durumda 'default'
    adlı tek bir seri kullanılır.
    """
    SAMPLE_S = 0.25          # örnek aralığı (sürücü 250 ms'de bir veri yollar)

    def __init__(self, capacity=240, parent=None):
        super().__init__(parent)
        self.capacity = capacity
        self.specs: List[tuple] = [("default", "", T.ACCENT, "", 0)]   # (anahtar, ad, renk, birim, ondalık)
        self.series: dict = {"default": deque(maxlen=capacity)}
        self.visible: dict = {"default": True}
        self.unit = ""
        self.paused = False
        self._frozen: Optional[dict] = None
        self._hover_x: Optional[float] = None
        self.setMouseTracking(True)
        self.setMinimumHeight(220)

    # --- eski tek seri API'si
    @property
    def data(self) -> deque:
        return self.series[self.specs[0][0]]

    def push(self, v: float):
        self.push_multi({self.specs[0][0]: v})

    # --- çok seri API'si
    def set_series(self, specs):
        """specs: [(anahtar, ad, renk, birim, ondalık), ...]"""
        self.specs = list(specs)
        self.series = {k: deque(maxlen=self.capacity) for k, *_ in self.specs}
        self.visible = {k: True for k, *_ in self.specs}
        self._frozen = None
        self.update()

    def set_visible(self, key: str, on: bool):
        self.visible[key] = on
        self.update()

    def push_multi(self, values: dict):
        for k, v in values.items():
            if k in self.series and v is not None:
                self.series[k].append(float(v))
        if not self.paused:
            self.update()

    def clear(self):
        for d in self.series.values():
            d.clear()
        self._frozen = None
        self.update()

    def set_paused(self, on: bool):
        self.paused = on
        self._frozen = {k: list(d) for k, d in self.series.items()} if on else None
        self.update()

    def _data(self) -> dict:
        return self._frozen if self._frozen is not None else {k: list(d) for k, d in self.series.items()}

    # --- fare
    def mouseMoveEvent(self, e):
        self._hover_x = e.position().x()
        self.update()

    def leaveEvent(self, e):
        self._hover_x = None
        self.update()

    # --- çizim
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        pad_l, pad_r, pad_t, pad_b = 52, 10, 26, 22
        pw, ph = w - pad_l - pad_r, h - pad_t - pad_b
        p.setPen(QPen(QColor(T.BORDER), 1))
        for i in range(4):
            y = pad_t + ph * i / 3
            p.drawLine(QPointF(pad_l, y), QPointF(w - pad_r, y))
        data = self._data()
        shown = [s for s in self.specs if self.visible.get(s[0]) and len(data.get(s[0], [])) >= 2]
        if not shown:
            p.setPen(QColor(T.DIM))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Veri bekleniyor")
            return
        n = self.capacity

        def x_of(idx, length):
            return pad_l + pw * (n - length + idx) / (n - 1)

        hover_idx = {}
        legend = []
        for si, (key, name, color, unit, dec) in enumerate(shown):
            vals = data[key]
            lo, hi = min(vals), max(vals)
            if hi - lo < 1e-6:
                hi, lo = hi + 1, lo - 1
            span = hi - lo
            lo -= span * 0.1
            hi += span * 0.1

            def y_of(v):
                return pad_t + ph * (1 - (v - lo) / (hi - lo))
            if si == 0:                                  # sol eksen ilk görünen serinin ölçeği
                p.setPen(QColor(color))
                for i in range(4):
                    v = hi - (hi - lo) * i / 3
                    p.drawText(QRectF(0, pad_t + ph * i / 3 - 8, pad_l - 6, 16),
                               Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{v:.{dec}f}")
            pts = [QPointF(x_of(i, len(vals)), y_of(v)) for i, v in enumerate(vals)]
            path = QPainterPath(pts[0])
            for pt in pts[1:]:
                path.lineTo(pt)
            if len(shown) == 1:                          # tek seride eski dolgu görünümü
                fill = QPainterPath(path)
                fill.lineTo(pts[-1].x(), pad_t + ph)
                fill.lineTo(pts[0].x(), pad_t + ph)
                g = QLinearGradient(0, pad_t, 0, pad_t + ph)
                c1 = QColor(color)
                c1.setAlpha(70)
                c2 = QColor(color)
                c2.setAlpha(0)
                g.setColorAt(0, c1)
                g.setColorAt(1, c2)
                p.fillPath(fill, g)
            p.setPen(QPen(QColor(color), 2))
            p.drawPath(path)
            # tepe noktası
            mi = max(range(len(vals)), key=lambda i: vals[i])
            p.setBrush(QColor(color))
            p.drawEllipse(pts[mi], 3, 3)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QColor(color))
            lbl = f"{vals[mi]:.{dec}f}"
            tx = min(max(pts[mi].x() - 30, pad_l), w - pad_r - 60)
            p.drawText(QRectF(tx, max(pts[mi].y() - 18, pad_t - 2), 60, 14), Qt.AlignmentFlag.AlignCenter, lbl)
            legend.append((name, color, f"{vals[-1]:.{dec}f} {unit}".strip()))
            if self._hover_x is not None and pad_l <= self._hover_x <= w - pad_r:
                idx = round((self._hover_x - pad_l) / pw * (n - 1)) - (n - len(vals))
                if 0 <= idx < len(vals):
                    hover_idx[key] = (idx, len(vals))
        # gösterge (legend) — son değerler
        x = pad_l
        f = px_font(self, 12)
        p.setFont(f)
        if any(s[1] for s in shown):
            for name, color, val in legend:
                txt = f"{name}: {val}"
                p.setPen(QColor(color))
                p.drawText(QRectF(x, 2, 400, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, txt)
                x += p.fontMetrics().horizontalAdvance(txt) + 18
        if self.paused:
            p.setPen(QColor(T.WARN))
            p.drawText(QRectF(0, 2, w - pad_r, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       "DURAKLATILDI")
        # fare imleci
        if hover_idx:
            key0 = shown[0][0]
            idx0, len0 = hover_idx.get(key0, next(iter(hover_idx.values())))
            hx = x_of(idx0, len0)
            p.setPen(QPen(QColor(T.MUTED), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(hx, pad_t), QPointF(hx, pad_t + ph))
            secs = (len0 - 1 - idx0) * self.SAMPLE_S
            lines = [f"−{secs:.1f} s"] + [f"{name}: {data[k][hover_idx[k][0]]:.{dec}f} {unit}".strip()
                                           for k, name, _c, unit, dec in shown if k in hover_idx]
            fm = p.fontMetrics()
            bw = max(fm.horizontalAdvance(t) for t in lines) + 16
            bh = 16 * len(lines) + 8
            bx = hx + 10 if hx + 10 + bw < w - pad_r else hx - 10 - bw
            p.setPen(QPen(QColor(T.BORDER_2), 1))
            p.setBrush(QColor(T.PANEL_2))
            p.drawRoundedRect(QRectF(bx, pad_t + 4, bw, bh), 6, 6)
            p.setBrush(Qt.BrushStyle.NoBrush)
            for i, t in enumerate(lines):
                p.setPen(QColor(T.TEXT if i else T.MUTED))
                p.drawText(QRectF(bx + 8, pad_t + 8 + 16 * i, bw - 12, 16), Qt.AlignmentFlag.AlignLeft, t)
        p.setPen(QColor(T.DIM))
        total = round(n * self.SAMPLE_S)
        p.drawText(QRectF(pad_l, h - 18, pw, 16), Qt.AlignmentFlag.AlignLeft, f"−{total} s")
        p.drawText(QRectF(pad_l, h - 18, pw, 16), Qt.AlignmentFlag.AlignHCenter, f"−{total // 2} s")
        p.drawText(QRectF(pad_l, h - 18, pw, 16), Qt.AlignmentFlag.AlignRight, "şimdi")


class ThrottleBar(QWidget):
    """0 – 5.5 V gaz aralığı: düşük koruma, başlangıç, bitiş ve yüksek koruma."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.vals = [0.8, 1.2, 4.2, 4.6]
        self.setMinimumHeight(92)

    def set_values(self, vals: List[float]):
        self.vals = vals
        self.update()

    def paintEvent(self, e):
        if self.vals is None:              # veri yok: yalnızca boş ölçek
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QColor(T.DIM))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Sürücüden okununca gösterilecek")
            p.end()
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        x0, x1, y = 40, w - 40, 46

        def X(v):
            return x0 + (x1 - x0) * max(0.0, min(5.5, v)) / 5.5
        lo, st, en, hi = self.vals
        p.setPen(Qt.PenStyle.NoPen)
        segs = [(0, lo, T.DANGER), (lo, st, T.BORDER_2), (st, en, T.ACCENT), (en, hi, T.BORDER_2),
                (hi, 5.5, T.DANGER)]
        for a, b, c in segs:
            if b > a:
                p.setBrush(QColor(c))
                p.drawRoundedRect(QRectF(X(a), y - 3, X(b) - X(a), 6), 3, 3)
        p.setFont(px_font(self, 11))
        p.setPen(QColor(T.DIM))
        p.drawText(QRectF(0, y - 8, x0 - 8, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "0 V")
        p.drawText(QRectF(x1 + 8, y - 8, 40, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "5,5 V")
        labels = ["Düşük koruma", "Başlangıç", "Tam gaz", "Yüksek koruma"]
        for i, v in enumerate(self.vals):
            below = i % 2 == 0
            p.setBrush(QColor("#c9ced6"))
            p.setPen(QPen(QColor(T.PANEL), 2))
            p.drawEllipse(QPointF(X(v), y), 7, 7)
            align = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
            ty = y + 12 if below else y - 44
            p.setPen(QColor(T.TEXT))
            p.drawText(QRectF(X(v) - 60, ty if below else ty + 16, 120, 16), align, f"{v:.2f} V".replace(".", ","))
            p.setPen(QColor(T.DIM))
            p.drawText(QRectF(X(v) - 60, ty + 16 if below else ty, 120, 16), align, labels[i])


class Toast(QLabel):
    def __init__(self, parent):
        super().__init__(parent)
        self.setVisible(False)
        self.setWordWrap(True)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)

    def show_msg(self, text: str, kind: str = "info", ms: int = 4500):
        c = {"ok": T.OK, "error": T.DANGER, "warn": T.WARN}.get(kind, T.ACCENT)
        self.setText(text)
        self.setStyleSheet(f"background:{T.PANEL_2}; border:1px solid {c}; border-left:4px solid {c};"
                           f"border-radius:10px; padding:12px 16px; color:{T.TEXT};")
        self.setFixedWidth(400)
        self.setMinimumHeight(0)
        self.adjustSize()
        self.setFixedHeight(self.heightForWidth(400) if self.heightForWidth(400) > 0 else self.sizeHint().height())
        par = self.parentWidget()
        self.move(par.width() - self.width() - 24, par.height() - self.height() - 64)
        self.raise_()
        self.show()
        self.timer.start(ms)
