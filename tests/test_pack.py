import importlib.util
import json
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
EXT = ROOT / "voltmon" / "extension"
_spec = importlib.util.spec_from_file_location("pack_extension", ROOT / "tools" / "pack_extension.py")
pack_extension = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pack_extension)


def test_zip_holds_exactly_the_extension_files(tmp_path):
    z = pack_extension.pack(EXT, tmp_path)
    assert z.name == "voltmon@pradeepan-pixel.github.io.shell-extension.zip"
    expected = {f.name for f in EXT.iterdir() if f.is_file()}
    assert set(zipfile.ZipFile(z).namelist()) == expected
    assert {"metadata.json", "extension.js", "roamer.js", "parse.js", "stylesheet.css"} <= expected


def test_zip_leaves_out_hidden_files_and_caches(tmp_path):
    src = tmp_path / "src"
    shutil.copytree(EXT, src)
    (src / ".voltmon-setup").write_text("")
    (src / "__pycache__").mkdir()
    (src / "__pycache__" / "x.pyc").write_text("")
    names = zipfile.ZipFile(pack_extension.pack(src, tmp_path / "out")).namelist()
    assert ".voltmon-setup" not in names
    assert not any("pycache" in n for n in names)


def test_zip_metadata_is_store_ready(tmp_path):
    meta = json.loads(zipfile.ZipFile(pack_extension.pack(EXT, tmp_path)).read("metadata.json"))
    assert "version" not in meta
    assert meta["url"].startswith("https://github.com/")
