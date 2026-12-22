# Changelog

## 1.1.0 (2026-12-22)

- The top bar is ready for extensions.gnome.org: the store-ready metadata, and `tools/pack_extension.py` builds the zip to upload.
- If the top bar came from extensions.gnome.org, `voltmon setup` leaves it alone (GNOME keeps it updated) and only installs the app parts. `voltmon setup --remove` leaves it too. Copies installed by setup 1.0.x are still updated as before.
- The menu says when the app and the top bar are on different versions (1.0 vs 1.1), and how to update the older one.
- Without the app, the menu says how to get it, instead of "Voltmon was uninstalled".
- Volt leaves no timers behind when the top bar is turned off (for example when the screen locks).
- A slow or stuck `nvidia-smi` is stopped when the top bar is turned off, and nothing new is started after.
- Volt no longer gets jittery after speech bubbles: he has one walking timer instead of piling up extra ones.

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
