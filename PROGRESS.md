# Voltmon v1: progress

**Voltmon: Visual Overview of Load & Temperature**
Design: [docs/design/2026-12-21-voltmon-v1-design.md](docs/design/2026-12-21-voltmon-v1-design.md)

## Status

| # | Part | Status |
|---|---|---|
| 1 | Rename to Voltmon and package it for pipx | ✅ done |
| 2 | GPU reading: every GPU, stable process list, no-driver message | ✅ done |
| 3 | Terminal and window: `--gpu N`, "GPU 1 of 2", window works after pipx | ✅ done |
| 4 | `voltmon setup`: install, remove, autostart, move over from gpumon | ✅ done |
| 5 | Top bar: shared parsing, "uninstalled" message, safer menu | ⏳ next |
| 6 | README, GitHub Actions tests, new install scripts | ⬜ |
| 7 | Live test on your laptop (asks you first) | ⬜ |

## Done

### Part 1: rename and package
- `gpumon/` is now the `voltmon/` package. The top-bar extension and the app-menu files live inside it, so `pipx install voltmon` carries everything.
- New: `pyproject.toml` (version 1.0.0), MIT `LICENSE`, `.gitignore`, a short `README.md` (full one in part 6).
- Everywhere a user sees "GPU Monitor" now says "Voltmon". Extension ID: `voltmon@pradeepan-pixel.github.io`.
- First automated tests: `tests/test_package.py` checks the version and that every extension file is inside the package.

### Part 2: GPU reading
- Reads **every GPU**, not just the first (`parse_samples`, `pick_gpu`, `gpu_label` in `voltmon/core.py`).
- The process list now comes from NVIDIA's stable CSV output. The printed table is only used to add graphics processes, so a driver update that changes the table can't empty the list any more.
- Missing driver gives one clear message: "No NVIDIA driver found: Voltmon needs an NVIDIA GPU with its driver installed".
- 10 new tests using saved sample output in `tests/fixtures/`, including laptops that report `[N/A]`. They need no GPU.

### Part 3: terminal and window
- `voltmon --gpu N` picks a GPU (counting from 0). With more than one GPU, the header says "GPU 1 of 2". A GPU that doesn't exist gives one clear line, `GPU 3 not found: this computer has 1`, instead of a crash.
- Without the NVIDIA driver, the terminal and the window show "No NVIDIA driver found…" (and no longer suggest `modprobe`).
- New `voltmon/launch.py`: when pipx hides Ubuntu's GTK, the window restarts itself on the system Python. If GTK isn't installed at all, it prints the exact `apt install` line.
- Bug found and fixed while testing: pipx's Python is a shortcut to the system Python, so the first version thought it already *was* the system Python and gave up. A test now covers this.
- Checked on your laptop: `--snap`, `--gpu 3` and `--fit 7` work, and the window opens from an isolated Python like pipx uses.

### Part 4: `voltmon setup`
- `voltmon setup` installs the top-bar extension, the app-menu entry and the icon, all in your home folder (no sudo).
- It warns first if there's no NVIDIA driver or no GNOME, and asks before installing without a driver.
- It finds the old gpumon, asks before removing it (so you don't get two indicators), and moves your settings and today's stats to `~/.config/voltmon/`. It never overwrites newer Voltmon settings.
- It ends with: "Log out and back in once to see Volt in your top bar."
- `voltmon setup --autostart` also opens the window at login. `voltmon setup --remove` undoes everything except your settings, then tells you to run `pipx uninstall voltmon`.
- It writes `~/.config/voltmon/paths.json` with the full paths of the programs, so the app-menu entry and the top bar work even when `~/.local/bin` isn't on PATH.
- 12 new tests, all run in a throwaway folder: nothing on your real desktop was touched.

## Next
Part 5: the top bar uses the same parsing as Python (with its own test), says clearly when the driver is missing or Voltmon was uninstalled, and only shows menu items whose programs are installed.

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
