# Changelog

## 1.0.1 (2026-12-21)

- `voltmon setup --no-autostart` turns autostart off. A plain `voltmon setup` (for example after an update) keeps your autostart choice and refreshes it.
- The app-menu entry works when your home folder's path has spaces or special characters in it.
- When the window can't find GTK, it shows the install command for your distro (Ubuntu/Debian, Fedora or Arch).
- `voltmon --gui --gpu N` now says that `--gpu` is for the terminal dashboard, instead of silently ignoring it.
- `uninstall.sh` also finds Voltmon when pipx installed it outside `~/.local/bin`.
- The terminal dashboard no longer shows a stray "Temp" in its top line.
- README: install commands for Fedora and Arch, and pictures that also show on PyPI.

## 1.0.0 (2026-12-21)

First release: GNOME top-bar indicator with Volt, terminal dashboard, window, ML helpers, and `voltmon setup`.
