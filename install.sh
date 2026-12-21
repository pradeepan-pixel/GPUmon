#!/usr/bin/env bash
# Install Voltmon from this folder, for the current user (no sudo).
# Usage: ./install.sh [--autostart]   (--autostart opens the Voltmon window at login)
# Uses pipx when it is installed; otherwise copies the package to ~/.local/share/voltmon.
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="$HOME/.local/bin"

if command -v pipx >/dev/null; then
  pipx install --force "$SRC"
else
  echo "pipx not found: installing without it (for pipx: sudo apt install pipx)"
  APP="$HOME/.local/share/voltmon"
  mkdir -p "$APP" "$BIN"
  rm -rf "$APP/voltmon"
  cp -r "$SRC/voltmon" "$APP/"
  cat > "$BIN/voltmon" <<EOS
#!/bin/sh
PYTHONPATH="$APP" exec /usr/bin/python3 -m voltmon "\$@"
EOS
  cat > "$BIN/voltmon-gui" <<EOS
#!/bin/sh
PYTHONPATH="$APP" exec /usr/bin/python3 -m voltmon --gui "\$@"
EOS
  chmod +x "$BIN/voltmon" "$BIN/voltmon-gui"
fi

"$BIN/voltmon" setup "$@"
