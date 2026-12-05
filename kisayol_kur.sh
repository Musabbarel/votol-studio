#!/usr/bin/env bash
# Tek seferlik: VotolStudio simgesini masaüstüne ve uygulama menüsüne koyar.
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
chmod +x "$DIR/run.sh"
MASA="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
mkdir -p "$MASA" "$HOME/.local/share/applications"
for HEDEF in "$MASA/VotolStudio.desktop" "$HOME/.local/share/applications/VotolStudio.desktop"; do
    sed "s|@DIR@|$DIR|g" "$DIR/VotolStudio.desktop" > "$HEDEF"
    chmod +x "$HEDEF"
    gio set "$HEDEF" metadata::trusted true 2>/dev/null
done
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null
echo "Hazır: $MASA/VotolStudio.desktop"
echo "Simge kapalı görünürse ona sağ tıklayıp 'Başlatmaya İzin Ver' deyin."
