"""Kullanıcı verisi: otomatik yedekler ve adlandırılmış ayar profilleri.

Hepsi orijinal EM_V60 ile uyumlu .ini dosyalarıdır (protocol.export_ini / import_ini).
Bu modül sürücüyle konuşmaz; yalnız dosya okur/yazar.

Konum: $VOTOL_DATA_DIR, yoksa Linux'ta $XDG_DATA_HOME/VotolStudio (~/.local/share/VotolStudio),
Windows'ta %APPDATA%/VotolStudio, macOS'ta ~/Library/Application Support/VotolStudio.
"""
from __future__ import annotations

import os
import re
import sys
import time
from typing import List, Optional

from backend import protocol as P

MAX_BACKUPS = 50
_SAFE = re.compile(r"[^\w .\-]", re.UNICODE)


def data_dir() -> str:
    d = os.environ.get("VOTOL_DATA_DIR")
    if not d:
        if sys.platform.startswith("win"):
            d = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "VotolStudio")
        elif sys.platform == "darwin":
            d = os.path.expanduser("~/Library/Application Support/VotolStudio")
        else:
            base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
            d = os.path.join(base, "VotolStudio")
    return d


def _sub(name: str) -> str:
    d = os.path.join(data_dir(), name)
    os.makedirs(d, exist_ok=True)
    return d


def backup_dir() -> str:
    return _sub("yedekler")


def profile_dir() -> str:
    return _sub("profiller")


def safe_name(name: str) -> str:
    """Dosya adı için güvenli hâl: harf/rakam/boşluk/. _ - dışındakiler atılır."""
    n = _SAFE.sub("", name).strip(" .")
    return n[:60]


def _write_ini(path: str, p: P.VotolParameters) -> str:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(P.export_ini(p))
    os.replace(tmp, path)
    return path


def read_ini_into(path: str, base: P.VotolParameters) -> P.VotolParameters:
    """Dosyayı base'in bir kopyasına yükler; sürücünün kalibrasyon baytları korunur."""
    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        txt = fh.read()
    p = base.copy()
    P.import_ini(txt, p, keep_calibration=base.loaded_from_device)
    return p


# ------------------------------------------------------------------ yedekler
def save_backup(p: P.VotolParameters, tag: str = "yazma-oncesi", now: Optional[float] = None) -> str:
    """Sürücünün o anki ayarlarını tarih damgalı .ini olarak saklar, en eski yedekleri budar."""
    t = time.localtime(now if now is not None else time.time())
    stamp = time.strftime("%Y%m%d-%H%M%S", t)
    model = safe_name(getattr(p, "model_name", "") or "") or "surucu"
    base = os.path.join(backup_dir(), f"{stamp}_{model}_{safe_name(tag) or 'yedek'}")
    path, i = base + ".ini", 1
    while os.path.exists(path):          # aynı saniyede ikinci yedek
        i += 1
        path = f"{base}_{i}.ini"
    _write_ini(path, p)
    prune_backups()
    return path


def list_backups() -> List[str]:
    """Yedekler, en yeniden en eskiye."""
    d = backup_dir()
    files = [os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith(".ini")]
    return sorted(files, key=lambda f: os.path.basename(f), reverse=True)


def latest_backup() -> Optional[str]:
    b = list_backups()
    return b[0] if b else None


def prune_backups(keep: int = MAX_BACKUPS) -> int:
    old = list_backups()[keep:]
    for f in old:
        try:
            os.remove(f)
        except OSError:
            pass
    return len(old)


# ------------------------------------------------------------------ profiller
def profile_path(name: str) -> str:
    n = safe_name(name)
    if not n:
        raise ValueError("Profil adı boş ya da yalnızca izin verilmeyen karakterlerden oluşuyor.")
    return os.path.join(profile_dir(), n + ".ini")


def save_profile(name: str, p: P.VotolParameters) -> str:
    return _write_ini(profile_path(name), p)


def list_profiles() -> List[str]:
    d = profile_dir()
    return sorted((f[:-4] for f in os.listdir(d) if f.lower().endswith(".ini")), key=str.casefold)


def delete_profile(name: str) -> None:
    os.remove(profile_path(name))
