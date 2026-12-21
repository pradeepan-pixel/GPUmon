#!/usr/bin/env bash
set -u
gnome-extensions disable gpumon@local 2>/dev/null
rm -rf "$HOME/.local/share/gpumon" "$HOME/.local/share/gnome-shell/extensions/gpumon@local"
rm -f "$HOME/.local/bin/gpumon" "$HOME/.local/bin/gpumon-gui" \
      "$HOME/.local/share/applications/gpumon.desktop" "$HOME/.config/autostart/gpumon.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/gpumon.svg"
echo "gpumon removed."
