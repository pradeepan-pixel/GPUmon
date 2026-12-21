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


class _FakeScreen:
    """Just enough of a curses window to run the dashboard loop for a few frames."""

    def __init__(self, frames):
        self.frames, self.calls, self.texts = frames, 0, []

    def getch(self):
        self.calls += 1
        return ord("q") if self.calls >= self.frames else -1

    def addstr(self, *args):
        self.texts.append(next(a for a in args if isinstance(a, str)))

    def getmaxyx(self):
        return (40, 100)

    def timeout(self, *_): pass
    def erase(self): pass
    def refresh(self): pass


def test_header_has_no_stray_history_label(monkeypatch, fixture_text):
    import curses

    one = core.parse_samples(fixture_text("query_gpu_1.csv"))
    monkeypatch.setattr(core, "read_samples", lambda: one)
    monkeypatch.setattr(core, "read_procs", lambda: [])
    for name in ("curs_set", "use_default_colors", "init_pair"):
        monkeypatch.setattr(curses, name, lambda *a: None)
    monkeypatch.setattr(curses, "color_pair", lambda n: 0)
    monkeypatch.setattr(curses, "COLORS", 256, raising=False)
    scr = _FakeScreen(frames=3)
    tui.run(scr, interval=1000)  # one reading, then redraws in between, like real use
    assert "  Temp" not in scr.texts  # the "GPU 1 of 2" slot must stay empty with one GPU


def test_gui_with_gpu_is_rejected(capsys):
    # The window always shows the first GPU; don't silently ignore --gpu.
    assert tui.main(["--gui", "--gpu", "1"]) == 2
    assert "--gpu works with the terminal dashboard only" in capsys.readouterr().err
