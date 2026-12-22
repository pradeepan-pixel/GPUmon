"""GNOME disables extensions on every screen lock. After disable(), nothing may still be
scheduled, and no code resumed after an `await` may touch the destroyed menu.

extension.js can't be loaded outside GNOME Shell, so these check the source."""

import re
from pathlib import Path

SRC = (Path(__file__).parent.parent / "voltmon" / "extension" / "extension.js").read_text()
LINES = SRC.splitlines()


def test_every_timeout_is_tracked():
    untracked = [
        f"{i + 1}: {line.strip()}"
        for i, line in enumerate(LINES)
        if re.search(r"GLib\.timeout_add(_seconds)?\(", line)
        and not re.search(r"(this\._\w+|const id) = GLib\.timeout_add", line)
    ]
    assert untracked == []


def test_disable_clears_tracked_timeouts():
    body = SRC[SRC.index("    disable() {"):]
    body = body[: body.index("\n    }\n")]
    assert "this._timeouts" in body


def test_every_await_is_followed_by_a_guard():
    # A guard right after every await, so nothing (not even another nvidia-smi) starts after
    # disable(). An await that ends its block needs none: a guard there would be dead code.
    unguarded = []
    for i, line in enumerate(LINES):
        if re.search(r"\bawait\b", line) and "return await" not in line:
            nxt = next(l for l in LINES[i + 1:] if l.strip()).strip()
            if nxt != "if (!this._button) return;" and not nxt.startswith("}"):
                unguarded.append(f"{i + 1}: {line.strip()}")
    assert unguarded == []


def test_no_guard_is_dead_code():
    dead = [
        f"{i + 1}" for i, line in enumerate(LINES)
        if line.strip() == "if (!this._button) return;" and LINES[i + 1].strip().startswith("}")
    ]
    assert dead == []


def test_refresh_timer_removed_after_menu_destroyed():
    # Destroying the menu can fire 'open-state-changed', which reschedules the refresh timer.
    body = SRC[SRC.index("    disable() {"):]
    body = body[: body.index("\n    }\n")]
    assert body.rindex("GLib.source_remove(this._timer)") > body.index("this._button?.destroy()")


ROAMER = (Path(__file__).parent.parent / "voltmon" / "extension" / "roamer.js").read_text()


def _roamer_destroy():
    body = ROAMER[ROAMER.index("    destroy() {"):]
    return body[: body.index("\n    }\n")]


def test_volt_is_forgotten_before_he_is_destroyed():
    # Destroying Volt mid-walk runs the walk's onStopped, which plans his next rest unless
    # this._actor is already null.
    body = _roamer_destroy()
    assert body.index("this._actor = null") < body.index(".destroy()", body.index("_closeBubble"))


def test_volt_timers_cleared_after_he_is_destroyed():
    body = _roamer_destroy()
    assert body.rindex("this._timers.clear()") > body.index(".destroy()", body.index("_closeBubble"))


def _body(src, head):
    body = src[src.index(head):]
    return body[: body.index("\n    }\n")]


def test_disable_forgets_every_object_enable_made():
    enable = SRC[SRC.index("    enable() {"):SRC.index("    disable() {")]
    objects = set(re.findall(r"this\.(_\w+) = (?:new |infoRow\(|load\w*\(|find\w*\(|\{|\[)", enable))
    disable = _body(SRC, "    disable() {")
    assert sorted(n for n in objects if f"this.{n} = null" not in disable) == []


def test_programs_are_stopped_when_disabled():
    calls = re.findall(r"\brun\((\[[^\]]*\])(, this\._cancellable)?\)", SRC[SRC.index("export default class"):])
    assert len(calls) >= 5
    assert [argv for argv, cancellable in calls if not cancellable] == []
    assert "this._cancellable.cancel()" in _body(SRC, "    disable() {")
    run_js = (Path(__file__).parent.parent / "voltmon" / "extension" / "run.js").read_text()
    assert "force_exit()" in run_js  # tests/js/test_run.js runs it for real


def test_volt_has_one_wander_loop():
    # Every "walk again later" goes through _scheduleWander, which replaces the one before.
    later_wanders = [l.strip() for l in ROAMER.splitlines() if "_later(" in l and "_wander()" in l]
    assert later_wanders == []
    sched = _body(ROAMER, "    _scheduleWander(ms) {")
    assert "GLib.source_remove(this._wanderId)" in sched
    assert "if (!this._actor || this._walking) return;" in _body(ROAMER, "    _wander() {")
