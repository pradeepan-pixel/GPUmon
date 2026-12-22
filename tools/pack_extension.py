"""Build the zip to upload to extensions.gnome.org.

Run from the repo:  python3 tools/pack_extension.py
It packs every file in voltmon/extension/ except hidden files (like setup's .voltmon-setup
mark) and folders (like __pycache__), and writes it to dist-extension/. That folder is kept
apart from dist/, because `twine upload dist/*` must only see the PyPI files.
"""

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def pack(src: Path, out_dir: Path) -> Path:
    uuid = json.loads((src / "metadata.json").read_text())["uuid"]
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{uuid}.shell-extension.zip"
    files = sorted(f for f in src.iterdir() if f.is_file() and not f.name.startswith("."))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f.name)
    return out


if __name__ == "__main__":
    zip_path = pack(ROOT / "voltmon" / "extension", ROOT / "dist-extension")
    print(f"Built {zip_path.relative_to(ROOT)}")
    sys.exit(0)
