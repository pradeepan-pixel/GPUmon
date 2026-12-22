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
| 5 | Top bar: shared parsing, "uninstalled" message, safer menu | ✅ done |
| 6 | README, GitHub Actions tests, new install scripts | ✅ done |
| 7 | Live test on your laptop | ✅ done |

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

### Part 5: top bar
- New `voltmon/extension/parse.js`: the top bar reads `nvidia-smi` the same way as Python, from the same field list. A test (`tests/test_query_in_sync.py`) fails if the two ever drift apart.
- New JavaScript test `tests/js/test_parse.js` (run: `gjs -m tests/js/test_parse.js`) uses the same sample files as the Python tests.
- The process list uses NVIDIA's stable CSV output here too.
- Without the driver, the top bar says "No NVIDIA driver found…".
- If Voltmon is uninstalled but the extension is left behind, the menu says so and tells you the command to remove it.
- "Open terminal dashboard" uses whichever terminal you have (GNOME Terminal, Ptyxis or Console). "Open nvtop" only appears when nvtop is installed.
- With several GPUs, the menu header shows "GPU 1 of 2".

### Part 6: README, checks, install scripts
- Full `README.md` with:
  - your "Why I built this", word for word
  - what you get, requirements ("Tested on GNOME 50")
  - install, update, and uninstall *in the right order*
  - a usage table and the dashboard keys
- Screenshot and GIF spots are ready in `docs/images/` (`topbar.png`, `volt.gif`). You fill them after part 7.
- `.github/workflows/test.yml`: on every push, GitHub runs all the tests (Python 3.10 and 3.13, plus the JavaScript test) for free.
- `install.sh` now uses pipx when you have it and runs `voltmon setup`. `uninstall.sh` removes things in the right order.

### Part 7: live test on your laptop (2026-12-21)
- `pipx install` of the built package, then `voltmon setup`: the old gpumon was removed, your settings and stats moved to `~/.config/voltmon/`, and the top bar and app-menu entry were installed.
- `voltmon --snap` showed the RTX 3050. `voltmon --gpu 3 --snap` gave the clear error. `voltmon-gui` opened the window through pipx. The `voltmon` dashboard ran.
- After logging out and back in: the Volt indicator is in the top bar (`0% | 50°`), and Volt walked out and greeted you. GNOME's logs show no errors from the extension.

### Final review
An independent reviewer checked all the code and found no critical problems. Four fixes, each with a test that failed first:
- **Window without GTK:** when the window restarts on the system Python and GTK is missing there too, it now shows the `sudo apt install …` hint instead of a crash (or, from the app menu, nothing at all).
- **App-menu entry:** `voltmon setup` now also finds the programs in `~/.local/bin` when that folder isn't on PATH yet (fresh accounts, `./install.sh` without pipx). If it can't find them it warns, instead of writing a broken path.
- **Top bar and screen lock:** GNOME turns extensions off on every screen lock. The top bar now cancels all its timers and stops any half-finished GPU reading at that moment, instead of touching parts of the menu that no longer exist.
- **Refresh timer:** the timer is cleared after the menu is destroyed, so closing the menu can't restart it.

The fixed version is installed on your laptop and starts at your next login.

**Small things left for later** (none affect normal use):
- a home folder with spaces in its name would break the app-menu entry
- `voltmon --gui --gpu 1` ignores `--gpu`
- re-running `voltmon setup` without `--autostart` doesn't turn autostart off
- the build needs a newer setuptools pin (`>=77`)
- `uninstall.sh` misses a custom pipx bin folder
- the package test doesn't list `parse.js`

### On GitHub (2026-12-21)
- History cleaned before the first push: no tool marks anywhere, only your GitHub stand-in email.
- You pushed `main` and made the repo public: github.com/pradeepan-pixel/GPUmon
- The automatic tests can't start yet: GitHub has locked the account because of a failed payment. The code isn't the problem (all tests pass on your laptop).

### Screenshots
- Top bar at 100%, the open menu, the window with "Will it fit?", and a GIF of Volt announcing a new GPU job and walking. All taken by you, cropped and placed in `docs/images/`.
- Your screenshots caught a bug: the terminal dashboard showed a stray "Temp" in its top line. Fixed, with a test.

### On PyPI (2026-12-21)
- **Voltmon 1.0.0 is live: https://pypi.org/project/voltmon/** Anyone can now run `pipx install voltmon`.
- Practice upload to test.pypi.org first, then the real one. Both were installed into a clean Python and checked: they read the GPU, and the top-bar files match this repo.

### Version 1.0.1
- Fixed the small issues from the review (see `CHANGELOG.md`).
- **You wrote the autostart fix yourself:** `voltmon setup --no-autostart` turns autostart off, and a plain `voltmon setup` keeps your choice. Four tests cover it.

### Version 1.1 (released 2026-12-22: tag `v1.1.0`, on PyPI)
- Design: `docs/design/2026-12-22-voltmon-1.1-store-design.md`. You chose **"the store wins"**.
- Volt's timer bug fixed: turning the top bar off mid-walk no longer leaves timers behind.
- `metadata.json` follows the store's rules: no `version`, a `version-name`, and the clipboard is mentioned.
- The menu tells you how to get the app if it's missing, and when the app and top bar are on different versions.
- **You wrote `came_from_store`:** `voltmon setup` leaves a top bar from the store alone. You also fixed the two edge cases the extra tests found (`is_file`, unreadable files).
- `python3 tools/pack_extension.py` builds the store zip in `dist-extension/`.
- Live test found a bug (the menu said "Expected function for callback argument"): running programs moved to `run.js`, and `tests/js/test_run.js` now really runs and cancels programs with gjs, so this kind of bug is caught before your laptop.

## Next
- 1.1: wait for the store review (the result comes by email). Meanwhile, practise explaining the code.
- Fix the GitHub billing lock, so the automatic tests run on every push.
- Later, if people ask: AMD/Intel, KDE, Windows.

## Decisions you made
- Name: **Voltmon**, full name *Visual Overview of Load & Temperature*.
- Version 1 is Linux only (NVIDIA + GNOME). Windows only if people ask.
- Install: `pipx install voltmon`, then `voltmon setup`.
- Commits use your GitHub stand-in email, so your real email stays private.
- Your own "Why I built this" text goes in the README.
- 1.1: when the store's top bar and setup's copy meet, the store wins.
- Review fixes: log-out note, uninstall order, no-GPU message, GNOME extensions site moved to v1.1, JavaScript test, GitHub Actions, "Tested on GNOME 50".

## Your to-do
- [x] Install pipx
- [x] Write "Why I built this"
- [x] Screenshots and Volt GIF (top bar, menu, window, Volt GIF) in the README
- [ ] (Optional) A screenshot of the terminal dashboard, now that its "Temp" bug is fixed
- [x] First push to GitHub
- [x] PyPI: practice upload to test.pypi.org, then the real one
- [ ] Delete the "Entire account" upload tokens on pypi.org and test.pypi.org
- [x] Make the repo public
- [ ] Fix the GitHub billing lock (Settings → Billing, or GitHub Support) so the automatic tests can run
- [x] v1.1: submit to extensions.gnome.org (2026-12-22, waiting for review: https://extensions.gnome.org/extension/12464/voltmon/)
