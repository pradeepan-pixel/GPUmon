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
    unguarded = []
    for i, line in enumerate(LINES):
        if re.search(r"\bawait\b", line) and "return await" not in line:
            nxt = next(l for l in LINES[i + 1:] if l.strip())
            if "await" in nxt:  # consecutive awaits: the guard follows the last one
                continue
            if "if (!this._button) return;" not in nxt:
                unguarded.append(f"{i + 1}: {line.strip()}")
    assert unguarded == []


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
