"""The top bar (JavaScript) and Python must ask nvidia-smi for the same fields and say the same thing."""

import re
from pathlib import Path

from voltmon import core

PARSE_JS = Path(__file__).parent.parent / "voltmon" / "extension" / "parse.js"


def _js_const(name: str) -> str:
    m = re.search(rf"export const {name} =\s*((?:'[^']*'\s*\+?\s*)+);", PARSE_JS.read_text())
    assert m, f"{name} not found in parse.js"
    return "".join(re.findall(r"'([^']*)'", m.group(1)))


def test_query_matches_python():
    assert _js_const("QUERY") == core.QUERY


def test_no_driver_msg_matches_python():
    assert _js_const("NO_DRIVER_MSG") == core.NO_DRIVER_MSG
