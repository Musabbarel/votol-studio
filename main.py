#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VotolStudio — VOTOL EM serisi motor sürücüsü programlama ve canlı veri aracı.
Orijinal EM_V60.exe (LD-EM-V3) protokolüyle birebir uyumlu, Linux / macOS / Windows.
"""

import os
import sys

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from PyQt6.QtCore import QObject, QSettings, Qt, QTimer, pyqtSignal  # noqa: E402
from PyQt6.QtGui import QAction, QKeySequence, QShortcut  # noqa: E402
from PyQt6.QtWidgets import (  # noqa: E402
    QApplication, QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QScrollArea, QPushButton, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from backend import protocol as P  # noqa: E402
from backend import userdata as U  # noqa: E402
from backend.serial_comm import SIMULATOR, VotolManager  # noqa: E402
from ui import theme as T  # noqa: E402
from ui.pages import AdvancedPage, BatteryPage, DashboardPage, PortsPage, SettingsPage, same  # noqa: E402
from ui.schema import ALL_FIELDS, ORIGINAL_HARD_LIMITS, PAGE_BATTERY, PAGE_CURRENT, PAGE_MOTOR  # noqa: E402
from ui.logviewer import LogViewerDialog  # noqa: E402
from ui.userdialogs import DiffDialog, ProfilesDialog  # noqa: E402
from ui.widgets import FieldRow, StatusPill, Toast  # noqa: E402

APP_VERSION = "3.2"

# Yazma onayında turuncu işaretlenen alanlar: motoru/bataryayı doğrudan etkileyen sınırlar
RISKY_FIELDS = {"phase_current", "max_bus_current", "start_phase_current", "limit_phase_current",
                "regenerative_current", "over_voltage", "under_voltage", "soft_under_voltage",
                *ORIGINAL_HARD_LIMITS}


class Bridge(QObject):
    """Arka plan iş parçacığından gelen olayları Qt ana iş parçacığına taşır."""
    telemetry = pyqtSignal(object)
    status = pyqtSignal(str, bool)
    log = pyqtSignal(str)
    frame = pyqtSignal(str, bytes)
    job_done = pyqtSignal(object, bool, str, object)


class ChangesDialog(QDialog):
    def __init__(self, changes, warn: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sürücüye yaz")
        self.resize(560, 460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        t = QLabel("Aşağıdaki değişiklikler sürücüye yazılacak")
        t.setObjectName("cardTitle")
        lay.addWidget(t)
        tb = QTextBrowser()
        def row(c):
            n, a, b = c[:3]
            risky = len(c) > 3 and c[3]
            col = T.WARN if risky else T.ACCENT
            mark = f" <span style='color:{T.WARN}'>⚠</span>" if risky else ""
            return (f"<tr><td style='padding:4px 14px 4px 0; white-space:nowrap'>{n}{mark}</td>"
                    f"<td style='color:{T.MUTED};padding:4px 10px'>{a}</td>"
                    f"<td style='padding:4px 10px'>→</td><td style='color:{col};padding:4px 0'>{b}</td></tr>")
        rows = "".join(row(c) for c in changes)
        if any(len(c) > 3 and c[3] for c in changes):
            rows += (f"<tr><td colspan='4' style='color:{T.WARN};padding-top:10px'>⚠ İşaretli alanlar motoru, "
                     "bataryayı ya da sürücünün kabul ettiği sınırları doğrudan etkiler; bir kez daha kontrol edin.</td></tr>")
        tb.setHtml(f"<table>{rows}</table>" if changes else
                   f"<p style='color:{T.MUTED}'>Değişiklik yok. Mevcut ayarlar aynen tekrar yazılacak.</p>")
        tb.setStyleSheet(f"background:{T.INPUT}; border:1px solid {T.BORDER}; border-radius:10px; padding:8px;")
        lay.addWidget(tb, 1)
        if warn:
            w = QLabel(warn)
            w.setWordWrap(True)
            w.setStyleSheet(f"color:{T.WARN}")
            lay.addWidget(w)
        note = QLabel("Yazma sırasında motor durmuş olmalı. Yazdıktan sonra kontağı kapatıp açın.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        lay.addWidget(note)
        bb = QDialogButtonBox()
        ok = bb.addButton("Yaz", QDialogButtonBox.ButtonRole.AcceptRole)
        ok.setObjectName("primary")
        bb.addButton("Vazgeç", QDialogButtonBox.ButtonRole.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


def fmt(v, key=None):
    if v is None:
        return "Seçilmedi"
    f = ALL_FIELDS.get(key)
    if f and f.kind in ("choice", "radio"):
        for val, lab in f.choices:
            if val == v:
                return lab
    if isinstance(v, bool):
        return "Açık" if v else "Kapalı"
    if isinstance(v, float):
        return f"{v:.{f.decimals if f else 2}f}"
    return str(v)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.m = VotolManager()
        self.baseline = P.VotolParameters()      # sürücüdeki (son okunan/yazılan) değerler
        self.settings = QSettings("VotolStudio", "VotolStudio")
        self.busy = False
        self.setWindowTitle("VotolStudio")
        self.setWindowIcon(T.app_icon())
        self.resize(1360, 880)
        self.setMinimumSize(1100, 720)

        self.bridge = Bridge()
        self.m.on_telemetry = self.bridge.telemetry.emit
        self.m.on_status = self.bridge.status.emit
        self.m.on_log = self.bridge.log.emit
        self.m.on_frame = self.bridge.frame.emit
        self.bridge.telemetry.connect(self._on_telemetry)
        self.bridge.status.connect(self._on_status)
        self.bridge.log.connect(self._on_log)
        self.bridge.frame.connect(lambda d, f: self.p_adv.add_frame(d, f))
        self.bridge.job_done.connect(lambda cb, ok, msg, data: cb(ok, msg, data))

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self._build_sidebar())
        right = QVBoxLayout()
        right.setSpacing(0)
        right.addWidget(self._build_topbar())
        self.stack = QStackedWidget()
        right.addWidget(self.stack, 1)
        right.addWidget(self._build_bottombar())
        h.addLayout(right, 1)

        self.p_dash = DashboardPage()
        self.p_bat = BatteryPage(PAGE_BATTERY)
        self.p_cur = SettingsPage("Akım ve vites", "Akım sınırları, akı zayıflatma, 3 vites ve hız sınırı.",
                                  PAGE_CURRENT)
        self.p_mot = SettingsPage("Motor", "Motor tanımı, yön, çıkışlar ve sıcaklık koruması.", PAGE_MOTOR)
        self.p_ports = PortsPage()
        self.p_adv = AdvancedPage(self.m)
        self.param_pages = [self.p_bat, self.p_cur, self.p_mot, self.p_ports, self.p_adv]
        for pg in (self.p_dash, *self.param_pages[:-1], self.p_adv):
            self.stack.addWidget(pg)
        for pg in self.param_pages:
            pg.edited.connect(self._on_edit)
            if hasattr(pg, "revert_requested"):
                pg.revert_requested.connect(self._revert_field)
        self.p_adv.command.connect(self._command)
        self.p_dash.connect_requested.connect(self._toggle_connect)
        self.p_adv.calibrate.connect(self._calibrate)

        self.toast = Toast(self)
        self._load_ui(self.baseline)
        self._refresh_ports()
        self._update_actions()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(500)

        for seq, fn in [("Ctrl+R", self._read), ("Ctrl+Shift+W", self._write),
                        ("Ctrl+O", self._import_ini), ("Ctrl+S", self._export_ini),
                        ("Ctrl+F", lambda: (self.search.setFocus(), self.search.selectAll()))]:
            QShortcut(QKeySequence(seq), self, activated=fn)
        last = self.settings.value("nav", 0, int)
        self.nav_group.button(last if 0 <= last < 6 else 0).click()

    # ------------------------------------------------------------------ yerleşim
    def _build_sidebar(self):
        sb = QWidget()
        sb.setObjectName("sidebar")
        sb.setFixedWidth(232)
        v = QVBoxLayout(sb)
        v.setContentsMargins(14, 20, 14, 16)
        v.setSpacing(4)
        brand = QHBoxLayout()
        brand.setContentsMargins(10, 0, 0, 18)
        logo = QLabel()
        logo.setPixmap(T.logo_pixmap(26))
        brand.addWidget(logo)
        name = QLabel("VotolStudio")
        name.setObjectName("brand")
        brand.addWidget(name)
        brand.addStretch(1)
        v.addLayout(brand)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("Ayar ara  (Ctrl+F)")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._search_changed)
        self.search.returnPressed.connect(self._search_next)
        v.addWidget(self.search)
        self.search_info = QLabel("")
        self.search_info.setObjectName("dim")
        self.search_info.setWordWrap(True)
        v.addWidget(self.search_info)
        self._hits, self._hit_i = [], -1
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_badges = []
        for i, (icon, label) in enumerate([("gauge", "Gösterge"), ("battery", "Batarya ve gaz"),
                                           ("current", "Akım ve vites"), ("motor", "Motor"),
                                           ("ports", "Portlar"), ("advanced", "Gelişmiş")]):
            b = QPushButton("  " + label)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setIcon(T.nav_icon(icon))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            bl = QHBoxLayout(b)
            bl.setContentsMargins(0, 0, 10, 0)
            bl.addStretch(1)
            badge = QLabel("")
            badge.setObjectName("navBadge")
            badge.setToolTip("Bu sayfada sürücüye yazılmamış değişiklik sayısı")
            badge.setVisible(False)
            badge.setFixedHeight(18)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            bl.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
            self.nav_badges.append(badge)
            self.nav_group.addButton(b, i)
            v.addWidget(b)
        self.nav_group.idClicked.connect(self._nav)
        v.addStretch(1)
        self.model_lbl = QLabel("")
        self.model_lbl.setObjectName("muted")
        self.model_lbl.setWordWrap(True)
        v.addWidget(self.model_lbl)
        ver = QLabel(f"v{APP_VERSION} · EM_V60 protokolü")
        ver.setObjectName("dim")
        v.addWidget(ver)
        return sb

    def _build_topbar(self):
        tb = QWidget()
        tb.setObjectName("topbar")
        h = QHBoxLayout(tb)
        h.setContentsMargins(24, 14, 24, 14)
        h.setSpacing(10)
        self.cmb_port = QComboBox()
        self.cmb_port.setMinimumWidth(250)
        h.addWidget(self.cmb_port)
        self.btn_refresh = QPushButton()
        self.btn_refresh.setIcon(T.icon("refresh"))
        self.btn_refresh.setToolTip("Seri portları yeniden tara")
        self.btn_refresh.clicked.connect(self._refresh_ports)
        h.addWidget(self.btn_refresh)
        self.cmb_baud = QComboBox()
        for b in P.BAUD_RATES:
            extra = {9600: "  (CAN'sız kablo)", 115200: "  (CAN'lı kablo)"}.get(b, "")
            self.cmb_baud.addItem(f"{b}{extra}", b)
        self.cmb_baud.setCurrentIndex(self.cmb_baud.findData(self.settings.value("baud", 9600, int)))
        h.addWidget(self.cmb_baud)
        self.btn_connect = QPushButton("Bağlan")
        self.btn_connect.setObjectName("primary")
        self.btn_connect.setIcon(T.icon("plug", T.ACCENT_TEXT))
        self.btn_connect.clicked.connect(self._toggle_connect)
        h.addWidget(self.btn_connect)
        self.pill = StatusPill()
        h.addWidget(self.pill)
        h.addStretch(1)
        self.btn_read = QPushButton("Sürücüden oku")
        self.btn_read.setIcon(T.icon("download"))
        self.btn_read.setToolTip("Tüm parametreleri sürücüden okur (Ctrl+R)")
        self.btn_read.clicked.connect(self._read)
        self.btn_open = QPushButton("Aç")
        self.btn_open.setIcon(T.icon("open"))
        self.btn_open.setToolTip(".ini ayar dosyası aç (orijinal EM_V60 ile uyumlu, Ctrl+O)")
        self.btn_open.clicked.connect(self._import_ini)
        self.btn_save = QPushButton("Kaydet")
        self.btn_save.setIcon(T.icon("save"))
        self.btn_save.setToolTip("Ayarları .ini olarak kaydet (orijinal EM_V60 ile uyumlu, Ctrl+S)")
        self.btn_save.clicked.connect(self._export_ini)
        self.btn_tools = QPushButton("Araçlar")
        self.btn_tools.setIcon(T.icon("advanced"))
        self.tools_menu = QMenu(self)
        self.act_undo_write = self.tools_menu.addAction("Son yazmadan önceki ayarları yükle", self._load_latest_backup)
        self.tools_menu.addAction("Yedekten yükle…", self._load_backup_file)
        self.tools_menu.addSeparator()
        self.tools_menu.addAction("Ayar profilleri…", self._open_profiles)
        self.act_compare = self.tools_menu.addAction("Dosyayla karşılaştır…", self._compare_file)
        self.tools_menu.addSeparator()
        self.tools_menu.addAction("Kayıt görüntüleyici…", lambda: LogViewerDialog(self).exec())
        self.tools_menu.addAction("Sürüş modu", lambda: self.p_dash.open_drive_mode())
        self.btn_tools.setMenu(self.tools_menu)
        for b in (self.btn_read, self.btn_open, self.btn_save, self.btn_tools):
            h.addWidget(b)
        return tb

    def _build_bottombar(self):
        bb = QWidget()
        bb.setObjectName("bottombar")
        h = QHBoxLayout(bb)
        h.setContentsMargins(24, 10, 24, 10)
        h.setSpacing(12)
        self.dirty_lbl = QLabel("")
        self.dirty_lbl.setObjectName("dirtyText")
        h.addWidget(self.dirty_lbl)
        self.btn_revert = QPushButton("Geri al")
        self.btn_revert.setIcon(T.icon("undo"))
        self.btn_revert.setObjectName("ghost")
        self.btn_revert.clicked.connect(self._revert)
        h.addWidget(self.btn_revert)
        self.log_lbl = QLabel("")
        self.log_lbl.setObjectName("muted")
        h.addWidget(self.log_lbl, 1)
        self.stats_lbl = QLabel("")
        self.stats_lbl.setObjectName("dim")
        h.addWidget(self.stats_lbl)
        self.btn_write = QPushButton("Sürücüye yaz")
        self.btn_write.setObjectName("primary")
        self.btn_write.setIcon(T.icon("upload", T.ACCENT_TEXT))
        self.btn_write.setToolTip("Değişiklikleri sürücüye yazar (Ctrl+Shift+W)")
        self.btn_write.clicked.connect(self._write)
        h.addWidget(self.btn_write)
        return bb

    # ------------------------------------------------------------------ model <-> arayüz
    def _load_ui(self, p: P.VotolParameters, has_data: bool = None):
        # turuncu "önerilen aralık dışında" uyarısı yalnızca sürücüden/dosyadan veri gelince
        if has_data is None:
            has_data = p.loaded_from_device
        FieldRow.warn_enabled = bool(has_data)
        for pg in self.param_pages:
            pg.load(p)
        self.p_dash.set_limits(p)
        self._on_edit()

    def _collect(self) -> P.VotolParameters:
        p = self.baseline.copy()
        for pg in self.param_pages:
            pg.store(p)
        return p

    def _on_edit(self, *_):
        counts = [pg.mark_dirty(self.baseline) for pg in self.param_pages]
        for i, c in enumerate(counts):          # param_pages[i] -> menü düğmesi i + 1
            badge = self.nav_badges[i + 1]
            badge.setText(str(c))
            badge.setVisible(c > 0)
        n = sum(counts)
        self.dirty = n
        self.dirty_lbl.setText(f"{n} değişiklik sürücüye yazılmadı" if n else "")
        self.btn_revert.setVisible(n > 0)
        self.p_ports.check(self._collect())
        self.p_bat._sync_bar()
        self._update_actions()

    def _changes(self, new: P.VotolParameters):
        out = []
        for k, f in ALL_FIELDS.items():
            a, b = getattr(self.baseline, k), getattr(new, k)
            if not same(a, b, f):
                out.append((f.label, FieldRow.format_value(f, a), FieldRow.format_value(f, b), k in RISKY_FIELDS))
        for k in ("vol_cal", "cur_cal", "weak_flux"):
            if getattr(self.baseline, k) != getattr(new, k):
                out.append((k, getattr(self.baseline, k), getattr(new, k)))
        for i in range(16):
            if self.baseline.ports[i] != new.ports[i]:
                a, b = self.baseline.ports[i], new.ports[i]
                def fn(x):
                    return "Seçilmedi" if x is None else P.PORT_FUNCTIONS[x].split(" —")[0]
                br = b["branch"]
                brs = "?" if br is None else (P.PORT_BRANCHES[br] if br < 3 else str(br))
                out.append((f"Port {P.PORT_NAMES[i]}", fn(a["func"]),
                            fn(b["func"])
                            + f" [{'IO ' if b['io'] else ''}{'SW ' if b['sw'] else ''}{'LA ' if b['la'] else ''}"
                            f"{brs}]"))
        return out

    def _out_of_range(self):
        """Önerilen aralık dışındaki alanlar: [(etiket, değer metni, önerilen aralık)]."""
        out = []
        for pg in self.param_pages:
            for row in getattr(pg, "rows", {}).values():
                if row.out_of_range():
                    out.append((row.f.label, fmt(row.get(), row.f.key), row.range_text()))
        return out

    # ------------------------------------------------------------------ yedek / profil
    def _load_params_as_edits(self, p: P.VotolParameters, msg: str):
        """Değerleri alanlara yükler; sürücüye yazmaz. Kullanıcı 'Sürücüye yaz' ile onaylar."""
        self._load_ui(p, has_data=True)
        self.toast.show_msg(msg + " Değişiklikler sürücüye henüz yazılmadı.", "ok", 7000)

    def _load_backup_path(self, path: str):
        try:
            p = U.read_ini_into(path, self.baseline)
        except Exception as e:
            QMessageBox.critical(self, "Yedek açılamadı", str(e))
            return
        self._load_params_as_edits(p, f"Yedek yüklendi: {os.path.basename(path)}.")

    def _load_latest_backup(self):
        path = U.latest_backup()
        if not path:
            QMessageBox.information(self, "Yedek yok",
                                    "Henüz yedek yok. Her yazmadan önce sürücünün ayarları otomatik yedeklenir.")
            return
        self._load_backup_path(path)

    def _load_backup_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Yedekten yükle", U.backup_dir(),
                                              "VOTOL ayar dosyası (*.ini)")
        if path:
            self._load_backup_path(path)

    def _open_profiles(self):
        def apply_path(path):
            try:
                p = U.read_ini_into(path, self.baseline)
            except Exception as e:
                QMessageBox.critical(self, "Profil açılamadı", str(e))
                return
            self._load_params_as_edits(p, f"Profil uygulandı: {os.path.basename(path)[:-4]}.")
        ProfilesDialog(self._collect, apply_path, self).exec()

    def _compare_file(self):
        if not self.baseline.loaded_from_device:
            QMessageBox.information(self, "Önce okuyun",
                                    "Karşılaştırma sürücüdeki değerlerle yapılır. Önce 'Sürücüden oku' ile okuyun.")
            return
        path, _ = QFileDialog.getOpenFileName(self, "Karşılaştırılacak dosya", self.settings.value("dir", ""),
                                              "VOTOL ayar dosyası (*.ini);;Tüm dosyalar (*)")
        if not path:
            return
        try:
            fp = U.read_ini_into(path, self.baseline)
        except Exception as e:
            QMessageBox.critical(self, "Dosya açılamadı", str(e))
            return
        DiffDialog(self.baseline, self._collect(), fp, os.path.basename(path),
                   self._load_params_as_edits, self).exec()

    # ------------------------------------------------------------------ arama
    @staticmethod
    def _norm(t: str) -> str:
        t = (t or "").replace("I", "ı").replace("İ", "i").casefold()
        return t.translate(str.maketrans("ışçğöüâîû", "iscgouaiu"))

    def _search_changed(self, text: str):
        q = self._norm(text.strip())
        self._hits, self._hit_i = [], -1
        if len(q) < 2:
            self.search_info.setText("")
            return
        for pi, pg in enumerate(self.param_pages):
            for k, row in getattr(pg, "rows", {}).items():
                f = row.f
                hay = self._norm(" ".join(str(x) for x in (f.label, f.what, f.why, f.advice, f.unit) if x))
                if q in hay:
                    # etikette geçen sonuçlar önce
                    self._hits.append((0 if q in self._norm(f.label) else 1, pi, row))
        self._hits.sort(key=lambda h: h[0])
        self._hits = [(pi, row) for _, pi, row in self._hits]
        if not self._hits:
            self.search_info.setText("Bulunamadı")
            return
        self._search_next()

    def _search_next(self):
        if not self._hits:
            return
        self._hit_i = (self._hit_i + 1) % len(self._hits)
        pi, row = self._hits[self._hit_i]
        self.nav_group.button(pi + 1).click()
        w = row.parentWidget()
        while w is not None and not isinstance(w, QScrollArea):
            w = w.parentWidget()
        if w is not None:
            w.ensureWidgetVisible(row, 0, 80)
        row.flash()
        n = len(self._hits)
        self.search_info.setText(f"{self._hit_i + 1}/{n} · {row.f.label}")
        self.search_info.setToolTip("Sonraki sonuç için Enter" if n > 1 else "")

    def _revert_field(self, key: str):
        """Tek alanı yüklü (sürücüden okunan / dosyadan açılan) değere döndürür."""
        for pg in self.param_pages:
            rows = getattr(pg, "rows", {})
            if key in rows:
                rows[key].set(getattr(self.baseline, key))
                break
        self._on_edit()

    def _revert(self):
        self._load_ui(self.baseline, has_data=FieldRow.warn_enabled)
        self.toast.show_msg("Değişiklikler geri alındı.", "info")

    # ------------------------------------------------------------------ gezinme
    def _nav(self, i):
        self.stack.setCurrentIndex(i)
        self.settings.setValue("nav", i)

    # ------------------------------------------------------------------ bağlantı
    def _refresh_ports(self):
        cur = self.cmb_port.currentData() or self.settings.value("port", "")
        self.cmb_port.clear()
        for p in VotolManager.list_ports():
            self.cmb_port.addItem(p["description"], p["device"])
        i = self.cmb_port.findData(cur)
        if i < 0 and self.cmb_port.count() > 1:
            i = 1
        self.cmb_port.setCurrentIndex(max(0, i))

    def _toggle_connect(self):
        if self.m.is_connected:
            self.p_adv.reset_remote()
            self.m.disconnect()
            return
        port = self.cmb_port.currentData()
        baud = self.cmb_baud.currentData()
        try:
            self.m.connect(port, baud)
        except ConnectionError as e:
            QMessageBox.critical(self, "Bağlantı hatası", str(e))
            return
        self.settings.setValue("port", port)
        self.settings.setValue("baud", baud)
        self.p_dash.reset_stats()            # yeni bağlantı = yeni oturum
        self._read(auto=True)

    def _on_status(self, text, connected):
        self.btn_connect.setText("Bağlantıyı kes" if connected else "Bağlan")
        self.btn_connect.setObjectName("" if connected else "primary")
        self.btn_connect.setIcon(T.icon("plug", T.TEXT if connected else T.ACCENT_TEXT))
        self.btn_connect.style().unpolish(self.btn_connect)
        self.btn_connect.style().polish(self.btn_connect)
        self.cmb_port.setEnabled(not connected)
        self.cmb_baud.setEnabled(not connected)
        self.btn_refresh.setEnabled(not connected)
        if not connected:
            self.p_dash.reset()
            self.p_adv.reset_remote()
            if text == "Bağlantı koptu":
                self.toast.show_msg("Seri bağlantı koptu. Kabloyu kontrol edin.", "error", 7000)
        self._tick()
        self._update_actions()

    def _on_log(self, msg):
        self.log_lbl.setText(msg)

    def _tick(self):
        m = self.m
        if not m.is_connected:
            self.pill.set_state("Bağlantı yok", T.DIM)
        elif m.link_alive:
            name = m.parameters.model_name if m.parameters.loaded_from_device else "sürücü"
            sim = " · sanal" if m.is_simulator else ""
            self.pill.set_state(f"Bağlı · {name}{sim}", T.OK)
        else:
            self.pill.set_state("Port açık · cevap yok", T.WARN)
        self.p_dash.set_link(m.link_alive, m.is_connected)
        self.stats_lbl.setText(f"TX {m.tx_count}  ·  RX {m.rx_count}  ·  Hata {m.error_count}")
        p = self.baseline
        bv = p.battery_voltage_idx
        self.model_lbl.setText(f"{p.model_name} · {P.BATTERY_VOLTAGES[bv] if bv is not None and 0 <= bv < 5 else '?'}"
                               f"\nSW {p.sw_version:.2f} · HW {p.hw_version:.2f}" if p.loaded_from_device else "")

    def _update_actions(self):
        c = self.m.is_connected and not self.busy
        self.btn_read.setEnabled(c)
        self.btn_write.setEnabled(c)
        self.btn_connect.setEnabled(not self.busy)

    def _on_telemetry(self, t):
        self.p_dash.update_telemetry(t)

    # ------------------------------------------------------------------ işler
    def _run(self, starter, done, busy_text):
        self.busy = True
        self._update_actions()
        self.log_lbl.setText(busy_text)
        QApplication.setOverrideCursor(Qt.CursorShape.BusyCursor)

        def finished(ok, msg, data):
            QApplication.restoreOverrideCursor()
            self.busy = False
            self._update_actions()
            done(ok, msg, data)
        starter(lambda ok, msg, data: self.bridge.job_done.emit(finished, ok, msg, data))

    def _read(self, auto=False):
        if not self.m.is_connected or self.busy:
            return
        if not auto and getattr(self, "dirty", 0):
            r = QMessageBox.question(self, "Sürücüden oku",
                                     "Yazılmamış değişiklikler var. Sürücüden okumak bunların üzerine yazacak.\n"
                                     "Devam edilsin mi?")
            if r != QMessageBox.StandardButton.Yes:
                return

        def done(ok, msg, p):
            if ok:
                self.baseline = p.copy()
                self._load_ui(p)
                oor = self._out_of_range()
                if oor:
                    names = ", ".join(f"{a} = {b}" for a, b, _ in oor[:4]) + (" …" if len(oor) > 4 else "")
                    self.toast.show_msg(f"{msg} {len(oor)} alan önerilen aralığın dışında (turuncu): {names}",
                                        "warn", 10000)
                else:
                    self.toast.show_msg(msg, "ok")
            else:
                self.toast.show_msg(msg, "error", 8000)
        self._run(self.m.read_parameters, done, "Parametreler okunuyor…")

    def _write(self):
        if not self.m.is_connected or self.busy:
            return
        if not self.baseline.loaded_from_device:
            QMessageBox.warning(self, "Önce okuyun",
                                "Yazmadan önce parametreleri sürücüden okuyun.\n\n"
                                "Sürücüdeki kalibrasyon ve bilinmeyen ayar baytları ancak okunduktan sonra "
                                "korunabilir. Bir .ini dosyası yazmak istiyorsanız önce okuyun, sonra dosyayı açın.")
            return
        p = self._collect()
        hard = []
        for k, (lo, hi) in ORIGINAL_HARD_LIMITS.items():
            v, b = getattr(p, k), getattr(self.baseline, k)
            if v is not None and not same(v, b, ALL_FIELDS.get(k)) and not (lo - 1e-9 <= v <= hi + 1e-9):
                hard.append(f"{ALL_FIELDS[k].label}: {fmt(v, k)} (izin verilen {fmt(lo, k)} – {fmt(hi, k)})")
        if hard:
            QMessageBox.warning(self, "Yazılamaz",
                                "Şu alanlar izin verilen aralığın dışında değiştirildi:\n\n" + "\n".join(hard)
                                + "\n\nOrijinal EM_V60 yazılımı da bu değerlerle yazmayı reddeder. "
                                  "Değeri düzeltip tekrar deneyin.")
            return
        warn = []
        vals = [p.throttle_low_protect, p.throttle_start_voltage, p.throttle_end_voltage, p.throttle_high_protect]
        if vals != sorted(vals):
            warn.append("Gaz kolu voltaj sıralaması hatalı.")
        if p.soft_under_voltage <= p.under_voltage:
            warn.append("Yumuşak düşük voltaj, düşük voltajdan büyük olmalı.")
        if p.start_phase_current > p.phase_current:
            warn.append("Kalkış faz akımı, faz akımı sınırından büyük.")
        oor = self._out_of_range()
        if oor:
            warn.append("Önerilen aralığın dışındaki alanlar: "
                        + "; ".join(f"{a} = {b} (önerilen {c})" for a, b, c in oor) + ".")
        dlg = ChangesDialog(self._changes(p), " ".join(warn), self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._last_backup = U.save_backup(self.baseline)
        except OSError as e:
            r = QMessageBox.question(self, "Yedek alınamadı",
                                     f"Sürücünün mevcut ayarları yedeklenemedi:\n{e}\n\nYine de yazılsın mı?",
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if r != QMessageBox.StandardButton.Yes:
                return

        def done(ok, msg, newp):
            if ok:
                self.baseline = newp.copy()
                self._load_ui(newp)
                self.toast.show_msg(msg + " Değişikliklerin etkin olması için kontağı kapatıp açın.", "ok", 7000)
            else:
                self.toast.show_msg(msg, "error", 9000)
        self._run(lambda cb: self.m.write_parameters(p, cb), done, "Sürücüye yazılıyor…")

    def _command(self, code):
        if code == "RSFSE":
            r = QMessageBox.warning(self, "Fabrika ayarları",
                                    "Sürücü yapılandırması fabrika ayarlarına döndürülecek.\n"
                                    "Bu işlem geri alınamaz. Devam edilsin mi?",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if r != QMessageBox.StandardButton.Yes:
                return
        if code == "CLEAR":
            code = "CLERR" if self.m.can_mode else "CLESR"

        def done(ok, msg, _):
            self.toast.show_msg(msg, "ok" if ok else "error")
            if ok and code == "RSFSE":
                QTimer.singleShot(800, lambda: self._read(auto=True))
        self._run(lambda cb: self.m.send_command(code, cb), done, f"{code} gönderiliyor…")

    def _calibrate(self):
        p = self._collect()

        def done(ok, msg, _):
            self.toast.show_msg(msg, "ok" if ok else "error")
        self._run(lambda cb: self.m.write_calibration(p.vol_cal, p.cur_cal, cb), done, "Kalibrasyon…")

    # ------------------------------------------------------------------ .ini
    def _import_ini(self):
        path, _ = QFileDialog.getOpenFileName(self, "Ayar dosyası aç", self.settings.value("dir", ""),
                                              "VOTOL ayar dosyası (*.ini);;Tüm dosyalar (*)")
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as fh:
                txt = fh.read()
            p = self._collect()
            P.import_ini(txt, p, keep_calibration=self.baseline.loaded_from_device)
        except Exception as e:
            QMessageBox.critical(self, "Dosya açılamadı", str(e))
            return
        self.settings.setValue("dir", os.path.dirname(path))
        self._load_ui(p, has_data=True)
        extra = " Sürücünün kendi kalibrasyon değerleri korundu." if self.baseline.loaded_from_device else ""
        self.toast.show_msg(f"{os.path.basename(path)} yüklendi. Değişiklikler sürücüye henüz yazılmadı.{extra}",
                            "ok", 7000)

    def _export_ini(self):
        p = self._collect()
        if p.unselected() and not self.baseline.loaded_from_device:
            r = QMessageBox.question(self, "Ayarları kaydet",
                                     "Sürücüden okunmadı; bazı alanlar \"Seçilmedi\" ve sayısal alanlar 0.\n"
                                     "Dosya bu haliyle (seçilmeyenler 0 olarak) kaydedilecek. Devam edilsin mi?")
            if r != QMessageBox.StandardButton.Yes:
                return
        bv = p.battery_voltage_idx
        name = f"Votol_{p.model_name}_{P.BATTERY_VOLTAGES[bv] if bv is not None and 0 <= bv < 5 else ''}.ini"
        path, _ = QFileDialog.getSaveFileName(self, "Ayarları kaydet",
                                              os.path.join(self.settings.value("dir", ""), name),
                                              "VOTOL ayar dosyası (*.ini)")
        if not path:
            return
        if not path.lower().endswith(".ini"):
            path += ".ini"
        try:
            with open(path, "w", encoding="ascii", newline="") as fh:
                fh.write(P.export_ini(p))
        except Exception as e:
            QMessageBox.critical(self, "Kaydedilemedi", str(e))
            return
        self.settings.setValue("dir", os.path.dirname(path))
        self.toast.show_msg(f"Kaydedildi: {os.path.basename(path)} (orijinal EM_V60 ile açılabilir)", "ok")

    # ------------------------------------------------------------------ kapanış
    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast.isVisible():
            self.toast.move(self.width() - self.toast.width() - 24, self.height() - self.toast.height() - 64)

    def closeEvent(self, e):
        if getattr(self, "dirty", 0) and self.baseline.loaded_from_device:
            r = QMessageBox.question(self, "Çıkış", "Sürücüye yazılmamış değişiklikler var. Yine de çıkılsın mı?")
            if r != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
        self.m.disconnect()
        e.accept()


def main():
    if "--self-test" in sys.argv:
        import selftest
        sys.exit(selftest.run())
    if sys.platform.startswith("linux") and "QT_QPA_PLATFORM" not in os.environ and not os.environ.get("DISPLAY") \
            and not os.environ.get("WAYLAND_DISPLAY"):
        print("Grafik ortam bulunamadı (DISPLAY yok).")
    app = QApplication(sys.argv)
    app.setApplicationName("VotolStudio")
    app.setStyle("Fusion")
    app.setStyleSheet(T.QSS)
    app.setWindowIcon(T.app_icon())
    w = MainWindow()
    w.show()
    if "--simulator" in sys.argv:
        w.cmb_port.setCurrentIndex(w.cmb_port.findData(SIMULATOR))
        w._toggle_connect()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
