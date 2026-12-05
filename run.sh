#!/usr/bin/env bash
# VotolStudio başlatıcı
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
cd "$DIR" || exit 1

hata() {
    echo "$1" >&2
    if command -v zenity >/dev/null 2>&1; then zenity --error --title="VotolStudio" --text="$1" 2>/dev/null
    elif command -v notify-send >/dev/null 2>&1; then notify-send "VotolStudio" "$1"
    fi
    exit 1
}

command -v python3 >/dev/null 2>&1 || hata "Hata: python3 bulunamadı."
python3 -c "import PyQt6, serial" >/dev/null 2>&1 || \
    hata "Eksik paket var. Terminalde çalıştırın: python3 -m pip install -r $DIR/requirements.txt"
exec python3 main.py "$@"
