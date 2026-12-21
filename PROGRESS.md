# Voltmon v1: progress

**Voltmon: Visual Overview of Load & Temperature**
Design: [docs/design/2026-12-21-voltmon-v1-design.md](docs/design/2026-12-21-voltmon-v1-design.md)

## Status

| # | Part | Status |
|---|---|---|
| 1 | Rename to Voltmon and package it for pipx | ✅ done |
| 2 | GPU reading: every GPU, stable process list, no-driver message | ⏳ next |
| 3 | Terminal and window: `--gpu N`, "GPU 1 of 2", window works after pipx | ⬜ |
| 4 | `voltmon setup`: install, remove, autostart, move over from gpumon | ⬜ |
| 5 | Top bar: shared parsing, "uninstalled" message, safer menu | ⬜ |
| 6 | README, GitHub Actions tests, new install scripts | ⬜ |
| 7 | Live test on your laptop (asks you first) | ⬜ |

## Done

### Part 1: rename and package
- `gpumon/` is now the `voltmon/` package. The top-bar extension and the app-menu files live inside it, so `pipx install voltmon` carries everything.
- New: `pyproject.toml` (version 1.0.0), MIT `LICENSE`, `.gitignore`, a short `README.md` (full one in part 6).
- Everywhere a user sees "GPU Monitor" now says "Voltmon". Extension ID: `voltmon@pradeepan-pixel.github.io`.
- First automated tests: `tests/test_package.py` checks the version and that every extension file is inside the package.

## Next
Part 2: read every GPU, read the process list from NVIDIA's stable CSV output, and show "No NVIDIA driver found" clearly.

## Decisions you made
- Name: **Voltmon**, full name *Visual Overview of Load & Temperature*.
- Version 1 is Linux only (NVIDIA + GNOME). Windows only if people ask.
- Install: `pipx install voltmon`, then `voltmon setup`.
- Commits use your GitHub stand-in email, so your real email stays private.
- Your own "Why I built this" text goes in the README.
- Review fixes: log-out note, uninstall order, no-GPU message, GNOME extensions site moved to v1.1, JavaScript test, GitHub Actions, "Tested on GNOME 50".

## Your to-do
- [x] Install pipx
- [x] Write "Why I built this"
- [ ] Screenshots and Volt GIF (after part 7)
- [ ] First push to GitHub (after part 7)
- [ ] PyPI account, then upload (test.pypi.org first)
- [ ] Make the repo public
- [ ] v1.1: submit to extensions.gnome.org
