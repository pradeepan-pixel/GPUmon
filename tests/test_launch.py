from voltmon.launch import decide


def test_runs_when_gtk_present():
    assert decide(True, "/x/python", True, False) == "run"


def test_reexec_from_pipx_venv():
    py = "/home/u/.local/share/pipx/venvs/voltmon/bin/python"
    assert decide(False, py, True, False) == "reexec"


def test_missing_when_already_system_python():
    assert decide(False, "/usr/bin/python3", True, False) == "missing"


def test_missing_after_one_reexec():
    assert decide(False, "/x/python", True, True) == "missing"


def test_missing_without_system_python():
    assert decide(False, "/x/python", False, False) == "missing"


def test_reexec_when_venv_python_symlinks_to_system(tmp_path):
    # pipx/venv pythons are symlinks to /usr/bin/python3, but have no access to its GTK
    venv_py = tmp_path / "bin" / "python"
    venv_py.parent.mkdir()
    venv_py.symlink_to("/usr/bin/python3")
    assert decide(False, str(venv_py), True, False) == "reexec"


def test_reexec_goes_through_gui_main(monkeypatch):
    # The restarted process must run gui_main again, so a missing GTK prints the apt hint
    # instead of an import traceback from voltmon.gui.
    import os
    import sys

    from voltmon import launch

    calls = []
    monkeypatch.setattr(launch, "_has_gtk", lambda: False)
    monkeypatch.setattr(sys, "executable", "/home/u/.local/share/pipx/venvs/voltmon/bin/python")
    monkeypatch.setattr(os.path, "exists", lambda p: True)
    monkeypatch.delenv("VOLTMON_REEXEC", raising=False)
    monkeypatch.setattr(os, "execve", lambda exe, argv, env: calls.append((exe, argv, env)))
    launch.gui_main()
    exe, argv, env = calls[0]
    assert argv == [launch.SYSTEM_PYTHON, "-m", "voltmon", "--gui"]
    assert env["VOLTMON_REEXEC"] == "1"


def test_gtk_hint_per_distro():
    from voltmon.launch import gtk_install_hint

    assert "sudo apt install python3-gi gir1.2-gtk-4.0" in gtk_install_hint('ID=ubuntu\nID_LIKE=debian\n')
    assert "sudo apt install python3-gi gir1.2-gtk-4.0" in gtk_install_hint('ID=linuxmint\nID_LIKE="ubuntu debian"\n')
    assert "sudo dnf install python3-gobject gtk4" in gtk_install_hint('ID=fedora\n')
    assert "sudo pacman -S python-gobject gtk4" in gtk_install_hint('ID=endeavouros\nID_LIKE=arch\n')
    generic = gtk_install_hint('ID=gentoo\n')
    assert "GTK 4" in generic and "PyGObject" in generic
