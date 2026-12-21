"""Entry point for the `voltmon` command: `voltmon setup ...` or the dashboard."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["setup"]:
        from . import install
        return install.main(args[1:])
    from . import tui
    return tui.main(args)
