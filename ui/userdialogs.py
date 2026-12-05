"""Profiller ve 'Dosyayla karşılaştır' pencereleri.

İkisi de sürücüye yazmaz: seçilen değerler yalnızca arayüz alanlarına yüklenir ve değişmiş
işaretlenir; sürücüye yazmak her zaman ana penceredeki onaylı 'Sürücüye yaz' yolundan geçer.
"""
from __future__ import annotations

from typing import Callable, List, Optional, Tuple

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QListWidget,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from backend import protocol as P
from backend import userdata as U
from ui import theme as T
from ui.schema import ALL_FIELDS
from ui.widgets import FieldRow


# ===================================================================== fark hesabı (Qt'siz)
def _same(a, b, decimals: Optional[int]) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        if a is None or b is None:
            return a is b
        return abs(float(a) - float(b)) < 0.5 * 10 ** -(decimals if decimals is not None else 2) + 1e-9
    return a == b


def _port_text(pt) -> str:
    if pt is None or pt.get("func") is None:
        return "Seçilmedi"
    name = P.PORT_FUNCTIONS[pt["func"]].split(" —")[0]
    extra = [f"{k}={pt[k]}" for k in ("io", "sw", "branch", "la") if pt.get(k)]
    return name + (f" ({', '.join(extra)})" if extra else "")


def diff_params(a: P.VotolParameters, b: P.VotolParameters) -> List[Tuple[str, str, str, str]]:
    """a (sürücü) ile b (dosya) arasındaki farklar: (anahtar, etiket, a metni, b metni).

    Anahtar ya bir şema alanıdır ya da 'port:<i>'. Kalibrasyon baytları karşılaştırılmaz.
    """
    out = []
    for k, f in ALL_FIELDS.items():
        va, vb = getattr(a, k, None), getattr(b, k, None)
        if not _same(va, vb, f.decimals if f.kind == "float" else None):
            out.append((k, f.label, FieldRow.format_value(f, va), FieldRow.format_value(f, vb)))
    for i in range(len(P.PORT_NAMES)):
        if a.ports[i] != b.ports[i]:
            out.append((f"port:{i}", f"Port {P.PORT_NAMES[i]}", _port_text(a.ports[i]), _port_text(b.ports[i])))
    return out


def apply_keys(target: P.VotolParameters, source: P.VotolParameters, keys) -> P.VotolParameters:
    """target'ın kopyasına source'taki seçili anahtarları aktarır."""
    out = target.copy()
    for k in keys:
        if k.startswith("port:"):
            i = int(k.split(":", 1)[1])
            out.ports[i] = dict(source.ports[i]) if source.ports[i] is not None else None
        else:
            setattr(out, k, getattr(source, k))
    return out


# ===================================================================== pencereler
class DiffDialog(QDialog):
    """Sürücüdeki değerler ile bir .ini dosyasını yan yana gösterir."""

    def __init__(self, device: P.VotolParameters, current: P.VotolParameters, file_params: P.VotolParameters,
                 file_name: str, apply: Callable[[P.VotolParameters, str], None], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Dosyayla karşılaştır")
        self.resize(760, 560)
        self.current, self.file_params, self.apply, self.file_name = current, file_params, apply, file_name
        self.rows = diff_params(device, file_params)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        t = QLabel(f"Sürücü ile {file_name}")
        t.setObjectName("cardTitle")
        lay.addWidget(t)
        sub = QLabel(f"{len(self.rows)} alan farklı. Uygulamak istediklerinizi seçin; seçilenler alanlara "
                     "yüklenir, sürücüye ancak 'Sürücüye yaz' ile yazılır." if self.rows else
                     "Fark yok: dosyadaki ayarlar sürücüdekiyle aynı.")
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        self.table = QTableWidget(len(self.rows), 3)
        self.table.setHorizontalHeaderLabels(["Alan", "Sürücüde", "Dosyada"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        for r, (key, label, a, b) in enumerate(self.rows):
            it = QTableWidgetItem(label)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            it.setData(Qt.ItemDataRole.UserRole, key)
            self.table.setItem(r, 0, it)
            self.table.setItem(r, 1, QTableWidgetItem(a))
            ib = QTableWidgetItem(b)
            ib.setForeground(QColor(T.ACCENT))
            self.table.setItem(r, 2, ib)
        lay.addWidget(self.table, 1)

        h = QHBoxLayout()
        b_all = QPushButton("Tümünü seç")
        b_all.clicked.connect(lambda: self._check_all(True))
        b_none = QPushButton("Hiçbiri")
        b_none.clicked.connect(lambda: self._check_all(False))
        h.addWidget(b_all)
        h.addWidget(b_none)
        h.addStretch(1)
        close = QPushButton("Kapat")
        close.clicked.connect(self.reject)
        self.b_apply = QPushButton("Seçilenleri uygula")
        self.b_apply.setObjectName("primary")
        self.b_apply.setEnabled(bool(self.rows))
        self.b_apply.clicked.connect(self._apply)
        h.addWidget(close)
        h.addWidget(self.b_apply)
        lay.addLayout(h)

    def _check_all(self, on: bool):
        for r in range(self.table.rowCount()):
            self.table.item(r, 0).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)

    def selected_keys(self) -> List[str]:
        return [self.table.item(r, 0).data(Qt.ItemDataRole.UserRole) for r in range(self.table.rowCount())
                if self.table.item(r, 0).checkState() == Qt.CheckState.Checked]

    def _apply(self):
        keys = self.selected_keys()
        if not keys:
            return
        self.apply(apply_keys(self.current, self.file_params, keys),
                   f"{self.file_name}: {len(keys)} alan yüklendi.")
        self.accept()


class ProfilesDialog(QDialog):
    """Adlandırılmış ayar profilleri: kaydet, uygula, sil."""

    def __init__(self, collect: Callable[[], P.VotolParameters], apply_path: Callable[[str], None], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ayar profilleri")
        self.resize(460, 420)
        self.collect, self.apply_path = collect, apply_path
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        t = QLabel("Ayar profilleri")
        t.setObjectName("cardTitle")
        lay.addWidget(t)
        sub = QLabel("Profil uygulamak yalnız alanları değiştirir; sürücüye 'Sürücüye yaz' ile yazılır.")
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda *_: self._apply())
        lay.addWidget(self.list, 1)
        h = QHBoxLayout()
        b_save = QPushButton("Mevcut ayarları kaydet…")
        b_save.clicked.connect(self._save)
        self.b_del = QPushButton("Sil")
        self.b_del.clicked.connect(self._delete)
        self.b_apply = QPushButton("Uygula")
        self.b_apply.setObjectName("primary")
        self.b_apply.clicked.connect(self._apply)
        h.addWidget(b_save)
        h.addStretch(1)
        h.addWidget(self.b_del)
        h.addWidget(self.b_apply)
        lay.addLayout(h)
        self.refresh()

    def refresh(self):
        self.list.clear()
        for n in U.list_profiles():
            self.list.addItem(n)
        has = self.list.count() > 0
        if has:
            self.list.setCurrentRow(0)
        self.b_apply.setEnabled(has)
        self.b_del.setEnabled(has)

    def _current(self) -> Optional[str]:
        it = self.list.currentItem()
        return it.text() if it else None

    def save_as(self, name: str) -> str:
        path = U.save_profile(name, self.collect())
        self.refresh()
        return path

    def _save(self):
        name, ok = QInputDialog.getText(self, "Profil kaydet", "Profil adı (ör. Şehir, Kapalı yol):")
        if not ok or not name.strip():
            return
        try:
            n = U.safe_name(name)
            if n in U.list_profiles():
                r = QMessageBox.question(self, "Profil var", f"'{n}' profilinin üzerine yazılsın mı?")
                if r != QMessageBox.StandardButton.Yes:
                    return
            self.save_as(name)
        except (ValueError, OSError) as e:
            QMessageBox.warning(self, "Kaydedilemedi", str(e))

    def _apply(self):
        n = self._current()
        if n:
            self.apply_path(U.profile_path(n))
            self.accept()

    def _delete(self):
        n = self._current()
        if not n:
            return
        r = QMessageBox.question(self, "Profili sil", f"'{n}' profili silinsin mi?")
        if r == QMessageBox.StandardButton.Yes:
            U.delete_profile(n)
            self.refresh()
