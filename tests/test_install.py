import json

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
        "version": "1.0.0",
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
