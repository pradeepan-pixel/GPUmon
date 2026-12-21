#!/usr/bin/env bash
# Remove Voltmon: first what `voltmon setup` installed, then the program itself.
set -u
BIN="$HOME/.local/bin"
VOLTMON="$(command -v voltmon || true)"
[ -z "$VOLTMON" ] && [ -x "$BIN/voltmon" ] && VOLTMON="$BIN/voltmon"
[ -n "$VOLTMON" ] && "$VOLTMON" setup --remove --yes
if command -v pipx >/dev/null && pipx list --short 2>/dev/null | grep -q '^voltmon '; then
  pipx uninstall voltmon
else
  rm -rf "$HOME/.local/share/voltmon" "$BIN/voltmon" "$BIN/voltmon-gui"
fi
echo "Voltmon removed. Your settings are kept in ~/.config/voltmon (delete that folder to remove them too)."
