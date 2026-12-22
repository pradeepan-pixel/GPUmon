# Voltmon

**Voltmon: Visual Overview of Load & Temperature**

*Your NVIDIA GPU at a glance, right in the GNOME top bar, with Volt walking along the bottom of your screen.*

![Voltmon in the GNOME top bar at 100% load](https://raw.githubusercontent.com/pradeepan-pixel/GPUmon/main/docs/images/topbar.png)

![Volt announcing a new GPU job and walking along the bottom of the screen](https://raw.githubusercontent.com/pradeepan-pixel/GPUmon/main/docs/images/volt.gif)

## Why I built this

I built Voltmon to monitor my final-year project, which runs machine-learning models. My laptop's GPU has only 4 GB of VRAM, so I needed a quick way to check whether a model's parameters would fit before running it, and to keep an eye on the GPU's load and temperature while it works.

Volt, the little bot that walks along the bottom of my screen, warns me when the GPU is running hot or its VRAM is almost full, so I can kill the process right away.

## What you get

- **Top-bar indicator.** GPU load and temperature are always visible, for example `37% | 62°`. Click it for:
  - VRAM, power and clock speeds, with short history graphs
  - the processes using the GPU, with Stop and Force kill
  - how big a model fits in your free VRAM
- **Volt.** A small companion that walks along the bottom of your screen and tells you when:
  - the GPU is hot
  - VRAM is almost full
  - a long GPU job has finished
  - you're on battery with a busy GPU

  Volt also reminds you to drink water, rest your eyes and stretch, and has a 25-minute focus timer. Each of these can be switched off in the menu.
- **Terminal dashboard** (`voltmon`). A full-screen live view with bars, graphs and a process list you can kill from.
- **Window** (`voltmon-gui`). The same information as a desktop app.
- **ML helpers:**
  - `voltmon --fit 7`: will a 7-billion-parameter model fit?
  - `voltmon --env`: is CUDA/PyTorch set up correctly?
- **Battery-friendly.** On laptops it never wakes a sleeping GPU just to show numbers.

<table>
  <tr>
    <td align="center"><img src="https://raw.githubusercontent.com/pradeepan-pixel/GPUmon/main/docs/images/menu.png" alt="The top-bar menu" width="300"><br>The top-bar menu</td>
    <td align="center"><img src="https://raw.githubusercontent.com/pradeepan-pixel/GPUmon/main/docs/images/window.png" alt="The Voltmon window" width="380"><br>The window, with "Will it fit?"</td>
  </tr>
</table>

## Requirements

- Linux with an **NVIDIA GPU** and the NVIDIA driver (`nvidia-smi` must work)
- **GNOME Shell** for the top-bar indicator. Tested on GNOME 50; 45–49 should work but are untested. The terminal dashboard and window work on any desktop.
- Python 3.10 or newer
- For the window only, GTK 4 for Python (see the table below)

Windows, macOS and AMD/Intel GPUs are not supported yet.

## Install

**1. Install pipx** (and GTK 4 for Python, for the window) with your distro's package manager:

| Distro | Command |
|---|---|
| Ubuntu, Debian, Linux Mint, Pop!_OS | `sudo apt install pipx python3-gi gir1.2-gtk-4.0` |
| Fedora | `sudo dnf install pipx python3-gobject gtk4` |
| Arch, Manjaro, EndeavourOS | `sudo pacman -S python-pipx python-gobject gtk4` |

**2. Install Voltmon:**

```bash
pipx ensurepath          # once, then open a new terminal
pipx install voltmon
voltmon setup            # add --autostart to open the window at login (--no-autostart turns it off)
```

Then **log out and back in once**. GNOME only starts a new top-bar extension after a fresh login.

`voltmon setup` installs, in your home folder (no sudo):
- the top-bar extension
- "Voltmon" in your app menu
- the icon

If you used the earlier gpumon version, it offers to remove it and moves your settings over.

## Update

```bash
pipx upgrade voltmon
voltmon setup
```

## Uninstall

Do it **in this order**:

```bash
voltmon setup --remove
pipx uninstall voltmon
```

Your settings stay in `~/.config/voltmon`. Delete that folder to remove them too.

If you installed the top bar from extensions.gnome.org, `voltmon setup` never touches it: GNOME
keeps it updated, and you remove it in Extension Manager.

## Usage

| Command | What it does |
|---|---|
| `voltmon` | Terminal dashboard |
| `voltmon --snap` | Print one reading and exit |
| `voltmon --fit 7` | Will a 7B-parameter model fit in your VRAM? |
| `voltmon --env` | CUDA / PyTorch check |
| `voltmon --gpu 1` | Show the second GPU (counting from 0) |
| `voltmon -i 1` | Refresh every second (default 2) |
| `voltmon-gui` | Open the window |
| `voltmon setup --autostart` / `--no-autostart` | Open the window at login, or stop doing so |
| Top bar: click | Menu with details, processes and Volt's settings |
| Top bar: middle-click | Open the window |

Keys in the terminal dashboard:

| Key | Action |
|---|---|
| ↑ / ↓ | Select a process |
| k / K | Stop / force-kill the selected process (asks first) |
| e | CUDA / PyTorch check |
| f | Will a model fit? |
| + / - | Faster / slower refresh |
| q | Quit |

## Install from source

```bash
git clone https://github.com/pradeepan-pixel/GPUmon.git
cd GPUmon
./install.sh             # uses pipx if you have it
```

`./uninstall.sh` removes it again.

## Licence

MIT. See [LICENSE](https://github.com/pradeepan-pixel/GPUmon/blob/main/LICENSE).
