import json
from importlib.resources import files

import voltmon

PKG_FILES = [
    "extension/metadata.json",
    "extension/extension.js",
    "extension/roamer.js",
    "extension/parse.js",
    "extension/run.js",
    "extension/stylesheet.css",
    *(f"extension/volt-{f}.svg" for f in ("idle", "blink", "work", "hot", "sleep")),
    "data/voltmon.svg",
    "data/io.github.pradeepan_pixel.Voltmon.desktop",
]


def test_version():
    assert voltmon.__version__ == "1.1.0"


def test_package_data_present():
    root = files("voltmon")
    missing = [p for p in PKG_FILES if not root.joinpath(p).is_file()]
    assert missing == []


def test_metadata_uuid():
    meta = json.loads(files("voltmon").joinpath("extension/metadata.json").read_text())
    assert meta["uuid"] == "voltmon@pradeepan-pixel.github.io"
    assert meta["name"] == "Voltmon"


def _meta():
    return json.loads(files("voltmon").joinpath("extension/metadata.json").read_text())


def test_metadata_follows_store_rules():
    meta = _meta()
    assert "version" not in meta  # extensions.gnome.org sets it
    assert meta["version-name"] == voltmon.__version__


def test_description_declares_clipboard_and_works_without_app():
    desc = _meta()["description"]
    assert "clipboard" in desc
    assert "Needs the voltmon app" not in desc
