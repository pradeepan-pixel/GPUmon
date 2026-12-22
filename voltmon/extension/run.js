// Running outside programs (nvidia-smi, kill). Kept apart from extension.js so that
// tests/js/test_run.js can run it with plain gjs, outside GNOME Shell.

import GLib from 'gi://GLib';
import Gio from 'gi://Gio';

// Runs a program and waits for it. Cancelling `cancellable` (disable() does) stops it.
export function run(argv, cancellable) {
    return new Promise(resolve => {
        if (cancellable.is_cancelled()) {
            resolve({ok: false, out: '', err: 'cancelled'});
            return;
        }
        try {
            const p = Gio.Subprocess.new(argv,
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE);
            // Gio.Cancellable has its own connect(): it takes just the function.
            const cancelId = cancellable.connect(() => p.force_exit());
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
