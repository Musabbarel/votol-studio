"""Uygulama sayfaları."""

from __future__ import annotations

import csv
import time
from collections import deque
from typing import Dict, List, Optional

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QGuiApplication
from PyQt6.QtWidgets import (
    QAbstractItemView, QComboBox, QCompleter, QFileDialog, QGridLayout, QHBoxLayout, QHeaderView,
    QLabel, QMessageBox, QPushButton, QScrollArea, QSlider, QSpinBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from backend import protocol as P
from ui import theme as T
from ui.schema import Card as CardSpec, Field
from ui.drivemode import DriveModeWindow
from ui.faults import oneri
from ui.livestats import LiveStats
from ui.widgets import (UNSELECTED, ArcGauge, Badge, Card, Dot, FieldRow, LineChart, Segmented, ThrottleBar,
                        Toggle, VBar)


def scroll_wrap(inner: QWidget) -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setWidget(inner)
    sa.setFrameShape(QScrollArea.Shape.NoFrame)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return sa


class PageHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 6)
        col = QVBoxLayout()
        t = QLabel(title)
        t.setObjectName("pageTitle")
        col.addWidget(t)
        if subtitle:
            s = QLabel(subtitle)
            s.setObjectName("pageSubtitle")
            s.setWordWrap(True)
            col.addWidget(s)
        lay.addLayout(col, 1)
        self.right = QHBoxLayout()
        lay.addLayout(self.right)


# ===================================================================== parametre sayfası
class SettingsPage(QWidget):
    """Şemadan otomatik üretilen ayar sayfası."""
    edited = pyqtSignal(str)
    revert_requested = pyqtSignal(str)

    def __init__(self, title: str, subtitle: str, cards: List[CardSpec], parent=None):
        super().__init__(parent)
        self.rows: Dict[str, FieldRow] = {}
        inner = QWidget()
        inner.setObjectName("content")
        v = QVBoxLayout(inner)
        v.setContentsMargins(32, 26, 32, 32)
        v.setSpacing(18)
        self.header = PageHeader(title, subtitle)
        v.addWidget(self.header)
        grid = QHBoxLayout()
        grid.setSpacing(18)
        self.columns = [QVBoxLayout(), QVBoxLayout()]
        for c in self.columns:
            c.setSpacing(18)
            grid.addLayout(c, 1)
        v.addLayout(grid)
        self.cards: Dict[str, Card] = {}
        for spec in cards:
            card = Card(spec.title, spec.subtitle)
            self.cards[spec.title] = card
            for f in spec.fields:
                row = FieldRow(f)
                row.edited.connect(self.edited.emit)
                row.revert_requested.connect(self.revert_requested.emit)
                self.rows[f.key] = row
                card.add(row)
            self.columns[spec.column].addWidget(card)
        for c in self.columns:
            c.addStretch(1)
        v.addStretch(1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(scroll_wrap(inner))

    def load(self, p: P.VotolParameters):
        for k, row in self.rows.items():
            row.set(getattr(p, k))

    def store(self, p: P.VotolParameters):
        for k, row in self.rows.items():
            if not row.f.readonly:
                setattr(p, k, row.get())

    def mark_dirty(self, base: P.VotolParameters) -> int:
        n = 0
        src = "Sürücüde" if base.loaded_from_device else "Önceki"
        for k, row in self.rows.items():
            bv = getattr(base, k)
            d = not same(row.get(), bv, row.f)
            row.set_dirty(d, f"{src}: {FieldRow.format_value(row.f, bv)}" if d else None)
            n += d
        return n


def same(a, b, f: Optional[Field] = None) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        tol = 0.5 * 10 ** -(f.decimals if f else 2)
        return abs(float(a) - float(b)) < tol + 1e-9
    return a == b


class BatteryPage(SettingsPage):
    def __init__(self, cards, parent=None):
        super().__init__("Batarya ve gaz", "Voltaj korumaları, gaz kolu aralığı ve kalkış davranışı.",
                         cards, parent)
        self.tbar = ThrottleBar()
        card = self.cards["Gaz kolu"]
        card.lay.insertWidget(1, self.tbar)
        for k in ("throttle_low_protect", "throttle_start_voltage", "throttle_end_voltage",
                  "throttle_high_protect"):
            self.rows[k].edited.connect(self._sync_bar)
        self.warn = QLabel()
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet(f"color:{T.WARN}")
        card.add(self.warn)
        self.vwarn = QLabel()
        self.vwarn.setWordWrap(True)
        self.vwarn.setStyleSheet(f"color:{T.WARN}")
        self.cards["Batarya koruması"].add(self.vwarn)
        for k in ("over_voltage", "under_voltage", "soft_under_voltage"):
            self.rows[k].edited.connect(self._sync_bar)
        self.rows["battery_voltage_idx"].edited.connect(self._battery_defaults)

    def _battery_defaults(self, *_):
        """Orijinal gibi: batarya voltajı seçilince voltaj eşiklerini tablodan doldur."""
        i = self.rows["battery_voltage_idx"].get()
        if i is None or not 0 <= i < len(P.BATTERY_DEFAULTS):
            return
        for k, v in zip(("over_voltage", "under_voltage", "soft_under_voltage", "under_voltage_variation"),
                        P.BATTERY_DEFAULTS[i]):
            self.rows[k].editor.setValue(v)     # 'edited' sinyali gider, değişiklik işaretlenir

    def load(self, p):
        super().load(p)
        self._sync_bar()

    def _sync_bar(self, *_):
        vals = [self.rows[k].get() for k in ("throttle_low_protect", "throttle_start_voltage",
                                             "throttle_end_voltage", "throttle_high_protect")]
        self.tbar.set_values(vals if FieldRow.warn_enabled else None)
        if not FieldRow.warn_enabled:      # henüz veri yok: açılıştaki 0'lar için uyarı gösterme
            self.warn.setText("")
            self.vwarn.setText("")
            return
        self.warn.setText("" if vals == sorted(vals) else
                          "Sıralama hatalı: düşük koruma < başlangıç < tam gaz < yüksek koruma olmalı.")
        uv, suv, ov = (self.rows[k].get() for k in ("under_voltage", "soft_under_voltage", "over_voltage"))
        msgs = []
        if suv <= uv:
            msgs.append("Yumuşak düşük voltaj, düşük voltajdan yüksek olmalı (kılavuz: yaklaşık 3 V fazla).")
        if ov <= suv:
            msgs.append("Aşırı voltaj, düşük voltaj eşiklerinden yüksek olmalı.")
        self.vwarn.setText(" ".join(msgs))


# ===================================================================== gösterge
class DashboardPage(QWidget):
    connect_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        inner = QWidget()
        inner.setObjectName("content")
        v = QVBoxLayout(inner)
        v.setContentsMargins(32, 26, 32, 32)
        v.setSpacing(18)
        self.header = PageHeader("Gösterge", "Sürücüden 250 ms'de bir alınan canlı veriler.")
        v.addWidget(self.header)
        self.link = QLabel()
        self.header.right.addWidget(self.link)
        self.btn_drive = QPushButton("Sürüş modu")
        self.btn_drive.setToolTip("Tam ekran, büyük rakamlı gösterge (Esc ile çıkılır)")
        self.btn_drive.clicked.connect(self.open_drive_mode)
        self.header.right.addWidget(self.btn_drive)
        self.drive: Optional[DriveModeWindow] = None
        self._limits = None

        self.fault_strip = QLabel()
        self.fault_strip.setWordWrap(True)
        self.fault_strip.setStyleSheet(
            f"background:{T.rgba(T.DANGER, 0.14)}; border:1px solid {T.DANGER}; border-radius:10px;"
            f"color:{T.TEXT}; padding:10px 14px; font-weight:600;")
        self.fault_strip.hide()
        v.addWidget(self.fault_strip)

        self.empty = Card("Sürücü bağlı değil",
                          "Gösterge canlı veri alınca dolacak. Bağlanmak için aşağıdaki düğmeyi kullanın.")
        for tip in ("Sürücünün seri/USB kablosu takılı ve kontak açık mı?",
                    "Doğru port ve baud hızı seçili mi (Portlar sayfası)?",
                    "Aynı portu başka bir program kullanıyor olabilir mi?"):
            lbl = QLabel("•  " + tip)
            lbl.setObjectName("muted")
            self.empty.add(lbl)
        self.btn_connect = QPushButton("Bağlan")
        self.btn_connect.clicked.connect(self.connect_requested.emit)
        self.empty.add(self.btn_connect)
        v.addWidget(self.empty)

        row1 = QHBoxLayout()
        row1.setSpacing(18)
        self.g_rpm = ArcGauge("Devir", "rpm", 0, 6000)
        self.g_v = ArcGauge("Voltaj", "V", 0, 120, 1)
        self.g_a = ArcGauge("Akım", "A", 0, 300, 1)
        for g in (self.g_rpm, self.g_v, self.g_a):
            c = Card()
            c.add(g)
            row1.addWidget(c, 3)
        tc = Card()
        th = QHBoxLayout()
        self.t_ctrl = VBar("Sürücü")
        self.t_mot = VBar("Motor")
        th.addWidget(self.t_ctrl)
        th.addWidget(self.t_mot)
        tc.add(th)
        row1.addWidget(tc, 2)
        v.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(18)
        gear_card = Card("Vites ve durum")
        gl = QHBoxLayout()
        self.gear_chips = []
        for name in "LMHS":
            b = QPushButton(name)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setEnabled(True)
            b.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.gear_chips.append(b)
            gl.addWidget(b)
        gl.addSpacing(10)
        self.state = QLabel("—")
        self.state.setStyleSheet("font-size:15px; font-weight:600;")
        gl.addWidget(self.state)
        gl.addStretch(1)
        gear_card.add(gl)
        bl = QGridLayout()
        bl.setSpacing(8)
        self.badges = {}
        for i, (k, label, color) in enumerate([
                ("brake", "Fren", T.WARN), ("reverse", "Geri", T.ACCENT), ("park", "Park", T.ACCENT),
                ("regen", "Rejen", T.OK), ("side", "Yan ayak", T.WARN), ("alarm", "Alarm", T.DANGER)]):
            b = Badge(label, color)
            self.badges[k] = b
            bl.addWidget(b, i // 3, i % 3)
        gear_card.add(bl)
        extra = QHBoxLayout()
        self.coef = QLabel("Sıcaklık katsayısı: —")
        self.coef.setObjectName("muted")
        self.fault_hex = QLabel("Arıza kodu: —")
        self.fault_hex.setObjectName("muted")
        extra.addWidget(self.coef)
        extra.addStretch(1)
        extra.addWidget(self.fault_hex)
        gear_card.add(extra)
        row2.addWidget(gear_card, 1)

        fault_card = Card("Arızalar")
        fg = QGridLayout()
        fg.setSpacing(8)
        self.lamps = []
        for i, (label, mask) in enumerate(P.FAULT_LAMPS):
            b = Badge(label, T.DANGER)
            self.lamps.append((b, mask))
            fg.addWidget(b, i // 3, i % 3)
        fault_card.add(fg)
        self.fault_list = QLabel("Arıza yok.")
        self.fault_list.setWordWrap(True)
        self.fault_list.setObjectName("muted")
        fault_card.add(self.fault_list)
        row2.addWidget(fault_card, 1)
        v.addLayout(row2)

        # --- oturum: anlık güç, net enerji ve tepe değerler
        self.stats = LiveStats()
        sess = Card("Oturum", "Bağlantı süresince hesaplanır; enerji rejen düşülmüş net değerdir.")
        b_reset = QPushButton("Sıfırla")
        b_reset.clicked.connect(self.reset_stats)
        sess.head.addWidget(b_reset)
        sg = QGridLayout()
        sg.setHorizontalSpacing(28)
        sg.setVerticalSpacing(4)
        self.stat_lbls = {}
        for i, (k, label) in enumerate([("power", "Anlık güç"), ("energy", "Net enerji"),
                                        ("max_current", "Maks. akım"), ("max_regen", "Maks. rejen"),
                                        ("min_voltage", "En düşük voltaj"), ("max_rpm", "Maks. devir"),
                                        ("max_ctrl", "Maks. sürücü"), ("max_motor", "Maks. motor")]):
            name = QLabel(label)
            name.setObjectName("metricLabel")
            val = QLabel("—")
            val.setStyleSheet("font-size:20px; font-weight:600;")
            sg.addWidget(name, 0, i)
            sg.addWidget(val, 1, i)
            self.stat_lbls[k] = val
        sess.lay.addLayout(sg)
        v.addWidget(sess)

        chart_card = Card("Canlı grafik")
        self.series_btns = {}
        for key, label, on in (("rpm", "Devir", True), ("voltage", "Voltaj", False),
                               ("current", "Akım", True), ("motor_temp", "Motor °C", False)):
            b = QPushButton(label)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setChecked(on)
            b.toggled.connect(lambda checked, k=key: self._series_toggled(k, checked))
            self.series_btns[key] = b
            chart_card.head.addWidget(b)
        self.btn_pause = QPushButton("Duraklat")
        self.btn_pause.setCheckable(True)
        self.btn_pause.toggled.connect(self._pause_toggled)
        chart_card.head.addWidget(self.btn_pause)
        self.btn_rec = QPushButton("Kaydı başlat")
        self.btn_rec.setIcon(T.icon("download"))
        self.btn_rec.clicked.connect(self._toggle_record)
        chart_card.head.addWidget(self.btn_rec)
        self.chart = LineChart()
        self.chart.set_series([("rpm", "Devir", T.ACCENT, "rpm", 0), ("voltage", "Voltaj", "#8ab4f8", "V", 1),
                               ("current", "Akım", T.WARN, "A", 1), ("motor_temp", "Motor", "#f28b82", "°C", 0)])
        for k, b in self.series_btns.items():
            self.chart.set_visible(k, b.isChecked())
        chart_card.add(self.chart)
        self.rec_info = QLabel("")
        self.rec_info.setObjectName("dim")
        chart_card.add(self.rec_info)
        v.addWidget(chart_card)
        v.addStretch(1)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(scroll_wrap(inner))
        self.history: Dict[str, deque] = {k: deque(maxlen=240) for k in
                                         ("rpm", "voltage", "current", "motor_temp")}
        self.recording: Optional[list] = None
        self.reset()

    def set_limits(self, p: P.VotolParameters):
        self.g_rpm.hi = max(1000, int(p.max_limited_rpm * 1.2) or 6000)
        self.g_v.hi = max(60.0, p.over_voltage * 1.1)
        self.g_a.hi = max(50, p.max_bus_current * 1.2)
        self.g_a.set_limit(p.max_bus_current or None)
        self._limits = (self.g_a.limit, (p.initial_temp, p.max_temp))
        if self.drive is not None:
            self._apply_drive_limits()
        self.t_ctrl.warn, self.t_ctrl.danger = 70, 90
        self.t_mot.warn, self.t_mot.danger = p.initial_temp, p.max_temp

    def reset(self):
        for g in (self.g_rpm, self.g_v, self.g_a):
            g.set_value(None)
        self.t_ctrl.set_value(None)
        self.t_mot.set_value(None)
        for c in self.gear_chips:
            c.setChecked(False)
        for b in self.badges.values():
            b.set_on(False)
        for b, _ in self.lamps:
            b.set_on(False)
        self.state.setText("—")
        self.set_link(False)

    def open_drive_mode(self):
        if self.drive is None:
            self.drive = DriveModeWindow(self)
            self.drive.closed.connect(self._drive_closed)
            self._apply_drive_limits()
        self.drive.showFullScreen()
        self.drive.raise_()
        self.drive.activateWindow()

    def _apply_drive_limits(self):
        if self._limits:
            self.drive.current_limit, self.drive.motor_temp_limits = self._limits

    def _drive_closed(self):
        self.drive = None

    def set_link(self, alive: bool, connected: bool = False):
        self.empty.setVisible(not alive)
        if alive:
            self.link.setText(f"<span style='color:{T.OK}'>●</span> Canlı veri geliyor")
        elif connected:
            self.link.setText(f"<span style='color:{T.WARN}'>●</span> Bağlı, veri gelmiyor "
                              "(kablo / kontak / baud hızını kontrol edin)")
        else:
            self.link.setText(f"<span style='color:{T.DIM}'>●</span> Bağlantı yok")

    def reset_stats(self):
        self.stats.reset()
        for lbl in self.stat_lbls.values():
            lbl.setText("—")

    def _show_stats(self):
        s = self.stats

        def f(v, fmt):
            return "—" if v is None else fmt.format(v)
        self.stat_lbls["power"].setText(f(s.power_w, "{:.0f} W"))
        self.stat_lbls["energy"].setText(f"{s.energy_wh:.2f} Wh")
        self.stat_lbls["max_current"].setText(f(s.max_current, "{:.1f} A"))
        self.stat_lbls["max_regen"].setText(f(s.max_regen, "{:.1f} A"))
        self.stat_lbls["min_voltage"].setText(f(s.min_voltage, "{:.1f} V"))
        self.stat_lbls["max_rpm"].setText(f(s.max_rpm, "{} rpm"))
        self.stat_lbls["max_ctrl"].setText(f(s.max_ctrl_temp, "{} °C"))
        self.stat_lbls["max_motor"].setText(f(s.max_motor_temp, "{} °C"))

    def update_telemetry(self, t: P.TelemetryData):
        if self.drive is not None:
            self.drive.update_telemetry(t)
        self.stats.add_telemetry(t)
        self._show_stats()
        self.g_rpm.set_value(t.rpm)
        self.g_v.set_value(t.voltage)
        self.g_a.set_value(t.current, T.OK if t.current < 0 else T.ACCENT)
        self.t_ctrl.set_value(t.controller_temp)
        self.t_mot.set_value(t.motor_temp)
        for i, c in enumerate(self.gear_chips):
            c.setChecked(i == t.gear_idx)
        self.badges["brake"].set_on(t.is_brake)
        self.badges["reverse"].set_on(t.is_reverse)
        self.badges["park"].set_on(t.is_park)
        self.badges["regen"].set_on(t.is_regen)
        self.badges["side"].set_on(t.is_sidestand)
        self.badges["alarm"].set_on(t.is_antitheft)
        st = t.state_name
        color = T.DANGER if st == "FAULT" else (T.OK if st == "RUN" else T.TEXT)
        self.state.setText(f"<span style='color:{color}'>{P.CONTROLLER_STATES_TR.get(st, st)}</span>"
                           f" <span style='color:{T.DIM}'>({st})</span>")
        for b, mask in self.lamps:
            b.set_on(bool(t.fault_code & mask))
        faults = [f for f in t.active_faults if f[1] != "E_BRAKE_ON"]
        if not faults:
            self.fault_list.setText("Arıza yok.")
            self.fault_strip.hide()
        else:
            self.fault_list.setText("<br>".join(
                f"<b style='color:{T.DANGER}'>{n}</b> — {d}<br><span style='color:{T.MUTED}'>Öneri: {oneri(b)}</span>"
                for b, n, d in faults))
            self.fault_strip.setText(f"Aktif arıza: {', '.join(d for _, _, d in faults)}")
            self.fault_strip.show()
        self.coef.setText(f"Sıcaklık katsayısı: {t.temp_coefficient}")
        self.fault_hex.setText(f"Arıza kodu: 0x{t.fault_code:08X}")
        for k in self.history:
            self.history[k].append(getattr(t, k))
        self.chart.push_multi({k: getattr(t, k) for k in self.history})
        if self.recording is not None:
            self.recording.append([time.strftime("%H:%M:%S") + f".{int(time.time() * 1000) % 1000:03d}"]
                                  + t.as_row())
            self.rec_info.setText(f"Kayıt: {len(self.recording)} satır")

    def _series_toggled(self, key: str, on: bool):
        if not on and not any(b.isChecked() for b in self.series_btns.values()):
            self.series_btns[key].setChecked(True)      # en az bir seri açık kalsın
            return
        self.chart.set_visible(key, on)

    def _pause_toggled(self, on: bool):
        self.chart.set_paused(on)
        self.btn_pause.setText("Devam et" if on else "Duraklat")

    def _toggle_record(self):
        if self.recording is None:
            self.recording = []
            self.btn_rec.setText("Kaydı durdur ve kaydet")
            self.rec_info.setText("Kayıt: 0 satır")
            return
        rows, self.recording = self.recording, None
        self.btn_rec.setText("Kaydı başlat")
        if not rows:
            self.rec_info.setText("Kayıt boş.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Telemetriyi kaydet",
                                              time.strftime("votol_telemetri_%Y%m%d_%H%M%S.csv"),
                                              "CSV (*.csv)")
        if path:
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(P.TELEMETRY_CSV_HEADER)
                w.writerows(rows)
            self.rec_info.setText(f"{len(rows)} satır kaydedildi: {path}")


# ===================================================================== portlar
class PortCard(Card):
    edited = pyqtSignal()

    def __init__(self, idx: int, parent=None):
        super().__init__(P.PORT_NAMES[idx], parent=parent)
        self.lay.setContentsMargins(16, 14, 16, 14)
        self.idx = idx
        self.dot = Dot(T.ACCENT, 7)
        self.dot.setVisible(False)
        self.head.addWidget(self.dot)
        self.combo = QComboBox()
        self.combo.setEditable(True)
        self.combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo.setMinimumContentsLength(12)
        self.combo.view().setMinimumWidth(420)
        for i, name in enumerate(P.PORT_FUNCTIONS):
            self.combo.addItem(name, i)
        comp = self.combo.completer()
        comp.setFilterMode(Qt.MatchFlag.MatchContains)
        comp.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.combo.currentIndexChanged.connect(self._func_changed)
        self.add(self.combo)
        row = QHBoxLayout()
        self.chk = {}
        for key, label, tip in [("io", "IO", "Çıkış olarak kullan"), ("sw", "SW", "Jog (basılı tut) buton"),
                                ("la", "LA", "Aktif seviyeyi ters çevir (negatif / pozitif kontrol)")]:
            b = QPushButton(label)
            b.setObjectName("chipSm")
            b.setCheckable(True)
            b.setToolTip(tip)
            b.toggled.connect(lambda *_: self._emit())
            self.chk[key] = b
            row.addWidget(b)
        row.addStretch(1)
        self.branch = Segmented([(0, "F"), (1, "U"), (2, "D")])
        self.branch.setToolTip("Fonksiyon kolu. Örnek: tek hat iletişimde F = hall sayısı, U = hız çıkışı.")
        self.branch.changed.connect(lambda *_: self._emit())
        row.addWidget(self.branch)
        self.add(row)
        self._loading = False
        self._branch_raw = None

    def _func_changed(self, *_):
        self.combo.lineEdit().setCursorPosition(0)
        self.combo.setToolTip(self.combo.currentText())
        self._emit()

    def _emit(self):
        if not self._loading:
            self.edited.emit()

    def get(self) -> dict:
        b = self.branch.value()
        if b is None:                       # F/U/D dışı ham değer (3): okunduğu gibi koru
            b = self._branch_raw
        func = self.combo.currentData()
        if func == UNSELECTED:
            func = None
        return {"func": func,
                "io": int(self.chk["io"].isChecked()), "sw": int(self.chk["sw"].isChecked()),
                "branch": b, "la": int(self.chk["la"].isChecked())}

    def set(self, d: dict):
        self._loading = True
        ph = self.combo.count() and self.combo.itemData(0) == UNSELECTED
        if d["func"] is None:
            if not ph:
                self.combo.insertItem(0, "Seçilmedi", UNSELECTED)
            self.combo.setCurrentIndex(0)
        else:
            if ph:
                self.combo.removeItem(0)
            self.combo.setCurrentIndex(d["func"] & 0x7F)
        self.combo.lineEdit().setCursorPosition(0)
        for k in ("io", "sw", "la"):
            self.chk[k].setChecked(bool(d[k]))
        # 3 değeri F/U/D'den hiçbiri değildir; orijinal yazılım da bu durumda hiçbir seçeneği
        # işaretlemez ve yazarken 3'ü korur. Burada da sessizce F'ye (0) çevrilmez.
        self._branch_raw = None if d["branch"] is None else d["branch"] & 3
        self.branch.set_value(self._branch_raw)
        self.branch.setToolTip("Fonksiyon kolu. Örnek: tek hat iletişimde F = hall sayısı, U = hız çıkışı."
                               + ("\nSürücüdeki değer 3: F/U/D dışı, okunduğu gibi korunuyor."
                                  if self._branch_raw == 3 else ""))
        self._loading = False


class PortsPage(QWidget):
    edited = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        inner = QWidget()
        inner.setObjectName("content")
        v = QVBoxLayout(inner)
        v.setContentsMargins(32, 26, 32, 32)
        v.setSpacing(18)
        v.addWidget(PageHeader("Portlar", "16 giriş/çıkış pininin fonksiyonları. Port ayarları ile diğer "
                                          "sayfalardaki seçimler birbiriyle uyumlu olmalıdır."))
        self.check_card = Card("Uyum kontrolü")
        self.check_text = QLabel()
        self.check_text.setWordWrap(True)
        self.check_card.add(self.check_text)
        v.addWidget(self.check_card)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.cards: List[PortCard] = []
        for i in range(16):
            c = PortCard(i)
            c.edited.connect(lambda: self.edited.emit("ports"))
            self.cards.append(c)
            grid.addWidget(c, i // 4, i % 4)
        v.addLayout(grid)
        v.addStretch(1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(scroll_wrap(inner))

    def load(self, p):
        for i, c in enumerate(self.cards):
            c.set(p.ports[i])

    def store(self, p):
        for i, c in enumerate(self.cards):
            p.ports[i] = c.get()

    def mark_dirty(self, base) -> int:
        n = 0
        for i, c in enumerate(self.cards):
            d = c.get() != base.ports[i]
            c.dot.setVisible(d)
            n += d
        return n

    def check(self, p: P.VotolParameters):
        if not p.loaded_from_device and not FieldRow.warn_enabled:
            self.check_text.setText("<span style='color:#8b93a1'>●</span> Sürücüden okununca port uyumu "
                                    "kontrol edilecek.")
            return
        funcs = {pt["func"] for pt in p.ports}

        def has(*names):
            idx = {i for i, n in enumerate(P._PORT_FUNCS_EN) if n in names}
            return bool(funcs & idx)
        issues = []
        if p.switch_3speed is True and not has("low_speed_switch", "high_speed_switch"):
            issues.append("Vites seçimi <b>anahtar</b> ama hiçbir pine low/high_speed_switch atanmamış.")
        if p.switch_3speed is False and not has("egear_butten", "egear_with_lamehome", "egear_add (+)",
                                           "two_egear", "four_egear"):
            issues.append("Vites seçimi <b>buton</b> ama hiçbir pine vites butonu (egear) atanmamış.")
        if p.speedometer_hall is True and not has("hall_smulat_output"):
            issues.append("Hız göstergesi <b>hall</b> ama hall_smulat_output pini yok.")
        if p.speedometer_hall is False and not has("single_wire_communication", "LY_single_wire_communication",
                                              "half_test_single_wire_communication"):
            issues.append("Hız göstergesi <b>tek hat</b> ama single_wire_communication pini yok.")
        if p.cruise_enable and not has("cruise_butten", "cruise_with_lamehome", "auto_cruise_enable",
                                       "cruise_with_reverse", "park_R_cruise_lamehome"):
            issues.append("Hız sabitleyici açık ama cruise pini yok.")
        if p.double_voltage and not has("voltage_select", "Vol_switch"):
            issues.append("Çift voltaj açık ama voltage_select pini yok.")
        if issues:
            self.check_text.setText("<br>".join(f"<span style='color:{T.WARN}'>•</span> {x}" for x in issues))
        else:
            self.check_text.setText(f"<span style='color:{T.OK}'>●</span> Port atamaları diğer ayarlarla uyumlu.")


# ===================================================================== gelişmiş
CAL_FIELDS = [
    Field("vol_cal", "Voltaj kalibrasyonu", "int", 0, 65535,
          what="Ekranda gösterilen voltajı gerçek voltaja eşitler.", advice="Normalde değiştirmeyin."),
    Field("cur_cal", "Akım kalibrasyonu", "int", 0, 65535,
          what="Ekranda gösterilen akımı gerçek akıma eşitler.", advice="Normalde değiştirmeyin."),
    Field("weak_flux", "Weak flux (D ekseni)", "int", 0, 255,
          what="D ekseni voltajı / Q ekseni akımı ayarı (sayfa 4 son bayt, SHOW paketinde de gider)."),
]


class AdvancedPage(QWidget):
    edited = pyqtSignal(str)
    revert_requested = pyqtSignal(str)
    command = pyqtSignal(str)
    calibrate = pyqtSignal()

    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.m = manager
        inner = QWidget()
        inner.setObjectName("content")
        v = QVBoxLayout(inner)
        v.setContentsMargins(32, 26, 32, 32)
        v.setSpacing(18)
        v.addWidget(PageHeader("Gelişmiş", "Uzaktan kumanda, kalibrasyon, sürücü komutları, CAN ve "
                                           "haberleşme izleyici."))
        cols = QHBoxLayout()
        cols.setSpacing(18)
        left, right = QVBoxLayout(), QVBoxLayout()
        left.setSpacing(18)
        right.setSpacing(18)
        cols.addLayout(left, 1)
        cols.addLayout(right, 1)
        v.addLayout(cols)

        # --- uzaktan kumanda
        rc = Card("Uzaktan kumanda", "Tezgâh testi: gaz, vites ve fren sinyallerini bilgisayardan verir. "
                                     "Teker havadayken kullanın.")
        r = QHBoxLayout()
        r.addWidget(QLabel("Uzaktan kontrol"))
        r.addStretch(1)
        self.rc_on = Toggle()
        self.rc_on.toggled.connect(self._rc_toggle)
        r.addWidget(self.rc_on)
        rc.add(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Gaz"))
        self.rc_slider = QSlider(Qt.Orientation.Horizontal)
        self.rc_slider.setRange(0, 550)
        self.rc_slider.valueChanged.connect(self._rc_update)
        r.addWidget(self.rc_slider, 1)
        self.rc_val = QLabel("0.00 V")
        self.rc_val.setFixedWidth(60)
        r.addWidget(self.rc_val)
        rc.add(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Vites"))
        r.addStretch(1)
        self.rc_gear = Segmented([(0, "L"), (1, "M"), (2, "H"), (3, "S")])
        self.rc_gear.set_value(0)
        self.rc_gear.changed.connect(self._rc_update)
        r.addWidget(self.rc_gear)
        rc.add(r)
        r = QHBoxLayout()
        self.rc_btn = {}
        for k, label in [("brake", "Fren"), ("reverse", "Geri"), ("lock", "Kilit")]:
            b = QPushButton(label)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.toggled.connect(self._rc_update)
            self.rc_btn[k] = b
            r.addWidget(b)
        r.addStretch(1)
        r.addWidget(QLabel("Anahtar"))
        self.rc_switch = Segmented([(0, "Kapalı"), (1, "1"), (2, "2")])
        self.rc_switch.set_value(0)
        self.rc_switch.changed.connect(self._rc_update)
        r.addWidget(self.rc_switch)
        rc.add(r)
        btn_zero = QPushButton("Gazı sıfırla")
        btn_zero.clicked.connect(lambda: self.rc_slider.setValue(0))
        rc.add(btn_zero)
        left.addWidget(rc)

        # --- kalibrasyon
        cal = Card("Kalibrasyon", "Değerler sürücüden okunur. 'Kalibrasyonu uygula' orijinal yazılımdaki "
                                  "gibi iki SHOW paketiyle gönderir; 'Sürücüye yaz' da sayfa 1'e kaydeder.")
        self.rows: Dict[str, FieldRow] = {}
        for f in CAL_FIELDS:
            row = FieldRow(f)
            row.edited.connect(self.edited.emit)
            row.revert_requested.connect(self.revert_requested.emit)
            self.rows[f.key] = row
            cal.add(row)
        b = QPushButton("Kalibrasyonu uygula")
        b.clicked.connect(self.calibrate.emit)
        cal.add(b)
        left.addWidget(cal)

        # --- komutlar
        cmd = Card("Sürücü komutları")
        for code, label, desc, danger in [
                ("RESET", "Sürücüyü yeniden başlat", "Arızaları temizlemek için sürücüyü yeniden başlatır.", False),
                ("CLEAR", "Arıza kayıtlarını temizle", "CLR DTC. CAN modunda CLERR, değilse CLESR gönderir.", False),
                ("RESTT", "Hata ayıklama hattını sıfırla", "Orijinaldeki 'reset usb' düğmesi.", False),
                ("RSFSE", "Fabrika ayarlarına dön", "Sürücü yapılandırmasını fabrika ayarına döndürür.", True)]:
            r = QHBoxLayout()
            col = QVBoxLayout()
            t = QLabel(label)
            d = QLabel(desc)
            d.setObjectName("dim")
            d.setWordWrap(True)
            col.addWidget(t)
            col.addWidget(d)
            r.addLayout(col, 1)
            bt = QPushButton("Gönder")
            if danger:
                bt.setObjectName("danger")
            bt.clicked.connect(lambda _=False, c=code: self.command.emit(c))
            r.addWidget(bt)
            cmd.add(r)
        right.addWidget(cmd)

        # --- CAN
        can = Card("CAN", "CAN'lı hata ayıklama kablosu (115200 baud) bağlanamıyorsa CAN modunu açın. "
                          "ID ve hız sürücüden okunur ve SHOW paketinde gönderilir.")
        r = QHBoxLayout()
        r.addWidget(QLabel("CAN modu"))
        r.addStretch(1)
        self.can_on = Toggle()
        self.can_on.toggled.connect(self._can_toggle)
        r.addWidget(self.can_on)
        can.add(r)
        self.can_info = QLabel("—")
        self.can_info.setObjectName("muted")
        can.add(self.can_info)
        right.addWidget(can)

        fw = Card("Firmware yükleme", "Orijinal yazılımdaki .bin firmware yükleme (BLOOD + XYModem) "
                                      "bilerek eklenmedi: yanlış bir aktarım sürücüyü kullanılamaz hale "
                                      "getirebilir ve gerçek cihazda test edilmeden güvenle yapılamaz. "
                                      "Firmware için üreticinin aracını kullanın.")
        right.addWidget(fw)
        right.addStretch(1)
        left.addStretch(1)

        # --- haberleşme izleyici
        mon = Card("Haberleşme izleyici", "Gönderilen (TX) ve alınan (RX) son 300 paket.")
        self.mon_pause = QPushButton("Duraklat")
        self.mon_pause.setCheckable(True)
        self.mon_show = QPushButton("SHOW/YB gizle")
        self.mon_show.setCheckable(True)
        self.mon_show.setChecked(True)
        mclear = QPushButton("Temizle")
        mcopy = QPushButton("Kopyala")
        for b in (self.mon_show, self.mon_pause, mcopy, mclear):
            mon.head.addWidget(b)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Zaman", "Yön", "Paket", "Anlamı"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 96)
        self.table.setColumnWidth(1, 50)
        self.table.setColumnWidth(3, 230)
        self.table.setMinimumHeight(260)
        mono = QFont("Menlo")
        mono.setStyleHint(QFont.StyleHint.Monospace)
        self.table.setFont(mono)
        mclear.clicked.connect(lambda: self.table.setRowCount(0))
        mcopy.clicked.connect(self._copy)
        mon.add(self.table)
        v.addWidget(mon)

        # --- arıza kodu referansı
        ref = Card("Arıza kodları", "Canlı verideki arıza bit maskesi ve sürücü LED yanıp sönme kodları.")
        t = QTableWidget(len(P.ERROR_CODES) + len(P.LED_BLINK_CODES), 3)
        t.setHorizontalHeaderLabels(["Kod", "Ad", "Açıklama"])
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        rowi = 0
        for bit, (n, d) in P.ERROR_CODES.items():
            for c, val in enumerate([f"0x{bit:08X}", n, d]):
                t.setItem(rowi, c, QTableWidgetItem(val))
            rowi += 1
        for code, d in P.LED_BLINK_CODES:
            for c, val in enumerate([f"LED {code}", "Yanıp sönme", d]):
                t.setItem(rowi, c, QTableWidgetItem(val))
            rowi += 1
        t.setColumnWidth(0, 120)
        t.setColumnWidth(1, 200)
        t.setMinimumHeight(320)
        ref.add(t)
        v.addWidget(ref)
        v.addStretch(1)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(scroll_wrap(inner))
        self._pending: List = []
        self._flush = QTimer(self)
        self._flush.timeout.connect(self._flush_frames)
        self._flush.start(200)

    # --- parametre bağlama
    def load(self, p):
        for k, row in self.rows.items():
            row.set(getattr(p, k))
        bauds = ["1M", "500k", "250k", "125k"]
        self.can_info.setText(f"Sürücüdeki ayar: ID {'ABCDEFGH'[p.can_id_idx]}, hız "
                              f"{bauds[p.can_baud_idx]}" + (", otomatik hız" if p.can_auto_baud else ""))
        self.rc_slider.setRange(0, 550)

    def store(self, p):
        for k, row in self.rows.items():
            setattr(p, k, row.get())

    def mark_dirty(self, base) -> int:
        n = 0
        for k, row in self.rows.items():
            d = row.get() != getattr(base, k)
            row.set_dirty(d)
            n += d
        return n

    # --- uzaktan kumanda
    def _rc_toggle(self, on):
        if on:
            r = QMessageBox.warning(self, "Uzaktan kumanda",
                                    "Motor bilgisayardan verilen gazla dönecek.\n"
                                    "Teker havada ve araç güvenli şekilde sabitlenmiş olmalı.\n\nDevam edilsin mi?",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if r != QMessageBox.StandardButton.Yes:
                self.rc_on.blockSignals(True)
                self.rc_on.setChecked(False)
                self.rc_on.blockSignals(False)
                return
            self.rc_slider.setValue(0)
        self.m.remote.enabled = on
        self._rc_update()

    def _rc_update(self, *_):
        rc = self.m.remote
        rc.throttle_volts = self.rc_slider.value() / 100.0
        self.rc_val.setText(f"{rc.throttle_volts:.2f} V")
        rc.gear = self.rc_gear.value() or 0
        rc.brake = self.rc_btn["brake"].isChecked()
        rc.reverse = self.rc_btn["reverse"].isChecked()
        rc.lock = self.rc_btn["lock"].isChecked()
        rc.switch_state = self.rc_switch.value() or 0

    def reset_remote(self):
        self.rc_on.blockSignals(True)
        self.rc_on.setChecked(False)
        self.rc_on.blockSignals(False)
        self.m.remote.enabled = False
        self.rc_slider.setValue(0)

    def _can_toggle(self, on):
        self.m.can_mode = on

    # --- izleyici
    def add_frame(self, direction: str, fr: bytes):
        if self.mon_pause.isChecked():
            return
        if self.mon_show.isChecked() and (fr[3:7] == b"SHOW" or fr[3:5] in (b"YB", b"E1", b"E2")):
            return
        self._pending.append((time.strftime("%H:%M:%S"), direction, fr))

    def _flush_frames(self):
        if not self._pending:
            return
        items, self._pending = self._pending[-300:], []
        for ts, d, fr in items:
            r = self.table.rowCount()
            self.table.insertRow(r)
            for c, val in enumerate([ts, d, fr.hex(" ").upper(), describe(fr)]):
                it = QTableWidgetItem(val)
                if c == 1:
                    it.setForeground(QColor(T.ACCENT if d == "TX" else T.WARN))
                self.table.setItem(r, c, it)
        while self.table.rowCount() > 300:
            self.table.removeRow(0)
        self.table.scrollToBottom()

    def _copy(self):
        lines = []
        for r in range(self.table.rowCount()):
            lines.append("\t".join(self.table.item(r, c).text() for c in range(4)))
        QGuiApplication.clipboard().setText("\n".join(lines))


def describe(fr: bytes) -> str:
    cmd = fr[3:8]
    if fr[3] in (ord("P"), ord("R")) and 1 <= fr[4] <= 7 and fr[3:5] != b"PN":
        return f"{'Yazma' if fr[3] == ord('P') else 'Okuma cevabı'}: sayfa {fr[4]}"
    if fr[3:5] == b"PN":
        return "Yazma onayı (PN)"
    if fr[3:7] == b"SHOW":
        return "Canlı veri sorgusu" + (" + uzaktan kumanda" if fr[12] == 0x55 else "")
    if fr[3:5] in (b"YB", b"E1", b"E2"):
        t = P.parse_telemetry(fr)
        return f"Canlı veri: {t.rpm} rpm, {t.voltage:.1f} V, {t.current:.1f} A"
    txt = cmd.rstrip(b"\0").decode("ascii", "replace")
    return P.COMMANDS.get(txt, txt)
