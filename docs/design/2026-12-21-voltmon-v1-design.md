# Voltmon v1: design

**Voltmon: Visual Overview of Load & Temperature**
*Your NVIDIA GPU at a glance, right in the GNOME top bar, with Volt walking along the bottom of your screen.*

Status: approved by the author, with review fixes added · 2026-12-21

## Why

The author built gpumon for their own Linux desktop and uses it every day. The top-bar indicator is what makes it useful: the GPU's load and temperature are always visible, so there is no need to keep opening a tool to check. It speaks up when something matters (a job finished, the GPU is hot).

Other people in the same situation would want it too. Version 1 turns the personal tool into something a stranger can install in two commands and then forget about.

**Who it's for:** Linux desktop users with an NVIDIA GPU on GNOME, often running AI/ML work.

**Success:** someone who has never seen the project reads the README, runs two commands, logs out and back in once, and the indicator is in their top bar and works.

## Goals

1. **Rename to Voltmon.**
   - PyPI package `voltmon`.
   - Commands `voltmon` (terminal dashboard) and `voltmon-gui` (desktop app).
   - App name "Voltmon" in the app menu.
2. **Install with B:** `pipx install voltmon`, then `voltmon setup`. `setup` installs, with no sudo:
   - the app-menu entry and icon
   - the GNOME top-bar extension, which it then turns on

   `voltmon setup --autostart` also opens the app at login. `voltmon setup --remove` undoes everything. Updates come with `pipx upgrade voltmon`. `install.sh` and `uninstall.sh` stay as an alternative for people who download the code.

   - **Before installing**, `setup` checks for the NVIDIA driver (`nvidia-smi`) and GNOME Shell, and warns clearly if either is missing.
   - **After installing**, `setup` ends with: "Log out and back in once to see Volt in your top bar." Wayland only starts a new extension after a fresh login. The README says the same.
   - **Uninstall order:** the README says to run `voltmon setup --remove` *before* `pipx uninstall voltmon`. If someone does it the other way round, the indicator notices `voltmon` is gone and shows "Voltmon was uninstalled: remove this extension with `gnome-extensions uninstall voltmon@pradeepan-pixel.github.io`" instead of breaking.
3. **The desktop app works after pipx.** pipx hides Ubuntu's GTK (`python3-gi`) from the apps it installs. So `voltmon-gui` uses GTK if it can see it, and otherwise restarts itself on the system Python (`/usr/bin/python3`). If GTK is missing there too, it prints the exact `apt install` line.
4. **Fix the weak points found in the review:**
   - **Process list:** read compute processes from `nvidia-smi --query-compute-apps` (stable CSV output). The printed-table parsing stays only as an extra source for graphics processes, so if NVIDIA changes the table layout, the compute list still works. Do this in both Python and the top bar.
   - **Several GPUs:** Python reads every GPU instead of only the first line. The terminal and app show the first GPU and say "GPU 1 of 2". `voltmon --gpu N` picks another. *(My call: full multi-GPU views wait for v2.)*
   - **Top-bar menu:**
     - "Open nvtop" appears only when nvtop is installed.
     - "Open terminal dashboard" uses whichever terminal is installed: GNOME Terminal, Console (kgx) or Ptyxis.
     - If `voltmon-gui` can't be found, the menu shows a message instead of silently doing nothing.
5. **No NVIDIA GPU or driver:** all three parts show a clear message ("No NVIDIA driver found: Voltmon needs an NVIDIA GPU with its driver installed") instead of an error or blank numbers.
6. **Make it ready for strangers:**
   - README: what it is, screenshots and a GIF of Volt, install, usage, uninstall, "Linux + NVIDIA + GNOME only". **The author writes the "Why I built this" section.**
   - MIT licence.
   - `.gitignore` (no `__pycache__`).
   - Version **1.0.0**.
   - Basic automated tests for the parts that read nvidia-smi output, using saved sample output. They need no GPU to run.
   - One small test that runs the top-bar parsing code (JavaScript, run with `gjs`) against the same sample files.
   - A GitHub Actions check that runs the Python tests on every push.
   - README says "Tested on GNOME 50". `metadata.json` keeps 45–50, which is best effort.
7. **Moving over from the author's own install.** `voltmon setup` notices the old `gpumon@local` extension and `~/.local/bin/gpumon` and offers to remove them, so there aren't two indicators. Settings and today's stats are copied from `~/.config/gpumon/` to `~/.config/voltmon/`.
8. **`PROGRESS.md`** in the repo, updated after every step: what was done, what's next, and which decisions the author made.

## Non-goals (v1)

- Windows or macOS
- AMD or Intel GPUs
- KDE or other desktops
- NVML (NVIDIA's library)
- Ubuntu/Arch/Flatpak packages
- New features
- **Publishing on extensions.gnome.org.** This moves to **v1.1**. In v1.0 the indicator is installed only by `voltmon setup`, so the app and indicator always match. Before the site can be a second route, v1.1 adds:
  - the indicator checks the app's version and asks the user to update if they don't match
  - `setup` skips copying the indicator if the site's copy is already installed

These wait for v2, if people ask (except the GNOME site, planned for v1.1).

## Anti-goals

These would make v1 a failure even if it works:

- The top bar waking a sleeping laptop GPU and draining the battery. The existing check that reads sleep state without waking the GPU must stay.
- An install that needs sudo (apart from the one-time `apt install` for the desktop app's GTK).
- Breaking the author's current setup while moving it over.

## Constraints

- Python 3.10 or newer, with no pip dependencies. The desktop app uses the system's GTK4 through PyGObject.
- GNOME Shell 45 to 50. The author runs 50.1.
- `nvidia-smi` (from the NVIDIA driver) is the only GPU data source.
- The top-bar code (JavaScript) and Python still read the GPU separately. The extension has to stay lightweight and can't call Python cheaply. The two keep the same field list and are tested against the same sample output.

## Approaches considered

| | Approach | Trade-off |
|---|---|---|
| A | Download the code, run `./install.sh` | Works today, but needs git and has no updates. Kept as the fallback. |
| **B** | **`pipx install voltmon` + `voltmon setup`** | **Chosen by the author.** Two commands and easy updates. Needs packaging work, the GTK fix above, and a PyPI account. |
| C | Ubuntu/Arch/Flatpak packages | The most work, and Flatpak can't install a GNOME extension. v2 at the earliest. |

## Decisions made by the author

- The name is **Voltmon**, full name *Visual Overview of Load & Temperature*.
- v1 is Linux only. Windows comes later only if people ask.
- Install with approach B.
- Commits use the GitHub stand-in email, not the real one.
- The author's own text for the README's "Why I built this" (final-year project, 4 GB VRAM, Volt warns so the process can be killed).
- Review fixes approved: log-out note, uninstall order, no-GPU message, GNOME site moved to v1.1, JavaScript test, GitHub Actions, "Tested on GNOME 50".
- The author created the GitHub repo `pradeepan-pixel/GPUmon` (private for now) and does the first push.

## Decisions made by the builder (check these)

- Extension ID `voltmon@pradeepan-pixel.github.io`, the format extensions.gnome.org expects.
- Git commits use the GitHub stand-in address `208491300+pradeepan-pixel@users.noreply.github.com`, set for this repo only. (The author chose to hide their real address; the exact address is the builder's lookup.)
- Version 1.0.0.
- Copyright holder in the licence: "Pradeepan".
- Several GPUs: show the first, label "GPU 1 of N", choose another with `--gpu`.
- Settings move from `~/.config/gpumon/` to `~/.config/voltmon/`.
- The repo can be renamed to `voltmon` on GitHub whenever the author likes. Old links redirect.

## Steps the author does by hand

- Install pipx (`sudo apt install pipx`). It isn't on this machine yet.
- Take the screenshots and the Volt GIF. They need the real desktop.
- Create a PyPI account and run the upload.
- Make the GitHub repo public when ready.
- (v1.1) Submit the extension to extensions.gnome.org.

## Left to the builder

The exact code layout, the test files, the README structure around the author's section, and the wording of messages.
