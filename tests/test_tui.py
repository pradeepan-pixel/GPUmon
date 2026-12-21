from voltmon import core, tui


def _two(fixture_text):
    return core.parse_samples(fixture_text("query_gpu_2.csv"))


def test_bad_gpu_exits_2(monkeypatch, capsys, fixture_text):
    monkeypatch.setattr(core, "read_samples", lambda: _two(fixture_text))
    monkeypatch.setattr(core, "read_procs", lambda: [])
    assert tui.main(["--gpu", "5", "--snap"]) == 2
    assert "GPU 5 not found: this computer has 2" in capsys.readouterr().err


def test_snap_no_driver(monkeypatch, capsys):
    def boom():
        raise core.NoDriverError(core.NO_DRIVER_MSG)

    monkeypatch.setattr(core, "read_samples", boom)
    assert tui.main(["--snap"]) == 1
    assert core.NO_DRIVER_MSG in capsys.readouterr().err


def test_snap_shows_label(monkeypatch, capsys, fixture_text):
    monkeypatch.setattr(core, "read_samples", lambda: _two(fixture_text))
    monkeypatch.setattr(core, "read_procs", lambda: [])
    assert tui.main(["--gpu", "1", "--snap"]) == 0
    out = capsys.readouterr().out
    assert "GPU 2 of 2" in out
    assert "RTX A2000" in out
