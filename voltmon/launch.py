"""Start the Voltmon window, even when pipx hides the system's GTK.

pipx installs Voltmon in its own Python environment, which cannot see Ubuntu's
python3-gi (GTK for Python). Voltmon has no other dependencies, so when GTK is
missing we restart the window on the system Python with our package on its path.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

SYSTEM_PYTHON = "/usr/bin/python3"
GTK_MISSING_MSG = "The Voltmon window needs GTK 4 for Python."
_GTK_INSTALL = {
    "debian": "sudo apt install python3-gi gir1.2-gtk-4.0",
    "fedora": "sudo dnf install python3-gobject gtk4",
    "arch": "sudo pacman -S python-gobject gtk4",
}
_FAMILY = {"ubuntu": "debian", "rhel": "fedora", "centos": "fedora"}


def gtk_install_hint(os_release: str) -> str:
    """GTK_MISSING_MSG plus the install command for this distro (from /etc/os-release)."""
    ids: list[str] = []
    for line in os_release.splitlines():
        key, _, value = line.partition("=")
        if key in ("ID", "ID_LIKE"):
            ids += value.strip().strip('"').split()
    for i in ids:
        family = _FAMILY.get(i, i)
        if family in _GTK_INSTALL:
            return f"{GTK_MISSING_MSG} Install it with:\n  {_GTK_INSTALL[family]}"
    return f"{GTK_MISSING_MSG} Install GTK 4 and PyGObject (python3-gobject) with your package manager."


def _os_release() -> str:
    try:
        return Path("/etc/os-release").read_text()
    except OSError:
        return ""


def decide(has_gtk: bool, executable: str, system_python_exists: bool, already_reexec: bool) -> str:
    """'run' the window here, 'reexec' on the system Python, or report GTK 'missing'."""
    if has_gtk:
        return "run"
    if already_reexec or not system_python_exists or executable == SYSTEM_PYTHON:
        return "missing"
    return "reexec"


def _has_gtk() -> bool:
    try:
        import gi

        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk  # noqa: F401
    except (ImportError, ValueError):
        return False
    return True


def gui_main() -> int:
    action = decide(_has_gtk(), sys.executable, os.path.exists(SYSTEM_PYTHON), bool(os.environ.get("VOLTMON_REEXEC")))
    if action == "run":
        from . import gui

        return gui.main()
    if action == "reexec":
        pkg_parent = str(Path(__file__).resolve().parent.parent)
        env = dict(os.environ, VOLTMON_REEXEC="1")
        env["PYTHONPATH"] = os.pathsep.join(p for p in (pkg_parent, env.get("PYTHONPATH", "")) if p)
        os.execve(SYSTEM_PYTHON, [SYSTEM_PYTHON, "-m", "voltmon", "--gui"], env)
    print(gtk_install_hint(_os_release()), file=sys.stderr)
    return 1
