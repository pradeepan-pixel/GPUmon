"""`voltmon setup`: install the top-bar extension, app-menu entry and icon for this user (no sudo)."""

from __future__ import annotations

import argparse
import ast
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

from . import __version__
from .core import NO_DRIVER_MSG

UUID = "voltmon@pradeepan-pixel.github.io"
DESKTOP_ID = "io.github.pradeepan_pixel.Voltmon.desktop"
OLD_UUID = "gpumon@local"
SETUP_MARK = ".voltmon-setup"  # in every top-bar copy setup installs; extension.js checks for it too
STORE_MSG = "The top bar came from extensions.gnome.org, so GNOME keeps it updated: setup left it alone."
NO_GNOME_MSG = ("GNOME Shell not found: the top-bar indicator only works on GNOME. "
                "The terminal dashboard and window still work.")
RELOGIN_MSG = "Log out and back in once to see Volt in your top bar."

OLD_PATHS = [
    ".local/share/gnome-shell/extensions/gpumon@local",
    ".local/share/gpumon",
    ".local/bin/gpumon",
    ".local/bin/gpumon-gui",
    ".local/share/applications/gpumon.desktop",
    ".config/autostart/gpumon.desktop",
    ".local/share/icons/hicolor/scalable/apps/gpumon.svg",
]
CONFIG_FILES = ("settings.json", "stats.json")


@dataclass
class Paths:
    ext_dir: Path
    desktop: Path
    icon: Path
    autostart: Path
    config_dir: Path
    paths_json: Path


def paths_for(home: Path) -> Paths:
    config = home / ".config/voltmon"
    return Paths(
        ext_dir=home / ".local/share/gnome-shell/extensions" / UUID,
        desktop=home / ".local/share/applications" / DESKTOP_ID,
        icon=home / ".local/share/icons/hicolor/scalable/apps/voltmon.svg",
        autostart=home / ".config/autostart" / DESKTOP_ID,
        config_dir=config,
        paths_json=config / "paths.json",
    )


def preflight(which=shutil.which) -> list[str]:
    msgs = []
    if not which("nvidia-smi"):
        msgs.append(NO_DRIVER_MSG)
    if not which("gnome-shell"):
        msgs.append(NO_GNOME_MSG)
    return msgs


def _copy_tree(src, dest: Path) -> None:
    """Copy a package resource directory (an importlib Traversable) to dest."""
    dest.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        if item.name == "__pycache__":
            continue
        if item.is_dir():
            _copy_tree(item, dest / item.name)
        else:
            (dest / item.name).write_bytes(item.read_bytes())


def desktop_exec(program: Path) -> str:
    """The program as a desktop-file Exec value: quoted and escaped when it needs to be."""
    text = str(program).replace("%", "%%")
    if not re.search(r'[\s"\'\\><~|&;$*?#()`]', text):
        return text
    for ch in ('\\', '"', "`", "$"):
        text = text.replace(ch, "\\" + ch)
    return f'"{text}"'


def came_from_store(ext_dir: Path) -> bool:
    if not ext_dir.exists():
        return False
    mark = ext_dir / SETUP_MARK
    if mark.exists():
        return False
    metadata = ext_dir / "metadata.json"
    if not metadata.exists() or not metadata.is_file():
        return False
    try:
        data = json.loads(metadata.read_text())
    except (OSError, json.JSONDecodeError, ValueError):
        return False
    if not isinstance(data, dict) or "version-name" not in data:
        return False
    return True
def install_files(p: Paths, gui: Path, cli: Path, autostart: bool | None) -> None:
    pkg = files("voltmon")
    if not came_from_store(p.ext_dir):
        if p.ext_dir.exists():
            shutil.rmtree(p.ext_dir)
        _copy_tree(pkg / "extension", p.ext_dir)
        (p.ext_dir / SETUP_MARK).write_text(
            "Installed by voltmon setup. Without this file, setup thinks the top bar came from\n"
            "extensions.gnome.org and leaves it alone.\n"
        )

    p.icon.parent.mkdir(parents=True, exist_ok=True)
    p.icon.write_bytes((pkg / "data" / "voltmon.svg").read_bytes())

    desktop = "".join(
        f"Exec={desktop_exec(gui)}\n" if line.startswith("Exec=") else line
        for line in (pkg / "data" / DESKTOP_ID).read_text().splitlines(keepends=True)
    )
    p.desktop.parent.mkdir(parents=True, exist_ok=True)
    p.desktop.write_text(desktop)
    if autostart or (autostart is None and p.autostart.exists()):
        p.autostart.parent.mkdir(parents=True, exist_ok=True)
        p.autostart.write_text(desktop)
    elif autostart is False:
        p.autostart.unlink(missing_ok=True)

    p.config_dir.mkdir(parents=True, exist_ok=True)
    p.paths_json.write_text(json.dumps({"gui": str(gui), "cli": str(cli), "version": __version__}, indent=2) + "\n")


def remove_files(p: Paths) -> None:
    if not came_from_store(p.ext_dir):
        shutil.rmtree(p.ext_dir, ignore_errors=True)
    for f in (p.desktop, p.icon, p.autostart, p.paths_json):
        f.unlink(missing_ok=True)


def find_old_install(home: Path) -> list[Path]:
    return [home / rel for rel in OLD_PATHS if (home / rel).exists() or (home / rel).is_symlink()]


def migrate_config(home: Path) -> list[str]:
    old, new = home / ".config/gpumon", home / ".config/voltmon"
    copied = []
    for name in CONFIG_FILES:
        if (old / name).is_file() and not (new / name).exists():
            new.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old / name, new / name)
            copied.append(name)
    return copied


def add_enabled(current: list[str], uuid: str) -> list[str]:
    return current if uuid in current else [*current, uuid]


def remove_enabled(current: list[str], uuid: str) -> list[str]:
    return [u for u in current if u != uuid]


def _run(*argv: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None


def _enabled_list() -> list[str] | None:
    r = _run("gsettings", "get", "org.gnome.shell", "enabled-extensions")
    if not r or r.returncode != 0:
        return None
    text = r.stdout.strip().removeprefix("@as ")
    try:
        return list(ast.literal_eval(text))
    except (ValueError, SyntaxError):
        return None


def _set_enabled(new: list[str]) -> None:
    _run("gsettings", "set", "org.gnome.shell", "enabled-extensions", str(new))


def enable_extension(uuid: str) -> None:
    r = _run("gnome-extensions", "enable", uuid)
    if r and r.returncode == 0:
        return
    # Wayland only discovers a new extension after a fresh login: mark it enabled for then.
    current = _enabled_list()
    if current is not None:
        _set_enabled(add_enabled(current, uuid))


def disable_extension(uuid: str) -> None:
    _run("gnome-extensions", "disable", uuid)
    current = _enabled_list()
    if current is not None and uuid in current:
        _set_enabled(remove_enabled(current, uuid))


def _ask(question: str, default: bool, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    try:
        ans = input(f"{question} [{'Y/n' if default else 'y/N'}] ").strip().lower()
    except EOFError:
        return default
    return default if not ans else ans.startswith("y")


def _program(name: str, home: Path) -> Path | None:
    """Absolute path of an installed voltmon program, or None if it can't be found."""
    sibling = Path(sys.argv[0]).absolute().parent / name
    if sibling.is_file():
        return sibling
    found = shutil.which(name)
    if found:
        return Path(found).absolute()
    local = home / ".local/bin" / name  # may not be on PATH yet on a fresh account
    return local if local.is_file() else None


def _remove_old(old: list[Path]) -> None:
    disable_extension(OLD_UUID)
    for path in old:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="voltmon setup", description="Install Voltmon's top-bar indicator and app-menu entry")
    ap.add_argument("--autostart", action="store_true", help="also open the Voltmon window at login")
    ap.add_argument("--no-autostart", action="store_true", help="stop opening the Voltmon window at login")
    ap.add_argument("--remove", action="store_true", help="remove everything setup installed (keeps your settings)")
    ap.add_argument("--yes", action="store_true", help="answer yes to every question")
    a = ap.parse_args(argv)
    home = Path.home()
    p = paths_for(home)

    store = came_from_store(p.ext_dir)
    if a.remove:
        if store:
            print("The top bar came from extensions.gnome.org: remove it in Extension Manager if you want it gone.")
        else:
            disable_extension(UUID)
        remove_files(p)
        print("Removed. Your settings in ~/.config/voltmon were kept. Now run: pipx uninstall voltmon")
        return 0

    warnings = preflight()
    for w in warnings:
        print(f"warning: {w}")
    if NO_DRIVER_MSG in warnings and not _ask("Install anyway?", False, a.yes):
        print("Nothing installed.")
        return 1

    old = find_old_install(home)
    if old and _ask("Found the old gpumon install. Remove it so you don't get two indicators?", True, a.yes):
        _remove_old(old)
        print("Removed the old gpumon.")
    for name in migrate_config(home):
        print(f"Moved your {name} from ~/.config/gpumon to ~/.config/voltmon")

    gui, cli = _program("voltmon-gui", home), _program("voltmon", home)
    for name, path in (("voltmon-gui", gui), ("voltmon", cli)):
        if path is None:
            print(f"warning: could not find the {name} program; the app-menu entry will look for it on PATH")
    autostart = True if a.autostart else False if a.no_autostart else None  # None: keep as it is
    install_files(p, gui or Path("voltmon-gui"), cli or Path("voltmon"), autostart)
    if not store:
        enable_extension(UUID)
    _run("update-desktop-database", str(p.desktop.parent))
    _run("gtk-update-icon-cache", "-q", str(home / ".local/share/icons/hicolor"))

    print("Installed: Voltmon in your app menu." if store else "Installed: Voltmon in your app menu, and the top-bar indicator.")
    if a.autostart:
        print("The Voltmon window will open at login.")
    elif a.no_autostart:
        print("The Voltmon window will no longer open at login.")
    print(STORE_MSG if store else RELOGIN_MSG)
    return 0
