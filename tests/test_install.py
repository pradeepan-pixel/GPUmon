import json
from pathlib import Path

from voltmon import core, install


def _paths(tmp_path):
    return install.paths_for(tmp_path)


def _install(tmp_path, gui="/opt/x/bin/voltmon-gui", autostart=False):
    from pathlib import Path

    p = _paths(tmp_path)
    install.install_files(p, Path(gui), Path("/opt/x/bin/voltmon"), autostart)
    return p


def test_install_creates_files(tmp_path):
    p = _install(tmp_path)
    assert json.loads((p.ext_dir / "metadata.json").read_text())["uuid"] == install.UUID
    assert (p.ext_dir / "extension.js").is_file()
    assert p.desktop.is_file()
    assert p.icon.is_file()
    assert json.loads(p.paths_json.read_text()) == {
        "gui": "/opt/x/bin/voltmon-gui",
        "cli": "/opt/x/bin/voltmon",
        "version": install.__version__,
    }


def test_desktop_exec_is_absolute(tmp_path):
    p = _install(tmp_path)
    lines = p.desktop.read_text().splitlines()
    assert "Exec=/opt/x/bin/voltmon-gui" in lines
    assert "Exec=voltmon-gui" not in lines


def test_autostart_only_when_asked(tmp_path):
    assert not _install(tmp_path, autostart=False).autostart.exists()
    assert _install(tmp_path, autostart=True).autostart.is_file()


def test_install_is_idempotent(tmp_path):
    _install(tmp_path, gui="/first/voltmon-gui")
    p = _install(tmp_path, gui="/second/voltmon-gui")
    assert json.loads(p.paths_json.read_text())["gui"] == "/second/voltmon-gui"
    assert (p.ext_dir / "metadata.json").is_file()


def test_remove_keeps_settings(tmp_path):
    p = _install(tmp_path, autostart=True)
    (p.config_dir / "settings.json").write_text('{"roam": false}')
    install.remove_files(p)
    assert (p.config_dir / "settings.json").read_text() == '{"roam": false}'
    for gone in (p.ext_dir, p.desktop, p.icon, p.autostart, p.paths_json):
        assert not gone.exists()


def test_find_old_install(tmp_path):
    ext = tmp_path / ".local/share/gnome-shell/extensions/gpumon@local"
    ext.mkdir(parents=True)
    binary = tmp_path / ".local/bin/gpumon"
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/sh\n")
    assert sorted(install.find_old_install(tmp_path)) == sorted([ext, binary])


def test_migrate_copies(tmp_path):
    old = tmp_path / ".config/gpumon"
    old.mkdir(parents=True)
    (old / "settings.json").write_text('{"roam": false}')
    (old / "stats.json").write_text('{"busyS": 5}')
    assert sorted(install.migrate_config(tmp_path)) == ["settings.json", "stats.json"]
    assert (tmp_path / ".config/voltmon/settings.json").read_text() == '{"roam": false}'


def test_migrate_does_not_overwrite(tmp_path):
    old = tmp_path / ".config/gpumon"
    old.mkdir(parents=True)
    (old / "settings.json").write_text('{"roam": false}')
    new = tmp_path / ".config/voltmon"
    new.mkdir(parents=True)
    (new / "settings.json").write_text('{"roam": true}')
    assert install.migrate_config(tmp_path) == []
    assert (new / "settings.json").read_text() == '{"roam": true}'


def test_add_enabled_no_duplicate():
    assert install.add_enabled(["a@b"], install.UUID) == ["a@b", install.UUID]
    assert install.add_enabled(["a@b", install.UUID], install.UUID) == ["a@b", install.UUID]


def test_remove_enabled():
    assert install.remove_enabled(["a@b", "gpumon@local"], "gpumon@local") == ["a@b"]
    assert install.remove_enabled(["a@b"], "gpumon@local") == ["a@b"]


def test_preflight_messages():
    msgs = install.preflight(which=lambda name: None)
    assert core.NO_DRIVER_MSG in msgs
    assert ("GNOME Shell not found: the top-bar indicator only works on GNOME. "
            "The terminal dashboard and window still work.") in msgs


def test_preflight_quiet_when_all_present():
    assert install.preflight(which=lambda name: f"/usr/bin/{name}") == []


def test_program_falls_back_to_local_bin(monkeypatch, tmp_path):
    # install.sh without pipx runs `python3 -m voltmon`, so argv[0] is __main__.py,
    # and ~/.local/bin may not be on PATH yet on a fresh account.
    import shutil
    import sys

    local_bin = tmp_path / ".local/bin"
    local_bin.mkdir(parents=True)
    (local_bin / "voltmon-gui").write_text("#!/bin/sh\n")
    monkeypatch.setattr(sys, "argv", [str(tmp_path / "share/voltmon/voltmon/__main__.py")])
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert install._program("voltmon-gui", tmp_path) == local_bin / "voltmon-gui"


def test_program_not_found_returns_none(monkeypatch, tmp_path):
    import shutil
    import sys

    monkeypatch.setattr(sys, "argv", [str(tmp_path / "x/__main__.py")])
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert install._program("voltmon-gui", tmp_path) is None


def test_desktop_exec_quotes_paths_with_spaces(tmp_path):
    p = _install(tmp_path, gui="/home/my user/.local/bin/voltmon-gui")
    assert 'Exec="/home/my user/.local/bin/voltmon-gui"' in p.desktop.read_text().splitlines()


def test_desktop_exec_escapes_special_characters():
    assert install.desktop_exec(Path('/home/a"b$c/voltmon-gui')) == '"/home/a\\"b\\$c/voltmon-gui"'
    assert install.desktop_exec(Path("/home/u/50%/voltmon-gui")) == "/home/u/50%%/voltmon-gui"
    assert install.desktop_exec(Path("/opt/x/bin/voltmon-gui")) == "/opt/x/bin/voltmon-gui"


def test_uninstall_script_finds_voltmon_on_path(tmp_path):
    # With a custom pipx bin folder, voltmon is on PATH but not in ~/.local/bin:
    # uninstall.sh must still run `voltmon setup --remove` first.
    import subprocess

    bindir = tmp_path / "custom-bin"
    bindir.mkdir()
    log = tmp_path / "calls.log"
    fake = bindir / "voltmon"
    fake.write_text(f'#!/bin/sh\necho "$@" >> {log}\n')
    fake.chmod(0o755)
    home = tmp_path / "home"
    home.mkdir()
    script = Path(__file__).parent.parent / "uninstall.sh"
    env = {"HOME": str(home), "PATH": f"{bindir}:/usr/bin:/bin"}
    subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True, check=True)
    assert log.read_text().strip() == "setup --remove --yes"


# ---- autostart on / off / keep (1.0.1) ----

def test_autostart_kept_on_plain_rerun(tmp_path):
    # `voltmon setup` after an update must not silently turn autostart off
    _install(tmp_path, autostart=True)
    p = _install(tmp_path, autostart=None)
    assert p.autostart.is_file()


def test_autostart_refreshed_on_plain_rerun(tmp_path):
    # the autostart file must point at the current program after an update
    _install(tmp_path, gui="/old/voltmon-gui", autostart=True)
    p = _install(tmp_path, gui="/new/voltmon-gui", autostart=None)
    assert "Exec=/new/voltmon-gui" in p.autostart.read_text().splitlines()


def test_autostart_turned_off(tmp_path):
    _install(tmp_path, autostart=True)
    p = _install(tmp_path, autostart=False)
    assert not p.autostart.exists()


def test_plain_install_does_not_create_autostart(tmp_path):
    assert not _install(tmp_path, autostart=None).autostart.exists()
