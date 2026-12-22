// Run with: gjs -m tests/js/test_run.js   (exit code 0 = all passed)
// Actually runs programs through run(), the way the top bar does.
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import System from 'system';

import {run} from '../../voltmon/extension/run.js';

let failed = 0;
function check(name, ok, detail = '') {
    if (!ok) {
        failed++;
        printerr(`FAIL ${name} ${detail}`);
    }
}

async function main() {
    const c = new Gio.Cancellable();

    const echo = await run(['echo', 'hi'], c);
    check('runs', echo.ok && echo.out === 'hi\n', JSON.stringify(echo));

    const fails = await run(['false'], c);
    check('reportsFailure', !fails.ok && !fails.missing, JSON.stringify(fails));

    const missing = await run(['voltmon-no-such-program'], c);
    check('reportsMissing', !missing.ok && missing.missing === true, JSON.stringify(missing));

    // disable() cancels: a program still running is stopped, and run() answers at once
    const started = GLib.get_monotonic_time();
    const pending = run(['sleep', '30'], c);
    GLib.timeout_add(GLib.PRIORITY_DEFAULT, 100, () => {
        c.cancel();
        return GLib.SOURCE_REMOVE;
    });
    const stopped = await pending;
    const seconds = (GLib.get_monotonic_time() - started) / 1e6;
    check('cancelStops', !stopped.ok && /cancel/i.test(stopped.err) && seconds < 5, `${JSON.stringify(stopped)} after ${seconds}s`);

    // after disable(), nothing new is started
    const after = await run(['echo', 'late'], c);
    check('noRunAfterCancel', !after.ok && after.out === '', JSON.stringify(after));
}

const loop = new GLib.MainLoop(null, false);
main().catch(e => {
    failed++;
    printerr(`FAIL crashed ${e}`);
}).finally(() => loop.quit());
loop.run();

if (failed) {
    printerr(`${failed} check(s) failed`);
    System.exit(1);
}
print('all JS run checks passed');
