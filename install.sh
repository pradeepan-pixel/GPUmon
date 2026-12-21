#!/usr/bin/env bash
# Installs gpumon for the current user (no sudo): terminal app, desktop app, top-bar indicator.
# Usage: ./install.sh [--autostart]   (--autostart opens GPU Monitor at login)
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$HOME/.local/share/gpumon"
BIN="$HOME/.local/bin"
EXT_UUID="gpumon@local"
EXT_DIR="$HOME/.local/share/gnome-shell/extensions/$EXT_UUID"

command -v nvidia-smi >/dev/null || echo "warning: nvidia-smi not found; install the NVIDIA driver first"
/usr/bin/python3 -c "import gi; gi.require_version('Gtk','4.0')" 2>/dev/null \
  || echo "warning: GTK4 for Python missing; desktop app needs: sudo apt install python3-gi gir1.2-gtk-4.0"

mkdir -p "$APP" "$BIN" "$HOME/.local/share/applications" "$HOME/.local/share/icons/hicolor/scalable/apps" "$EXT_DIR"
rm -rf "$APP/gpumon"
cp -r "$SRC/gpumon" "$APP/"

cat > "$BIN/gpumon" <<EOS
#!/bin/sh
PYTHONPATH="$APP" exec /usr/bin/python3 -m gpumon "\$@"
EOS
cat > "$BIN/gpumon-gui" <<EOS
#!/bin/sh
PYTHONPATH="$APP" exec /usr/bin/python3 -m gpumon --gui "\$@"
EOS
chmod +x "$BIN/gpumon" "$BIN/gpumon-gui"

# Desktop launcher uses the full path, so it works even if ~/.local/bin is not on PATH yet
sed "s|^Exec=gpumon-gui|Exec=$BIN/gpumon-gui|" "$SRC/data/gpumon.desktop" > "$HOME/.local/share/applications/gpumon.desktop"
cp "$SRC/data/gpumon.svg" "$HOME/.local/share/icons/hicolor/scalable/apps/gpumon.svg"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
gtk-update-icon-cache -q "$HOME/.local/share/icons/hicolor" 2>/dev/null || true

if [[ "${1:-}" == "--autostart" ]]; then
  mkdir -p "$HOME/.config/autostart"
  cp "$HOME/.local/share/applications/gpumon.desktop" "$HOME/.config/autostart/gpumon.desktop"
  echo "GPU Monitor will open at login."
fi

# Top-bar indicator (GNOME). The extension launches gpumon-gui / gpumon by name, so ~/.local/bin must be on PATH (Ubuntu default).
rm -rf "$EXT_DIR" && mkdir -p "$EXT_DIR"
cp "$SRC/gnome-extension/$EXT_UUID/"* "$EXT_DIR/"
if command -v gnome-extensions >/dev/null; then
  gnome-extensions enable "$EXT_UUID" 2>/dev/null \
    && echo "Top-bar indicator enabled." \
    || echo "Top-bar indicator installed: log out and back in (Wayland), then run: gnome-extensions enable $EXT_UUID"
fi

echo
echo "Installed:"
echo "  gpumon          terminal dashboard   (gpumon --snap | --env | --fit 7)"
echo "  GPU Monitor     in your app menu     (or run gpumon-gui)"
echo "  Top-bar         'GPU 12% 49°C'       (needs a log out/in the first time on Wayland)"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "  note: open a new terminal so ~/.local/bin is on PATH";; esac
