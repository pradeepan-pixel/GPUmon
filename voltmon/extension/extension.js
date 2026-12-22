import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import St from 'gi://St';
import Clutter from 'gi://Clutter';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {Roamer} from './roamer.js';
import {QUERY, NO_DRIVER_MSG, parseGpuCsv, parseComputeApps, parseProcTable, mergeProcs, gpuLabel, versionNote} from './parse.js';

const SETTINGS_PATH = GLib.build_filenamev([GLib.get_user_config_dir(), 'voltmon', 'settings.json']);
const PATHS_PATH = GLib.build_filenamev([GLib.get_user_config_dir(), 'voltmon', 'paths.json']);
const APP_MISSING_MSG = 'The window and terminal dashboard need the Voltmon app: pipx install voltmon && voltmon setup';
const SETUP_MARK = '.voltmon-setup'; // voltmon setup puts this file in the copies it installs
const TERMINALS = ['gnome-terminal', 'ptyxis', 'kgx'];
const JOB_MIN_BUSY_S = 120; // a "job finished" alert needs at least this much busy time first

function loadSettings() {
    const def = {roam: true, remind: true};
    try {
        const [ok, bytes] = GLib.file_get_contents(SETTINGS_PATH);
        return ok ? {...def, ...JSON.parse(new TextDecoder().decode(bytes))} : def;
    } catch {
        return def;
    }
}

const STATS_PATH = GLib.build_filenamev([GLib.get_user_config_dir(), 'voltmon', 'stats.json']);
const today = () => GLib.DateTime.new_now_local().format('%Y-%m-%d');

function loadStats() {
    const fresh = {day: today(), busyS: 0, peakTemp: 0, peakVram: 0};
    try {
        const [ok, bytes] = GLib.file_get_contents(STATS_PATH);
        const st = ok ? JSON.parse(new TextDecoder().decode(bytes)) : null;
        return st && st.day === fresh.day ? {...fresh, ...st} : fresh;
    } catch {
        return fresh;
    }
}

function saveStats(st) {
    try {
        GLib.mkdir_with_parents(GLib.path_get_dirname(STATS_PATH), 0o755);
        GLib.file_set_contents(STATS_PATH, JSON.stringify(st));
    } catch {}
}

// The mains adapter in sysfs, to know when we run on battery.
function findMains() {
    const base = '/sys/class/power_supply';
    try {
        const en = Gio.File.new_for_path(base).enumerate_children('standard::name', 0, null);
        let info;
        while ((info = en.next_file(null)) !== null) {
            const dir = `${base}/${info.get_name()}`;
            if (readText(`${dir}/type`) === 'Mains') return dir;
        }
    } catch {}
    return null;
}

const fmtDur = s => (s >= 3600 ? `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m` : `${Math.floor(s / 60)}m`);

function saveSettings(settings) {
    try {
        GLib.mkdir_with_parents(GLib.path_get_dirname(SETTINGS_PATH), 0o755);
        GLib.file_set_contents(SETTINGS_PATH, JSON.stringify(settings));
    } catch (e) {
        console.error(`voltmon: could not save settings: ${e}`);
    }
}

const FAST_S = 2;        // menu open
const SLOW_S = 3;        // top bar: free sysfs check; nvidia-smi only when the GPU is awake
const IDLE_SMI_S = 30;   // awake but idle: read rarely so it can power down
const HIST = 30;
const HOT_C = 80;
const BAR = 16;

const GREEN = '#76b900';
const VIOLET = '#9e7af2';
const AMBER = '#e0a100';
const RED = '#e5484d';
const DIM = '#5b6352';

const heat = f => (f >= 0.85 ? RED : f >= 0.6 ? AMBER : GREEN);
const tempHeat = t => (t >= HOT_C ? RED : t >= 70 ? AMBER : GREEN);
const rgba = (hex, a) => `rgba(${parseInt(hex.slice(1, 3), 16)},${parseInt(hex.slice(3, 5), 16)},${parseInt(hex.slice(5, 7), 16)},${a})`;
const esc = s => GLib.markup_escape_text(String(s), -1);

const SPARK = '▁▂▃▄▅▆▇█';
const spark = (values, top, width) => values.slice(-width)
    .map(v => SPARK[Math.min(7, Math.max(0, Math.round((v / Math.max(1, top)) * 7)))]).join('')
    .padStart(width, ' ');

function barMarkup(frac, color) {
    const n = Math.round(Math.max(0, Math.min(1, frac)) * BAR);
    return `<span foreground="${color}">${'█'.repeat(n)}</span><span foreground="${DIM}">${'░'.repeat(BAR - n)}</span>`;
}

// Runs a program and waits for it. Cancelling `cancellable` (disable() does) stops it.
function run(argv, cancellable) {
    return new Promise(resolve => {
        if (cancellable.is_cancelled()) {
            resolve({ok: false, out: '', err: 'cancelled'});
            return;
        }
        try {
            const p = Gio.Subprocess.new(argv,
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE);
            const cancelId = cancellable.connect('cancelled', () => p.force_exit());
            p.communicate_utf8_async(null, cancellable, (proc, res) => {
                cancellable.disconnect(cancelId);
                try {
                    const [, out, err] = proc.communicate_utf8_finish(res);
                    resolve({ok: proc.get_successful(), out: out ?? '', err: err ?? ''});
                } catch (e) {
                    resolve({ok: false, out: '', err: String(e)});
                }
            });
        } catch (e) {
            // The program itself is missing (e.g. nvidia-smi without the NVIDIA driver)
            const missing = e instanceof GLib.Error && e.matches(GLib.spawn_error_quark(), GLib.SpawnError.NOENT);
            resolve({ok: false, missing, out: '', err: String(e)});
        }
    });
}

function readText(path) {
    try {
        const [ok, bytes] = GLib.file_get_contents(path);
        return ok ? new TextDecoder().decode(bytes).trim() : null;
    } catch {
        return null;
    }
}

function findNvidiaSysfs() {
    const base = '/sys/bus/pci/devices';
    try {
        const en = Gio.File.new_for_path(base).enumerate_children('standard::name', 0, null);
        let info;
        while ((info = en.next_file(null)) !== null) {
            const dir = `${base}/${info.get_name()}`;
            if (readText(`${dir}/vendor`) === '0x10de' && (readText(`${dir}/class`) ?? '').startsWith('0x03'))
                return dir;
        }
    } catch {}
    return null;
}

// The installed voltmon programs, from the paths `voltmon setup` wrote, else from PATH.
// null means the app is not installed (or was uninstalled) and only this extension is here.
function findVoltmon() {
    const usable = path => (path && GLib.file_test(path, GLib.FileTest.IS_EXECUTABLE) ? path : null);
    try {
        const cfg = JSON.parse(readText(PATHS_PATH) ?? 'null');
        if (cfg && usable(cfg.gui) && usable(cfg.cli)) return {gui: cfg.gui, cli: cfg.cli, version: cfg.version};
    } catch {}
    const local = name => GLib.build_filenamev([GLib.get_home_dir(), '.local', 'bin', name]);
    const gui = usable(GLib.find_program_in_path('voltmon-gui')) ?? usable(local('voltmon-gui'));
    const cli = usable(GLib.find_program_in_path('voltmon')) ?? usable(local('voltmon'));
    return gui && cli ? {gui, cli} : null;
}

// A non-clickable standard menu row whose label takes Pango markup.
function infoRow(styleClass) {
    const item = new PopupMenu.PopupMenuItem('', {reactive: false, can_focus: false});
    item.label.add_style_class_name(styleClass);
    return {
        item,
        set(markup) {
            item.label.clutter_text.set_markup(markup);
        },
    };
}

export default class VoltmonExtension extends Extension {
    enable() {
        this._timeouts = new Set(); // one-shot timeouts, all removed in disable()
        this._cancellable = new Gio.Cancellable(); // stops running programs in disable()
        this._hist = {util: [], mem: [], temp: []};
        this._menuOpen = false;
        this._wasHot = false;
        this._wasVramFull = false;
        this._busy = false;
        this._lastSmi = 0;
        this._lastIdle = false;
        this._sysfs = findNvidiaSysfs();
        this._prime = '';
        this._snapshot = null;
        this._procKey = '';
        this._busySince = 0;
        this._settings = loadSettings();
        this._stats = loadStats();
        this._lastStatSave = 0;
        this._lastReadAt = 0;
        this._mains = findMains();
        this._warnedBattery = false;
        this._knownPids = null; // null until the first read, so existing jobs are not announced
        run(['prime-select', 'query'], this._cancellable).then(r => { this._prime = r.ok ? r.out.trim() : ''; });

        // ---------- top bar pill ----------
        this._button = new PanelMenu.Button(0.0, 'Voltmon', false);
        const pill = new St.BoxLayout({style_class: 'gpumon-pill', y_align: Clutter.ActorAlign.CENTER});
        this._pill = pill;
        this._frames = {};
        for (const f of ['idle', 'blink', 'work', 'hot', 'sleep'])
            this._frames[f] = new Gio.FileIcon({file: Gio.File.new_for_path(`${this.path}/volt-${f}.svg`)});
        this._icon = new St.Icon({gicon: this._frames.idle, style_class: 'gpumon-icon',
            y_align: Clutter.ActorAlign.CENTER});
        this._mood = 'idle';
        this._util = 0;
        this._animStep = 0;
        this._mini = new St.Label({text: '', style_class: 'gpumon-mini', y_align: Clutter.ActorAlign.CENTER});
        this._utilLabel = new St.Label({text: '–', style_class: 'gpumon-num', y_align: Clutter.ActorAlign.CENTER});
        this._dot = new St.Label({text: '|', style_class: 'gpumon-dot', y_align: Clutter.ActorAlign.CENTER});
        this._tempLabel = new St.Label({text: '', style_class: 'gpumon-num gpumon-temp', y_align: Clutter.ActorAlign.CENTER});
        for (const w of [this._icon, this._mini, this._utilLabel, this._dot, this._tempLabel])
            pill.add_child(w);
        this._button.add_child(pill);

        this._button.connect('button-press-event', (_a, ev) => {
            if (ev.get_button() === 2) { // middle click: open the full app
                this._openApp();
                return Clutter.EVENT_STOP;
            }
            return Clutter.EVENT_PROPAGATE;
        });

        // ---------- dropdown: standard menu rows only ----------
        const menu = this._button.menu;
        this._head = infoRow('gpumon-title');
        this._sub = infoRow('gpumon-sub');
        menu.addMenuItem(this._head.item);
        menu.addMenuItem(this._sub.item);
        this._voltLine = infoRow('gpumon-volt');
        menu.addMenuItem(this._voltLine.item);
        menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());

        this._rows = {};
        for (const k of ['load', 'vram', 'temp', 'power']) {
            this._rows[k] = infoRow('gpumon-mono');
            menu.addMenuItem(this._rows[k].item);
        }
        this._clock = infoRow('gpumon-sub');
        menu.addMenuItem(this._clock.item);

        menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem('History'));
        this._sparks = {};
        for (const k of ['util', 'mem', 'temp']) {
            this._sparks[k] = infoRow('gpumon-mono');
            menu.addMenuItem(this._sparks[k].item);
        }
        this._ml = infoRow('gpumon-sub');
        menu.addMenuItem(this._ml.item);
        this._today = infoRow('gpumon-sub');
        menu.addMenuItem(this._today.item);

        menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem('Processes'));
        this._procSection = new PopupMenu.PopupMenuSection();
        menu.addMenuItem(this._procSection);

        menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem('Volt'));
        const roamSwitch = new PopupMenu.PopupSwitchMenuItem('Volt walks around the screen', this._settings.roam);
        roamSwitch.connect('toggled', (_i, on) => {
            this._settings.roam = on;
            saveSettings(this._settings);
            this._roamer?.setRoaming(on);
        });
        menu.addMenuItem(roamSwitch);
        const remindSwitch = new PopupMenu.PopupSwitchMenuItem('Water, eyes and stretch reminders', this._settings.remind);
        remindSwitch.connect('toggled', (_i, on) => {
            this._settings.remind = on;
            saveSettings(this._settings);
            this._roamer?.setReminders(on);
        });
        menu.addMenuItem(remindSwitch);
        this._focusItem = new PopupMenu.PopupMenuItem('Start a 25 min focus session');
        this._focusItem.connect('activate', () => {
            if (!this._roamer) return;
            if (this._roamer.focusing) this._roamer.stopFocus();
            else this._roamer.startFocus();
        });
        menu.addMenuItem(this._focusItem);

        menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this._appRow = infoRow('gpumon-sub');
        menu.addMenuItem(this._appRow.item);
        this._updateAppRow();
        const action = (label, cb) => {
            const it = new PopupMenu.PopupMenuItem(label);
            it.connect('activate', cb);
            menu.addMenuItem(it);
        };
        action('Open Voltmon app', () => this._openApp());
        action('Open terminal dashboard', () => {
            const app = findVoltmon();
            if (app) this._openTerminal(app.cli);
            else Main.notify('Voltmon', APP_MISSING_MSG);
        });
        if (GLib.find_program_in_path('nvtop'))
            action('Open nvtop', () => this._openTerminal('nvtop'));
        action('Copy stats to clipboard', () => {
            St.Clipboard.get_default().set_text(St.ClipboardType.CLIPBOARD, this._snapshot ?? 'no data');
            Main.notify('Voltmon', 'Stats copied to clipboard');
        });

        this._head.set('<b>Reading GPU…</b>');
        menu.connect('open-state-changed', (_m, isOpen) => {
            this._menuOpen = isOpen;
            if (isOpen) {
                this._updateAppRow();
                this._focusItem.label.text = this._roamer?.focusing ? 'Stop the focus session' : 'Start a 25 min focus session';
                this._today.set(this._todayMarkup());
                this._procKey = ''; // rebuild the list fresh on open
                this._tick();
            }
            this._schedule();
        });

        Main.panel.addToStatusArea(this.uuid, this._button);
        try {
            this._roamer = new Roamer(this, {onOpenApp: () => this._openApp()});
            this._roamer.setRoaming(this._settings.roam);
            this._roamer.setReminders(this._settings.remind);
            this._greetTimer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 8, () => {
                this._greetTimer = null;
                this._greet();
                return GLib.SOURCE_REMOVE;
            });
        } catch (e) {
            console.error(`voltmon: Volt could not start: ${e}`);
            this._roamer = null;
        }
        this._schedule();
        this._tick();
        this._animate();
    }

    disable() {
        if (this._timer) GLib.source_remove(this._timer);
        this._timer = null;
        if (this._anim) GLib.source_remove(this._anim);
        this._anim = null;
        if (this._greetTimer) GLib.source_remove(this._greetTimer);
        this._greetTimer = null;
        for (const id of this._timeouts) GLib.source_remove(id);
        this._timeouts = null;
        this._cancellable.cancel();
        this._cancellable = null;
        if (this._stats) saveStats(this._stats);
        this._roamer?.destroy();
        this._roamer = null;
        this._button?.destroy();
        this._button = null;
        // destroying the menu may have fired open-state-changed and rescheduled the timer
        if (this._timer) GLib.source_remove(this._timer);
        this._timer = null;
        this._pill = null;
        this._icon = null;
        this._procSection = null;
        this._appRow = null;
        this._utilLabel = null;
        this._tempLabel = null;
        this._dot = null;
        this._frames = null;
        this._head = null;
        this._sub = null;
        this._clock = null;
        this._rows = null;
        this._sparks = null;
        this._mini = null;
        this._ml = null;
        this._today = null;
        this._voltLine = null;
        this._focusItem = null;
        this._settings = null;
        this._stats = null;
        this._hist = null;
        this._mains = null;
        this._sysfs = null;
    }

    // The menu line about the app: how to get it, or that it and the top bar need updating.
    _updateAppRow() {
        const app = findVoltmon();
        const fromSetup = GLib.file_test(GLib.build_filenamev([this.path, SETUP_MARK]), GLib.FileTest.EXISTS);
        const note = app ? versionNote(this.metadata['version-name'], app.version, fromSetup) : APP_MISSING_MSG;
        this._appRow.item.visible = note !== null;
        if (note) this._appRow.set(esc(note));
    }

    // Run fn once after ms, unless the extension is disabled first.
    _later(ms, fn) {
        const id = GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
            this._timeouts.delete(id);
            fn();
            return GLib.SOURCE_REMOVE;
        });
        this._timeouts.add(id);
    }

    _greet() {
        if (!this._roamer || !this._settings.roam) return;
        const h = GLib.DateTime.new_now_local().get_hour();
        const hi = h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
        const gpu = this._mood === 'sleep' ? 'The GPU is asleep, saving battery.'
            : this._snapshot ? `The GPU is ready, ${this._util.toFixed(0)}% load right now.` : 'Let me check on the GPU.';
        const day = this._stats.busyS > 60 ? ` It has worked ${fmtDur(this._stats.busyS)} today.` : '';
        this._roamer.say('hello', `${hi}! I am Volt. ${gpu}${day}`, [['Hi Volt', () => {}, true]]);
    }

    _todayMarkup() {
        const st = this._stats;
        return `today  busy <b>${fmtDur(st.busyS)}</b>  ·  peak <b>${st.peakTemp}</b>°C  ·  peak VRAM <b>${st.peakVram}</b> MiB`;
    }

    _trackStats(util, temp, used, now) {
        if (this._stats.day !== today()) this._stats = {day: today(), busyS: 0, peakTemp: 0, peakVram: 0};
        if (this._lastReadAt && util >= 15) this._stats.busyS += Math.min(60, now - this._lastReadAt);
        this._lastReadAt = now;
        this._stats.peakTemp = Math.max(this._stats.peakTemp, Math.round(temp));
        this._stats.peakVram = Math.max(this._stats.peakVram, Math.round(used));
        if (now - this._lastStatSave > 60) {
            this._lastStatSave = now;
            saveStats(this._stats);
        }
    }

    _batteryCheck(util) {
        if (!this._mains) return;
        const onBattery = readText(`${this._mains}/online`) === '0';
        if (onBattery && util >= 40 && !this._warnedBattery) {
            this._warnedBattery = true;
            this._alert('battery', 'GPU on battery',
                `You are on battery and the GPU is at ${util.toFixed(0)}%. That drains fast: plug in if you can.`);
        } else if (!onBattery || util < 10) {
            this._warnedBattery = false;
        }
    }

    async _procCheck() {
        const r = await run(['nvidia-smi', '--query-compute-apps=pid,process_name,used_memory', '--format=csv,noheader,nounits'], this._cancellable);
        if (!this._button) return;
        if (!r.ok) return;
        const now = new Map(parseComputeApps(r.out).map(p => [p.pid, p]));
        if (this._knownPids !== null) {
            for (const [pid, p] of now) {
                if (!this._knownPids.has(pid))
                    this._alert(`proc-${pid}`, 'New GPU job', `${p.name.split('/').pop()} just started on the GPU (pid ${pid}${p.mib !== null ? `, ${p.mib} MiB` : ''}).`);
            }
        }
        this._knownPids = new Set(now.keys());
    }

    _alert(kind, title, text) {
        if (this._roamer && this._settings.roam) this._roamer.gpuEvent(kind, text);
        else Main.notify(title, text);
    }

    _jobCheck(util, now) {
        if (util >= 50) {
            if (!this._busySince) this._busySince = now;
        } else if (util < 5 && this._busySince) {
            const busyS = now - this._busySince;
            this._busySince = 0;
            if (busyS >= JOB_MIN_BUSY_S)
                this._alert('job', 'GPU job finished', `Your GPU job looks finished. It was busy for ${Math.round(busyS / 60)} min.`);
        }
    }

    _openApp() {
        const app = findVoltmon();
        if (app) this._spawn([app.gui]);
        else Main.notify('Voltmon', APP_MISSING_MSG);
    }

    _openTerminal(command) {
        const term = TERMINALS.find(t => GLib.find_program_in_path(t));
        if (term) this._spawn([term, '--', command]);
        else Main.notify('Voltmon', 'No terminal found: run voltmon in your terminal');
    }

    _spawn(argv) {
        try {
            Gio.Subprocess.new(argv, Gio.SubprocessFlags.NONE);
        } catch (e) {
            Main.notify('Voltmon', `Could not run ${argv[0]}: ${e.message}`);
        }
    }

    _schedule() {
        if (this._timer) GLib.source_remove(this._timer);
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT,
            this._menuOpen ? FAST_S : SLOW_S, () => { this._tick(); return GLib.SOURCE_CONTINUE; });
    }

    _hop(height, upMs) {
        this._icon.remove_all_transitions();
        this._icon.translation_y = 0;
        this._icon.ease({
            translation_y: -height,
            duration: upMs,
            mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            onComplete: () => {
                this._icon?.ease({translation_y: 0, duration: upMs + 40, mode: Clutter.AnimationMode.EASE_IN_QUAD});
            },
        });
    }

    _animate() {
        if (!this._icon) return;
        const step = this._animStep++;
        let next = 1800;
        switch (this._mood) {
        case 'sleep':
            this._icon.gicon = this._frames.sleep;
            this._icon.translation_y = 0;
            next = 2500;
            break;
        case 'hot':
            this._icon.gicon = this._frames.hot;
            this._icon.translation_x = step % 2 ? 1 : -1; // nervous shake
            this._hop(2, 90);
            next = 380;
            break;
        case 'work': {
            this._icon.translation_x = 0;
            this._icon.gicon = step % 2 ? this._frames.work : this._frames.idle;
            this._hop(this._util >= 70 ? 4 : 3, 120);
            next = Math.max(300, 1100 - this._util * 8); // harder work, faster hops
            break;
        }
        default: // idle: blink now and then, an occasional small hop
            this._icon.translation_x = 0;
            if (step % 3 === 0) {
                this._icon.gicon = this._frames.blink;
                this._later(160, () => {
                    if (this._icon && this._mood === 'idle') this._icon.gicon = this._frames.idle;
                });
            } else {
                this._icon.gicon = this._frames.idle;
            }
            if (step % 4 === 1) this._hop(2, 140);
            next = 1500;
        }
        this._anim = GLib.timeout_add(GLib.PRIORITY_DEFAULT, next, () => {
            this._anim = null;
            this._animate();
            return GLib.SOURCE_REMOVE;
        });
    }

    _runtimeStatus() {
        return this._sysfs ? readText(`${this._sysfs}/power/runtime_status`) : null;
    }

    _showSleeping() {
        this._utilLabel.text = 'zzz';
        this._tempLabel.text = '';
        this._mini.text = '';
        this._dot.style = `color: ${DIM};`;
        this._pill.style = 'border-color: rgba(140,150,130,0.25); background-color: transparent;';
        this._pill.remove_style_class_name('gpumon-busy');
        this._icon.opacity = 255;
        this._mood = 'sleep';
        this._roamer?.setMood('sleep', null);
        if (this._knownPids !== null) this._knownPids = new Set();
        this._lastReadAt = 0;
        this._jobCheck(0, GLib.get_monotonic_time() / 1e6);
        this._voltLine.set(`<span foreground="${DIM}"><b>Volt</b>  napping, the GPU is powered off</span>`);
        this._head.set(`<b>GPU asleep</b>  <span foreground="${DIM}">D3</span>`);
        this._sub.set('Powered off to save battery. It wakes when an app needs it.');
        for (const r of Object.values(this._rows)) r.set(`<span foreground="${DIM}">–</span>`);
        this._clock.set('');
        if (this._procKey !== 'asleep') {
            this._procKey = 'asleep';
            this._procSection.removeAll();
            this._procSection.addMenuItem(new PopupMenu.PopupMenuItem('Nothing running', {reactive: false}));
        }
    }

    async _tick() {
        if (!this._pill || this._busy) return;
        // Never wake a sleeping GPU just to draw: asleep means nothing is running on it.
        if (this._runtimeStatus() === 'suspended') {
            this._showSleeping();
            return;
        }
        const now = GLib.get_monotonic_time() / 1e6;
        if (!this._menuOpen && this._lastIdle && now - this._lastSmi < IDLE_SMI_S) return;
        this._busy = true;
        this._lastSmi = now;
        try {
            await this._read();
        } catch (e) {
            console.error(`voltmon: ${e}`);
        } finally {
            this._busy = false;
        }
    }

    async _read() {
        const r = await run(['nvidia-smi', `--query-gpu=${QUERY}`, '--format=csv,noheader,nounits'], this._cancellable);
        if (!this._button) return;
        const gpus = r.ok ? parseGpuCsv(r.out) : [];
        if (!gpus.length) {
            this._utilLabel.text = 'off';
            this._tempLabel.text = '';
            this._pill.style = 'border-color: rgba(229,72,77,0.6);';
            this._head.set(`<b>${esc(r.missing ? NO_DRIVER_MSG : (r.out + r.err).trim().split('\n')[0] || 'nvidia-smi failed')}</b>`);
            return;
        }
        const {name, util, used, total, temp, power, cap, clk, clkMax, mclk, pstate, driver} = gpus[0];
        const label = gpuLabel(0, gpus.length);
        const short = name.replace(/^NVIDIA\s+/, '').replace(/^GeForce\s+/, '');

        for (const [k, v] of [['util', util], ['mem', used], ['temp', temp]]) {
            this._hist[k].push(v);
            if (this._hist[k].length > HIST) this._hist[k].shift();
        }
        this._lastIdle = util < 3;
        this._snapshot = `${short} | load ${util}% | VRAM ${used}/${total} MiB | ${temp}°C | ` +
            `${power.toFixed(1)}/${cap} W | core ${clk} MHz | ${pstate} | driver ${driver}`;

        // ---- pill ----
        const tc = tempHeat(temp);
        this._utilLabel.text = `${util.toFixed(0)}%`;
        this._tempLabel.text = `${temp.toFixed(0)}°`;
        this._mini.text = spark(this._hist.util, 100, 6);
        this._mini.style = `color: ${heat(util / 100)};`;
        this._dot.style = `color: ${tc};`;
        const busy = util > 5 || temp >= 70;
        this._pill.style = `border-color: ${rgba(tc, busy ? 0.75 : 0.35)};`;
        if (util > 5) this._pill.add_style_class_name('gpumon-busy');
        else this._pill.remove_style_class_name('gpumon-busy');
        this._icon.opacity = 255;
        this._util = util;
        this._mood = temp >= HOT_C ? 'hot' : util >= 15 ? 'work' : 'idle';
        this._roamer?.setMood(this._mood, {util: util.toFixed(0), temp: temp.toFixed(0), used: used.toFixed(0), total: total.toFixed(0)});
        const nowS = GLib.get_monotonic_time() / 1e6;
        this._jobCheck(util, nowS);
        this._trackStats(util, temp, used, nowS);
        this._batteryCheck(util);
        await this._procCheck();
        if (!this._button) return;
        this._voltLine.set(this._mood === 'hot'
            ? `<span foreground="${RED}"><b>Volt</b></span>  running hot at ${temp.toFixed(0)}°C, give it some air`
            : this._mood === 'work'
                ? `<span foreground="${GREEN}"><b>Volt</b></span>  crunching at ${util.toFixed(0)}%, ${used.toFixed(0)} MiB in use`
                : `<span foreground="${GREEN}"><b>Volt</b></span>  awake and idle, waiting for work`);

        // ---- alerts ----
        if (temp >= HOT_C && !this._wasHot) {
            this._wasHot = true;
            this._alert('hot', 'GPU is hot', `The GPU is hot: ${temp}°C at ${util}% load. Check the vents, maybe take a break.`);
        } else if (temp < HOT_C - 5) {
            this._wasHot = false;
        }
        if (used / total >= 0.92 && !this._wasVramFull) {
            this._wasVramFull = true;
            this._alert('vram', 'GPU memory almost full', `VRAM is almost full: ${used} / ${total} MiB. The next allocation may run out of memory.`);
        } else if (used / total < 0.85) {
            this._wasVramFull = false;
        }

        if (!this._menuOpen) return;

        // ---- menu ----
        const badgeColor = pstate === 'P0' ? GREEN : DIM;
        this._head.set(`<b>${esc(short)}</b>${label ? `  ${esc(label)}` : ''}   <span foreground="${badgeColor}"><b>${esc(pstate)}</b></span>`);
        this._sub.set(`driver ${esc(driver)}${this._prime ? `  ·  mode ${esc(this._prime)}` : ''}`);
        const pad = s => s.padEnd(6, ' ');
        this._rows.load.set(`${pad('LOAD')}${barMarkup(util / 100, heat(util / 100))}  <b>${util.toFixed(0)}%</b>`);
        this._rows.vram.set(`${pad('VRAM')}${barMarkup(used / total, heat(used / total))}  <b>${used.toFixed(0)}</b>/${total.toFixed(0)} MiB`);
        this._rows.temp.set(`${pad('TEMP')}${barMarkup(temp / 100, tc)}  <b>${temp.toFixed(0)}</b> °C`);
        this._rows.power.set(`${pad('POWER')}${barMarkup(power / cap, heat(power / cap))}  <b>${power.toFixed(0)}</b>/${cap.toFixed(0)} W`);
        this._clock.set(`clocks  core ${clk.toFixed(0)}/${clkMax.toFixed(0)} MHz  ·  mem ${mclk.toFixed(0)} MHz`);

        this._sparks.util.set(`${pad('LOAD')}<span foreground="${GREEN}">${esc(spark(this._hist.util, 100, HIST))}</span>`);
        this._sparks.mem.set(`${pad('VRAM')}<span foreground="${VIOLET}">${esc(spark(this._hist.mem, total, HIST))}</span>`);
        this._sparks.temp.set(`${pad('TEMP')}<span foreground="${AMBER}">${esc(spark(this._hist.temp, 100, HIST))}</span>`);

        const freeGb = (total - used) / 1024;
        this._today.set(this._todayMarkup());
        this._ml.set(`free ${freeGb.toFixed(1)} GB  ≈  <b>${(freeGb / 2.4).toFixed(1)}B</b> params fp16  ·  <b>${(freeGb / 0.6).toFixed(1)}B</b> 4-bit`);

        await this._refreshProcs();
    }

    async _refreshProcs() {
        const apps = await run(['nvidia-smi', '--query-compute-apps=pid,process_name,used_memory', '--format=csv,noheader,nounits'], this._cancellable);
        if (!this._button) return;
        const table = await run(['nvidia-smi'], this._cancellable);
        if (!this._button) return;
        const procs = mergeProcs(apps.ok ? parseComputeApps(apps.out) : [], parseProcTable(table.out));
        // Rebuild only when the list changes, so an open submenu is not torn down every tick.
        const key = procs.map(p => `${p.pid}:${p.mib}`).join(',') || 'none';
        if (key === this._procKey) return;
        this._procKey = key;
        this._procSection.removeAll();
        if (procs.length === 0) {
            this._procSection.addMenuItem(new PopupMenu.PopupMenuItem('GPU is idle, nothing running', {reactive: false}));
            return;
        }
        for (const p of procs) {
            const short = p.name.split('/').pop();
            const sub = new PopupMenu.PopupSubMenuMenuItem(
                `[${p.kind.includes('C') ? 'CUDA' : 'GFX'}]  ${short}   ${p.mib === null ? '' : `${p.mib} MiB  ·  `}pid ${p.pid}`);
            const stop = new PopupMenu.PopupMenuItem('Stop  (SIGTERM)');
            stop.connect('activate', () => this._kill(p, 'TERM'));
            const force = new PopupMenu.PopupMenuItem('Force kill  (SIGKILL)');
            force.connect('activate', () => this._kill(p, 'KILL'));
            sub.menu.addMenuItem(stop);
            sub.menu.addMenuItem(force);
            this._procSection.addMenuItem(sub);
        }
    }

    async _kill(p, sig) {
        const r = await run(['kill', `-${sig}`, String(p.pid)], this._cancellable);
        if (!this._button) return;
        const short = p.name.split('/').pop();
        Main.notify('Voltmon', r.ok
            ? `Stopped ${short} (${p.pid})`
            : `Could not kill ${p.pid}: ${r.err.trim()}${/not permitted/i.test(r.err) ? '  (owned by root: use sudo kill)' : ''}`);
        this._procKey = '';
        this._later(700, () => this._tick());
    }
}
