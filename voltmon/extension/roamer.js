// Volt, the roaming desktop companion: walks along the bottom of the screen,
// reminds you to look after yourself, and speaks up about the GPU.

import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import St from 'gi://St';
import Clutter from 'gi://Clutter';
import Pango from 'gi://Pango';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const SIZE = 32;            // on-screen size of Volt (the 16 px art, doubled)
const SPEED = 38;           // walking speed, px per second
const STEP_MS = 220;        // walk-cycle frame time
const AWAY_MS = 5 * 60 * 1000;   // idle longer than this = you are away: no reminders
const BUBBLE_TIMEOUT_S = 60;     // an unanswered reminder snoozes itself
const SNOOZE_MIN = 10;
const FOCUS_MIN = 25;
const BREAK_MIN = 5;
const HIDE_MIN = 60;

// Wellbeing reminders: [id, every N minutes, message]
const REMINDERS = [
    ['water', 45, 'Time for some water. Have a glass?'],
    ['eyes', 30, 'Eyes break: look at something far away for 20 seconds.'],
    ['stretch', 60, 'You have been at it a while. Stand up and stretch?'],
];

const randInt = (a, b) => a + Math.floor(Math.random() * (b - a + 1));

export class Roamer {
    constructor(ext, {onOpenApp}) {
        this._path = ext.path;
        this._onOpenApp = onOpenApp;
        this._frames = {};
        for (const f of ['idle', 'blink', 'work', 'hot', 'sleep'])
            this._frames[f] = new Gio.FileIcon({file: Gio.File.new_for_path(`${this._path}/volt-${f}.svg`)});

        this._timers = new Set();
        this._queue = [];
        this._bubble = null;
        this._walking = false;
        this._mood = 'idle';
        this._roam = true;
        this._remind = true;
        this._hiddenUntil = 0;
        this._focusTimer = null;
        this._wanderId = null;
        this._focusing = false;
        this._due = {};
        const now = GLib.get_monotonic_time() / 1e6;
        for (const [id, mins] of REMINDERS) this._due[id] = now + mins * 60;

        this._notifSettings = new Gio.Settings({schema_id: 'org.gnome.desktop.notifications'});
        this._idleMonitor = global.backend.get_core_idle_monitor();

        // Volt himself
        this._actor = new St.Icon({
            gicon: this._frames.idle, icon_size: SIZE, reactive: true, track_hover: true,
            style_class: 'gpumon-roamer',
        });
        this._actor.set_pivot_point(0.5, 1.0);
        this._actor.connect('button-press-event', () => {
            this._sayStatus();
            return Clutter.EVENT_STOP;
        });
        Main.layoutManager.addChrome(this._actor, {trackFullscreen: true});

        this._placeAtStart();
        this._monitorsId = Main.layoutManager.connect('monitors-changed', () => this._placeAtStart());

        this._scheduleWander(2000);
        this._reminderLoop = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 30, () => {
            this._checkReminders();
            return GLib.SOURCE_CONTINUE;
        });
    }

    destroy() {
        if (this._reminderLoop) GLib.source_remove(this._reminderLoop);
        this._reminderLoop = null;
        if (this._monitorsId) Main.layoutManager.disconnect(this._monitorsId);
        this._monitorsId = null;
        this._closeBubble();
        // Forget Volt before destroying him: destroying stops his walk, and the walk's
        // onStopped plans his next rest unless this._actor is already null.
        const actor = this._actor;
        this._actor = null;
        actor?.destroy();
        for (const id of this._timers) GLib.source_remove(id);
        this._timers.clear();
        this._focusTimer = null;
        this._wanderId = null;
        this._queue = [];
        this._notifSettings = null;
        this._idleMonitor = null;
        this._frames = {};
    }

    // ---------- settings from the menu ----------
    setRoaming(on) {
        this._roam = on;
        this._actor.visible = on;
        if (!on) this._closeBubble();
    }

    setReminders(on) {
        this._remind = on;
        if (on) {
            const now = GLib.get_monotonic_time() / 1e6;
            for (const [id, mins] of REMINDERS) this._due[id] = now + mins * 60;
        }
    }

    // ---------- GPU state from the extension ----------
    setMood(mood, info) {
        this._mood = mood; // 'idle' | 'work' | 'hot' | 'sleep'
        this._info = info;
        if (!this._walking && this._actor) this._actor.gicon = this._restFrame();
    }

    gpuEvent(kind, text) {
        // GPU alerts always get through: while Volt hides, as a normal notification
        if (this._isHidden()) {
            Main.notify('Volt', text);
            return;
        }
        this._enqueue({kind, text, gpu: true});
    }

    say(kind, text, buttons) {
        this._enqueue({kind, text, buttons});
    }

    get focusing() {
        return this._focusing;
    }

    startFocus() {
        this._clearFocusTimer();
        this._focusing = true;
        this.say('focus-start', `Focus mode for ${FOCUS_MIN} minutes. I will hold the reminders until you are done.`,
            [['Got it', () => {}, true]]);
        this._focusTimer = this._later(FOCUS_MIN * 60 * 1000, () => {
            this._focusTimer = null;
            this._focusing = false;
            this.say('focus-done', `${FOCUS_MIN} minutes of focus done. Nice work. Take a ${BREAK_MIN} minute break?`, [
                ['Start break', () => this._startBreak(), true],
                [`Another ${FOCUS_MIN}`, () => this.startFocus()],
            ]);
        });
    }

    stopFocus() {
        this._clearFocusTimer();
        this._focusing = false;
    }

    _startBreak() {
        this._clearFocusTimer();
        this._focusTimer = this._later(BREAK_MIN * 60 * 1000, () => {
            this._focusTimer = null;
            this.say('break-done', 'Break is over. Ready for another round?', [
                ['Start focus', () => this.startFocus(), true],
                ['Not now', () => {}],
            ]);
        });
    }

    _clearFocusTimer() {
        if (this._focusTimer) {
            GLib.source_remove(this._focusTimer);
            this._timers.delete(this._focusTimer);
        }
        this._focusTimer = null;
    }

    hideFor(minutes) {
        this._closeBubble();
        this._stopWalking();
        this._hiddenUntil = GLib.get_monotonic_time() / 1e6 + minutes * 60;
        this._actor.visible = false;
        this._later(minutes * 60 * 1000, () => {
            this._hiddenUntil = 0;
            if (this._actor && this._roam) {
                this._actor.visible = true;
                this.say('back', 'I am back. Did you miss me?', [['Hi Volt', () => {}, true]]);
            }
        });
    }

    _isHidden() {
        return GLib.get_monotonic_time() / 1e6 < this._hiddenUntil;
    }

    // ---------- helpers ----------
    _later(ms, fn) {
        const id = GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
            this._timers.delete(id);
            fn();
            return GLib.SOURCE_REMOVE;
        });
        this._timers.add(id);
        return id;
    }

    // Volt's one "walk again later" timer: scheduling a new one replaces the old one,
    // so speech bubbles and hiding never leave extra walking loops behind.
    _scheduleWander(ms) {
        if (this._wanderId) {
            GLib.source_remove(this._wanderId);
            this._timers.delete(this._wanderId);
        }
        this._wanderId = this._later(ms, () => {
            this._wanderId = null;
            this._wander();
        });
    }

    _workArea() {
        return Main.layoutManager.getWorkAreaForMonitor(Main.layoutManager.primaryIndex);
    }

    _groundY() {
        const wa = this._workArea();
        return wa.y + wa.height - SIZE - 4;
    }

    _placeAtStart() {
        if (!this._actor) return;
        const wa = this._workArea();
        this._actor.remove_all_transitions();
        this._actor.set_position(wa.x + Math.round(wa.width * 0.7), this._groundY());
    }

    _restFrame() {
        return this._frames[this._mood === 'work' ? 'idle' : this._mood] ?? this._frames.idle;
    }

    _paused() {
        return !this._roam || this._isHidden() || Main.sessionMode.isLocked || Main.overview.visible;
    }

    // ---------- walking ----------
    _wander() {
        if (!this._actor || this._walking) return;
        if (this._paused() || this._bubble || this._mood === 'sleep') {
            this._scheduleWander(4000);
            return;
        }
        const wa = this._workArea();
        const x0 = this._actor.x;
        const target = randInt(wa.x + 24, wa.x + wa.width - SIZE - 24);
        const dist = Math.abs(target - x0);
        if (dist < 40) {
            this._rest();
            return;
        }
        const dir = target > x0 ? 1 : -1;
        this._actor.scale_x = dir; // face the way he walks
        this._actor.set_y(this._groundY());
        this._walking = true;
        let step = 0;
        const cycle = () => {
            if (!this._walking || !this._actor) return;
            this._actor.gicon = step % 2 ? this._frames.work : this._frames.idle;
            this._actor.translation_y = step % 2 ? -2 : 0; // a little bounce in each step
            step++;
            this._later(this._mood === 'work' ? STEP_MS * 0.7 : STEP_MS, cycle);
        };
        cycle();
        const speed = this._mood === 'work' ? SPEED * 1.6 : this._mood === 'hot' ? SPEED * 0.6 : SPEED;
        this._actor.ease({
            x: target,
            duration: Math.round((dist / speed) * 1000),
            mode: Clutter.AnimationMode.LINEAR,
            onStopped: () => {
                this._walking = false;
                if (!this._actor) return;
                this._actor.translation_y = 0;
                this._actor.gicon = this._restFrame();
                if (!this._bubble) this._rest();
            },
        });
    }

    _rest() {
        if (!this._actor) return;
        // pause, blink, maybe hop, then walk again
        const pauseMs = randInt(4000, 12000);
        this._later(randInt(800, 2000), () => this._blink());
        if (Math.random() < 0.5) this._later(randInt(1500, 3500), () => this._hop());
        this._scheduleWander(pauseMs);
    }

    _blink() {
        if (!this._actor || this._walking || this._mood === 'sleep' || this._mood === 'hot') return;
        this._actor.gicon = this._frames.blink;
        this._later(160, () => {
            if (this._actor && !this._walking) this._actor.gicon = this._restFrame();
        });
    }

    _hop() {
        if (!this._actor || this._walking) return;
        this._actor.ease({
            translation_y: -10,
            duration: 160,
            mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            onComplete: () => this._actor?.ease({translation_y: 0, duration: 200, mode: Clutter.AnimationMode.EASE_OUT_BOUNCE}),
        });
    }

    _stopWalking() {
        if (!this._actor) return;
        this._walking = false;
        this._actor.remove_transition('x');
        this._actor.translation_y = 0;
        this._actor.gicon = this._restFrame();
    }

    // ---------- reminders ----------
    _checkReminders() {
        if (!this._remind || !this._roam) return;
        const now = GLib.get_monotonic_time() / 1e6;
        const away = this._idleMonitor.get_idletime() > AWAY_MS;
        const quiet = !this._notifSettings.get_boolean('show-banners'); // Do Not Disturb
        for (const [id, mins, text] of REMINDERS) {
            if (now < this._due[id]) continue;
            if (away) { // you were away: start the clock again when you are back
                this._due[id] = now + mins * 60;
                continue;
            }
            if (quiet || Main.sessionMode.isLocked || this._focusing || this._isHidden()) continue;
            this._due[id] = now + mins * 60;
            this._enqueue({kind: id, text});
        }
    }

    // ---------- speech bubble ----------
    _enqueue(msg) {
        if (!this._roam || this._isHidden()) return;
        if (this._queue.some(m => m.kind === msg.kind) || this._bubble?.kind === msg.kind) return;
        this._queue.push(msg);
        if (!this._bubble) this._showNext();
    }

    _showNext() {
        const msg = this._queue.shift();
        if (!msg || !this._actor) return false;
        this._stopWalking();
        this._hop();

        const box = new St.BoxLayout({
            orientation: Clutter.Orientation.VERTICAL, style_class: 'gpumon-bubble', reactive: true,
        });
        const name = new St.Label({text: 'Volt', style_class: 'gpumon-bubble-name'});
        const text = new St.Label({text: msg.text, style_class: 'gpumon-bubble-text'});
        text.clutter_text.ellipsize = Pango.EllipsizeMode.NONE; // wrap, never cut off
        text.clutter_text.line_wrap = true;
        box.add_child(name);
        box.add_child(text);

        let specs;
        if (msg.buttons) specs = msg.buttons;
        else if (msg.gpu) specs = [['OK', () => {}, true], ['Open monitor', () => this._onOpenApp()]];
        else specs = [['Done', () => {}, true], [`Snooze ${SNOOZE_MIN} min`, () => this._snooze(msg.kind)]];
        let row = null;
        specs.forEach(([label, cb, primary], i) => {
            if (i % 2 === 0) {
                row = new St.BoxLayout({style_class: 'gpumon-bubble-buttons'});
                box.add_child(row);
            }
            const b = new St.Button({label, style_class: `gpumon-bubble-btn${primary ? ' primary' : ''}`, can_focus: true});
            b.connect('clicked', () => {
                this._closeBubble();
                cb();
                this._later(600, () => { if (!this._bubble && !this._showNext()) this._rest(); });
            });
            row.add_child(b);
        });

        Main.layoutManager.addChrome(box, {trackFullscreen: true});
        this._bubble = {kind: msg.kind, actor: box};
        this._positionBubble();
        box.opacity = 0;
        box.ease({opacity: 255, duration: 180, mode: Clutter.AnimationMode.EASE_OUT_QUAD});

        // unanswered: reminders snooze themselves, alerts just close
        this._bubble.timeout = this._later(BUBBLE_TIMEOUT_S * 1000, () => {
            if (this._bubble?.actor !== box) return;
            this._bubble.timeout = null; // this timer has fired; nothing to remove
            if (!msg.gpu && !msg.buttons) this._snooze(msg.kind);
            this._closeBubble();
            this._later(600, () => { if (!this._showNext()) this._rest(); });
        });
        return true;
    }

    _positionBubble() {
        if (!this._bubble || !this._actor) return;
        const box = this._bubble.actor;
        const wa = this._workArea();
        const [, natW] = box.get_preferred_width(-1);
        const w = Math.min(natW, 300);
        box.width = w;
        const [, natH] = box.get_preferred_height(w);
        const x = Math.max(wa.x + 8, Math.min(this._actor.x + SIZE / 2 - w / 2, wa.x + wa.width - w - 8));
        const y = this._groundY() - natH - 10;
        box.set_position(Math.round(x), Math.round(y));
    }

    _snooze(kind) {
        const entry = REMINDERS.find(r => r[0] === kind);
        if (entry) this._due[kind] = GLib.get_monotonic_time() / 1e6 + SNOOZE_MIN * 60;
    }

    _closeBubble() {
        if (!this._bubble) return;
        if (this._bubble.timeout) {
            GLib.source_remove(this._bubble.timeout);
            this._timers.delete(this._bubble.timeout);
        }
        this._bubble.actor.destroy();
        this._bubble = null;
    }

    _sayStatus() {
        const i = this._info;
        const text = this._mood === 'sleep'
            ? 'The GPU is asleep, saving your battery. I am keeping you company.'
            : i
                ? `GPU at ${i.util}% load, ${i.temp}°C, ${i.used}/${i.total} MiB VRAM in use.`
                : 'Still reading the GPU, give me a second.';
        this._enqueue({kind: 'status', text, buttons: [
            ['OK', () => {}, true],
            this._focusing ? ['Stop focus', () => this.stopFocus()] : [`Focus ${FOCUS_MIN} min`, () => this.startFocus()],
            [`Hide ${HIDE_MIN} min`, () => this.hideFor(HIDE_MIN)],
            ['Open monitor', () => this._onOpenApp()],
        ]});
    }
}
