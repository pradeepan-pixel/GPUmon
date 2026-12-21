"""voltmon: full-screen terminal GPU dashboard (no extra dependencies, uses curses)."""

from __future__ import annotations

import argparse
import curses
import sys
import time

from . import core

HELP = "↑/↓ select   k kill   K force-kill   e CUDA/PyTorch check   f fit calc   +/- speed   q quit"
FAN = "◐◓◑◒"


def _bar(win, y, x, label, frac, width, value, color):
    width = max(6, width)
    filled = round(min(1.0, max(0.0, frac)) * width)
    win.addstr(y, x, f"{label:<6}", curses.A_DIM)
    win.addstr("█" * filled, color)
    win.addstr("░" * (width - filled), curses.A_DIM)
    win.addstr(f" {value}")


def _heat(frac, c):
    return c["red"] if frac >= 0.85 else c["amber"] if frac >= 0.6 else c["green"]


def _prompt(stdscr, text):
    h, w = stdscr.getmaxyx()
    curses.echo()
    curses.curs_set(1)
    stdscr.move(h - 1, 0)
    stdscr.clrtoeol()
    stdscr.addstr(h - 1, 0, text[: w - 1])
    stdscr.refresh()
    try:
        ans = stdscr.getstr(h - 1, min(len(text), w - 2), 20).decode()
    finally:
        curses.noecho()
        curses.curs_set(0)
    return ans.strip()


def run(stdscr, interval: float, gpu: int = 0):
    curses.curs_set(0)
    curses.use_default_colors()
    curses.init_pair(1, 118, -1) if curses.COLORS >= 256 else curses.init_pair(1, curses.COLOR_GREEN, -1)
    curses.init_pair(2, curses.COLOR_YELLOW, -1)
    curses.init_pair(3, curses.COLOR_RED, -1)
    curses.init_pair(4, curses.COLOR_MAGENTA, -1)
    c = {
        "green": curses.color_pair(1),
        "amber": curses.color_pair(2),
        "red": curses.color_pair(3),
        "violet": curses.color_pair(4),
    }
    stdscr.timeout(100)

    hist = core.History(200)
    sample: core.Sample | None = None
    error: str | None = None
    no_driver = False
    label = ""
    procs: list[core.Proc] = []
    sel = 0
    msg = ""
    extra: list[str] = []
    frame = 0
    last = 0.0

    while True:
        now = time.time()
        if now - last >= interval:
            last = now
            try:
                samples = core.read_samples()
                sample = core.pick_gpu(samples, gpu)
                label = core.gpu_label(gpu, len(samples))
                error = None
                hist.push(sample)
                procs = core.read_procs()
            except core.NoDriverError as e:
                error, sample, no_driver = str(e), None, True
            except core.GpuError as e:
                error, sample, no_driver = str(e), None, False
            frame += 1

        stdscr.erase()
        h, w = stdscr.getmaxyx()
        bw = max(10, min(60, w - 24))
        y = 0
        try:
            if sample is None:
                stdscr.addstr(0, 0, f"✗ {error or 'reading GPU…'}", c["red"])
                if not no_driver:
                    stdscr.addstr(1, 0, "Driver module not loaded? Try: sudo modprobe nvidia", curses.A_DIM)
            else:
                s = sample
                icon = FAN[frame % 4] if s.util > 5 else "·"
                stdscr.addstr(y, 0, f" {icon} {s.short_name}", c["green"] | curses.A_BOLD)
                if label:
                    stdscr.addstr(f"  {label}", c["green"])
                stdscr.addstr(f"   driver {s.driver} · sm_{s.compute_cap.replace('.', '')} · {s.pstate}"
                              f" · every {interval:g}s", curses.A_DIM)
                y += 2
                _bar(stdscr, y, 1, "Load", s.util / 100, bw, f"{s.util:.0f}%", _heat(s.util / 100, c)); y += 1
                _bar(stdscr, y, 1, "VRAM", s.mem_frac, bw, f"{s.mem_used:.0f}/{s.mem_total:.0f} MiB", _heat(s.mem_frac, c)); y += 1
                tcol = c["red"] if s.temp >= core.HOT_C else c["amber"] if s.temp >= 70 else c["green"]
                _bar(stdscr, y, 1, "Temp", s.temp / 100, bw, f"{s.temp:.0f}°C", tcol); y += 1
                _bar(stdscr, y, 1, "Power", s.power_frac, bw, f"{s.power:.0f}/{s.power_cap:.0f} W", _heat(s.power_frac, c)); y += 1
                stdscr.addstr(y, 1, f"Clock  core {s.clock_gr:.0f}/{s.clock_gr_max:.0f} MHz · "
                                    f"mem {s.clock_mem:.0f}/{s.clock_mem_max:.0f} MHz", curses.A_DIM); y += 2

                sw = max(10, w - 10)
                for row, vals, top, col in (("Load", hist.util, 100, c["green"]),
                                            ("VRAM", hist.mem, s.mem_total, c["violet"]),
                                            ("Temp", hist.temp, 100, tcol)):
                    stdscr.addstr(y, 1, f"{row:<6}", curses.A_DIM)
                    stdscr.addstr(core.spark(vals, top, sw - 1), col); y += 1
                y += 1

                stdscr.addstr(y, 1, f"Processes ({len(procs)})", c["green"] | curses.A_BOLD); y += 1
                sel = min(sel, max(0, len(procs) - 1))
                if not procs:
                    stdscr.addstr(y, 3, "none: GPU is idle", curses.A_DIM); y += 1
                for i, p in enumerate(procs):
                    if y >= h - 8:
                        break
                    attr = curses.A_REVERSE if i == sel else 0
                    mib = "" if p.mib is None else f"{p.mib} MiB"
                    line = f" {p.pid:>7}  {p.kind:<3} {p.short[: max(8, w - 30)]:<{max(8, min(40, w - 30))}} {mib:>8}"
                    stdscr.addstr(y, 1, line[: w - 2], attr | (c["green"] if "C" in p.kind else 0)); y += 1
                y += 1

                f16, f4 = core.max_params(s.free_gb)
                stdscr.addstr(y, 1, "ML", c["green"] | curses.A_BOLD)
                stdscr.addstr(f"  free {s.free_gb:.1f} GB ≈ {f16:.1f}B params fp16 · {f4:.1f}B 4-bit", curses.A_DIM); y += 1
                for line in extra:
                    if y >= h - 2:
                        break
                    col = c["green"] if ("True" in line or "TFLOP" in line or "fits" in line) else \
                        c["amber"] if ("False" in line or "not installed" in line or "too big" in line) else curses.A_DIM
                    stdscr.addstr(y, 3, line[: w - 4], col); y += 1

            if msg:
                stdscr.addstr(h - 2, 0, msg[: w - 1], c["amber"])
            stdscr.addstr(h - 1, 0, HELP[: w - 1], curses.A_DIM)
        except curses.error:
            pass  # terminal too small for everything; draw what fits
        stdscr.refresh()

        ch = stdscr.getch()
        if ch in (ord("q"), 27):
            return
        if ch == curses.KEY_UP:
            sel = max(0, sel - 1)
        elif ch == curses.KEY_DOWN:
            sel = min(max(0, len(procs) - 1), sel + 1)
        elif ch in (ord("+"), ord("=")):
            interval = max(0.5, interval / 2)
        elif ch == ord("-"):
            interval = min(30.0, interval * 2)
        elif ch in (ord("k"), ord("K")) and procs:
            p = procs[sel]
            force = ch == ord("K")
            ans = _prompt(stdscr, f"{'FORCE ' if force else ''}kill {p.short} (PID {p.pid})? [y/N] ")
            msg = core.kill(p.pid, force) if ans.lower().startswith("y") else "Cancelled"
            last = 0
        elif ch == ord("e"):
            stdscr.addstr(h - 2, 0, "Running CUDA/PyTorch check…"[: w - 1], c["green"])
            stdscr.refresh()
            extra = core.env_check().splitlines()
        elif ch == ord("f"):
            ans = _prompt(stdscr, "Model size in billions of params (e.g. 7): ")
            try:
                b = float(ans)
                vram = (sample.mem_total if sample else 4096) / 1024
                extra = [f"{b:g}B on {vram:.0f} GB (inference, rough):"] + [
                    f"{prec:<10} ~{gb:5.1f} GB  {'✓ fits' if ok else '✗ too big'}"
                    for prec, gb, ok in core.fit_table(b, vram)
                ]
            except ValueError:
                msg = "Not a number"


class _BadGpu(core.GpuError):
    """--gpu names a GPU this computer doesn't have."""


def _pick(gpu: int) -> tuple[core.Sample, str]:
    samples = core.read_samples()
    try:
        return core.pick_gpu(samples, gpu), core.gpu_label(gpu, len(samples))
    except core.GpuError as e:
        raise _BadGpu(str(e)) from e


def snapshot(gpu: int = 0) -> int:
    try:
        s, label = _pick(gpu)
    except _BadGpu as e:
        print(e, file=sys.stderr)
        return 2
    except core.NoDriverError as e:
        print(e, file=sys.stderr)
        return 1
    except core.GpuError as e:
        print(f"GPU error: {e}", file=sys.stderr)
        return 1
    if label:
        print(label)
    print(f"{s.short_name} · driver {s.driver} · sm_{s.compute_cap.replace('.', '')} · {s.pstate}")
    print(f"load {s.util:.0f}% · VRAM {s.mem_used:.0f}/{s.mem_total:.0f} MiB · {s.temp:.0f}°C · "
          f"{s.power:.1f}/{s.power_cap:.0f} W")
    for p in core.read_procs():
        print(f"  {p.pid:>7} {p.kind:<3} {p.short}  {'' if p.mib is None else f'{p.mib} MiB'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="voltmon", description="NVIDIA GPU dashboard")
    ap.add_argument("-i", "--interval", type=float, default=2.0, help="seconds between readings (default 2)")
    ap.add_argument("--snap", action="store_true", help="print one reading and exit")
    ap.add_argument("--env", action="store_true", help="print the CUDA/PyTorch check and exit")
    ap.add_argument("--fit", type=float, metavar="B", help="will a B-billion-param model fit?")
    ap.add_argument("--gpu", type=int, default=0, metavar="N", help="which GPU to show, counting from 0 (default 0)")
    ap.add_argument("--gui", action="store_true", help="open the desktop window instead")
    a = ap.parse_args(argv)
    if a.snap:
        return snapshot(a.gpu)
    if a.env:
        print(core.env_check())
        return 0
    if a.fit is not None:
        try:
            vram = _pick(a.gpu)[0].mem_total / 1024
        except _BadGpu as e:
            print(e, file=sys.stderr)
            return 2
        except core.GpuError:
            vram = 4.0
        for label, gb, ok in core.fit_table(a.fit, vram):
            print(f"{label:<10} ~{gb:5.1f} GB  {'✓ fits' if ok else '✗ too big'}  (VRAM {vram:.0f} GB)")
        return 0
    if a.gui:
        if a.gpu != 0:
            print("--gpu works with the terminal dashboard only; the window always shows the first GPU", file=sys.stderr)
            return 2
        from .launch import gui_main
        return gui_main()
    try:
        _pick(a.gpu)
    except _BadGpu as e:
        print(e, file=sys.stderr)
        return 2
    except core.GpuError:
        pass  # the dashboard shows the error itself
    curses.wrapper(run, a.interval, a.gpu)
    return 0


if __name__ == "__main__":
    sys.exit(main())
