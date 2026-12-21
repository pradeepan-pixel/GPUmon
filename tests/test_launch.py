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
