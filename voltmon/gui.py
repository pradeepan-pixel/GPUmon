"""Voltmon: GTK4 desktop window."""

from __future__ import annotations

import sys
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from . import core  # noqa: E402

try:  # cairo drawing needs python3-gi-cairo; fall back to text graphs without it
    gi.require_foreign("cairo")
    HAVE_CAIRO = True
except (ImportError, AttributeError):
    HAVE_CAIRO = False

APP_ID = "io.github.pradeepan_pixel.Voltmon"
GREEN = (0.463, 0.725, 0.0)
VIOLET = (0.56, 0.42, 0.85)
AMBER = (0.88, 0.63, 0.0)
RED = (0.9, 0.28, 0.3)

CSS = b"""
window { background: #10130e; color: #e9efe2; }
.title { font-size: 18px; font-weight: 700; color: #76b900; }
.dim { color: #9aa58f; }
.section { font-weight: 700; color: #76b900; margin-top: 8px; }
.mono { font-family: monospace; }
progressbar trough { min-height: 12px; background: #23291e; border-radius: 6px; }
progressbar progress { min-height: 12px; border-radius: 6px; background: #76b900; }
progressbar.amber progress { background: #e0a100; }
progressbar.red progress { background: #e5484d; }
.card { background: #171c13; border-radius: 10px; padding: 12px; }
button.kill { background: #3a1416; color: #ff8a8d; }
button.accent { background: #2b3b12; color: #b6f05a; }
"""


def heat_class(frac: float) -> str | None:
    return "red" if frac >= 0.85 else "amber" if frac >= 0.6 else None


class TextGraph(Gtk.Label):
    """Sparkline fallback used when python3-gi-cairo is not installed."""

    def __init__(self, label: str, color, top_fn):
        super().__init__(xalign=0)
        self.label, self.top_fn = label, top_fn
        self.values: list[float] = []
        self.add_css_class("mono")
        r, g, b = (round(c * 255) for c in color)
        self.hex = f"#{r:02x}{g:02x}{b:02x}"

    def queue_draw(self):
        line = core.spark(self.values, self.top_fn(), 48)
        self.set_markup(f'<span foreground="#9aa58f">{self.label:<9}</span>'
                        f'<span foreground="{self.hex}">{GLib.markup_escape_text(line)}</span>')


class Graph(Gtk.DrawingArea):
    def __init__(self, label: str, color, top_fn):
        super().__init__()
        self.label, self.color, self.top_fn = label, color, top_fn
        self.values: list[float] = []
        self.set_content_height(56)
        self.set_hexpand(True)
        self.set_draw_func(self._draw)

    def _draw(self, _area, cr, w, h):
        cr.set_source_rgb(0.09, 0.11, 0.075)
        cr.rectangle(0, 0, w, h)
        cr.fill()
        top = max(1.0, self.top_fn())
        vals = self.values
        if len(vals) > 1:
            step = w / (60 - 1)
            x0 = w - step * (len(vals) - 1)
            cr.move_to(x0, h)
            for i, v in enumerate(vals):
                cr.line_to(x0 + i * step, h - (min(v, top) / top) * (h - 4))
            cr.line_to(x0 + (len(vals) - 1) * step, h)
            cr.close_path()
            cr.set_source_rgba(*self.color, 0.25)
            cr.fill_preserve()
            cr.set_source_rgb(*self.color)
            cr.set_line_width(1.5)
            cr.stroke()
        cr.set_source_rgb(0.6, 0.65, 0.56)
        cr.move_to(6, 14)
        cr.set_font_size(11)
        cr.show_text(self.label)


class Window(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application):
        super().__init__(application=app, title="Voltmon")
        self.set_default_size(560, 820)
        self.hist = core.History(60)
        self.sample: core.Sample | None = None
        self.was_hot = False
        self.interval = 2

        scroller = Gtk.ScrolledWindow()
        self.set_child(scroller)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for m in ("top", "bottom", "start", "end"):
            getattr(root, f"set_margin_{m}")(14)
        scroller.set_child(root)

        self.title = Gtk.Label(label="Reading GPU…", xalign=0)
        self.title.add_css_class("title")
        self.subtitle = Gtk.Label(xalign=0)
        self.subtitle.add_css_class("dim")
        root.append(self.title)
        root.append(self.subtitle)

        card = Gtk.Grid(column_spacing=10, row_spacing=8)
        card.add_css_class("card")
        self.bars: dict[str, tuple[Gtk.ProgressBar, Gtk.Label]] = {}
        for i, name in enumerate(("Load", "VRAM", "Temp", "Power")):
            lab = Gtk.Label(label=name, xalign=0)
            lab.add_css_class("dim")
            bar = Gtk.ProgressBar(hexpand=True, valign=Gtk.Align.CENTER)
            val = Gtk.Label(xalign=1, width_chars=16)
            val.add_css_class("mono")
            card.attach(lab, 0, i, 1, 1)
            card.attach(bar, 1, i, 1, 1)
            card.attach(val, 2, i, 1, 1)
            self.bars[name] = (bar, val)
        self.clocks = Gtk.Label(xalign=0)
        self.clocks.add_css_class("dim")
        card.attach(self.clocks, 0, 4, 3, 1)
        root.append(card)

        Graph_ = Graph if HAVE_CAIRO else TextGraph
        self.g_util = Graph_("Load %", GREEN, lambda: 100)
        self.g_mem = Graph_("VRAM MiB", VIOLET, lambda: self.sample.mem_total if self.sample else 1)
        self.g_temp = Graph_("Temp °C", AMBER, lambda: 100)
        for g in (self.g_util, self.g_mem, self.g_temp):
            root.append(g)

        hdr = Gtk.Box(spacing=8)
        self.proc_title = Gtk.Label(label="Processes", xalign=0, hexpand=True)
        self.proc_title.add_css_class("section")
        hdr.append(self.proc_title)
        refresh = Gtk.Button(label="Refresh")
        refresh.connect("clicked", lambda *_: self.tick())
        hdr.append(refresh)
        root.append(hdr)
        self.proc_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        root.append(self.proc_box)
        self.status = Gtk.Label(xalign=0, wrap=True)
        self.status.add_css_class("dim")
        root.append(self.status)

        ml = Gtk.Label(label="ML tools", xalign=0)
        ml.add_css_class("section")
        root.append(ml)
        self.ml_hint = Gtk.Label(xalign=0)
        self.ml_hint.add_css_class("dim")
        root.append(self.ml_hint)
        row = Gtk.Box(spacing=8)
        self.env_btn = Gtk.Button(label="CUDA / PyTorch check")
        self.env_btn.add_css_class("accent")
        self.env_btn.connect("clicked", self.on_env)
        row.append(self.env_btn)
        self.fit_entry = Gtk.Entry(placeholder_text="model size, e.g. 7 (billions)", hexpand=True)
        self.fit_entry.connect("activate", self.on_fit)
        row.append(self.fit_entry)
        fit_btn = Gtk.Button(label="Will it fit?")
        fit_btn.connect("clicked", self.on_fit)
        row.append(fit_btn)
        root.append(row)
        self.ml_out = Gtk.Label(xalign=0, selectable=True, wrap=True)
        self.ml_out.add_css_class("mono")
        root.append(self.ml_out)

        self.tick()
        GLib.timeout_add_seconds(self.interval, self.tick)

    # ---- data ----
    def tick(self, *_):
        # Don't wake a sleeping GPU while the window just sits in the background.
        if core.gpu_asleep() and not self.is_active():
            self.title.set_label("○  GPU asleep")
            self.subtitle.set_label("Powered off to save battery; wakes when an app needs it")
            self.render_procs([])
            return True
        try:
            samples = core.read_samples()
        except core.NoDriverError as e:
            self.title.set_label(f"✗ {e}")
            self.subtitle.set_label("")
            return True
        except core.GpuError as e:
            self.title.set_label(f"✗ {e}")
            self.subtitle.set_label("Driver module not loaded? Try: sudo modprobe nvidia")
            return True
        s = samples[0]
        label = core.gpu_label(0, len(samples))
        self.sample = s
        self.hist.push(s)
        self.title.set_label(f"{'◉' if s.util > 5 else '○'}  {s.short_name}{f' · {label}' if label else ''}")
        self.subtitle.set_label(f"driver {s.driver} · sm_{s.compute_cap.replace('.', '')} · {s.pstate}")
        for name, frac, text in (
            ("Load", s.util / 100, f"{s.util:.0f}%"),
            ("VRAM", s.mem_frac, f"{s.mem_used:.0f}/{s.mem_total:.0f} MiB"),
            ("Temp", s.temp / 100, f"{s.temp:.0f}°C"),
            ("Power", s.power_frac, f"{s.power:.0f}/{s.power_cap:.0f} W"),
        ):
            bar, val = self.bars[name]
            bar.set_fraction(min(1.0, frac))
            for c in ("amber", "red"):
                bar.remove_css_class(c)
            hc = ("red" if s.temp >= core.HOT_C else "amber" if s.temp >= 70 else None) if name == "Temp" else heat_class(frac)
            if hc:
                bar.add_css_class(hc)
            val.set_label(text)
        self.clocks.set_label(f"Clock  core {s.clock_gr:.0f}/{s.clock_gr_max:.0f} MHz · "
                              f"mem {s.clock_mem:.0f}/{s.clock_mem_max:.0f} MHz")
        self.g_util.values, self.g_mem.values, self.g_temp.values = self.hist.util, self.hist.mem, self.hist.temp
        for g in (self.g_util, self.g_mem, self.g_temp):
            g.queue_draw()
        f16, f4 = core.max_params(s.free_gb)
        self.ml_hint.set_label(f"Free VRAM {s.free_gb:.1f} GB ≈ {f16:.1f}B params fp16 · {f4:.1f}B 4-bit")
        self.render_procs(core.read_procs())
        self.hot_alert(s)
        return True

    def render_procs(self, procs: list[core.Proc]):
        while (child := self.proc_box.get_first_child()) is not None:
            self.proc_box.remove(child)
        self.proc_title.set_label(f"Processes ({len(procs)})")
        if not procs:
            lab = Gtk.Label(label="none: GPU is idle", xalign=0)
            lab.add_css_class("dim")
            self.proc_box.append(lab)
        for p in procs:
            row = Gtk.Box(spacing=8)
            lab = Gtk.Label(xalign=0, hexpand=True, ellipsize=3)
            mib = "" if p.mib is None else f"{p.mib} MiB"
            lab.set_label(f"{p.pid:>7}  {p.kind:<3}  {p.short}   {mib}")
            lab.set_tooltip_text(p.name)
            lab.add_css_class("mono")
            row.append(lab)
            btn = Gtk.Button(label="Kill")
            btn.add_css_class("kill")
            btn.connect("clicked", self.on_kill, p)
            row.append(btn)
            self.proc_box.append(row)

    def hot_alert(self, s: core.Sample):
        if s.temp >= core.HOT_C and not self.was_hot:
            self.was_hot = True
            n = Gio.Notification.new("GPU is hot")
            n.set_body(f"{s.temp:.0f}°C at {s.util:.0f}% load, {s.power:.0f} W")
            self.get_application().send_notification("hot", n)
        elif s.temp < core.HOT_C - 5:
            self.was_hot = False

    # ---- actions ----
    def on_kill(self, _btn, p: core.Proc):
        dlg = Gtk.AlertDialog(message=f"Stop {p.short} (PID {p.pid})?",
                              detail=p.name, buttons=["Cancel", "Stop", "Force kill"],
                              cancel_button=0, default_button=1)

        def done(d, res):
            try:
                choice = d.choose_finish(res)
            except GLib.Error:
                return
            if choice in (1, 2):
                self.status.set_label(core.kill(p.pid, force=choice == 2))
                GLib.timeout_add(800, lambda: (self.tick(), False)[1])

        dlg.choose(self, None, done)

    def on_env(self, _btn):
        self.env_btn.set_sensitive(False)
        self.env_btn.set_label("Checking…")

        def work():
            text = core.env_check()
            GLib.idle_add(finish, text)

        def finish(text):
            self.ml_out.set_label(text)
            self.env_btn.set_sensitive(True)
            self.env_btn.set_label("CUDA / PyTorch check")
            return False

        threading.Thread(target=work, daemon=True).start()

    def on_fit(self, *_):
        try:
            b = float(self.fit_entry.get_text())
        except ValueError:
            self.ml_out.set_label("Type a number, e.g. 7 for a 7B model")
            return
        vram = (self.sample.mem_total if self.sample else 4096) / 1024
        rows = [f"{b:g}B params on {vram:.0f} GB VRAM (inference, rough):"]
        rows += [f"{label:<10} ~{gb:5.1f} GB  {'✓ fits' if ok else '✗ too big'}"
                 for label, gb, ok in core.fit_table(b, vram)]
        self.ml_out.set_label("\n".join(rows))


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        win = self.props.active_window
        if win is None:
            prov = Gtk.CssProvider()
            prov.load_from_data(CSS)
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            win = Window(self)
        win.present()


def main() -> int:
    return App().run([sys.argv[0]])


if __name__ == "__main__":
    sys.exit(main())
