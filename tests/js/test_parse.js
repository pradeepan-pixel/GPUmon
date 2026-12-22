// Run with: gjs -m tests/js/test_parse.js   (exit code 0 = all passed)
import GLib from 'gi://GLib';
import System from 'system';

import {parseGpuCsv, parseComputeApps, parseProcTable, mergeProcs, gpuLabel, versionNote} from '../../voltmon/extension/parse.js';

const here = GLib.path_get_dirname(GLib.filename_from_uri(import.meta.url)[0]);
const fixture = name => {
    const [, bytes] = GLib.file_get_contents(GLib.build_filenamev([here, '..', 'fixtures', name]));
    return new TextDecoder().decode(bytes);
};

let failed = 0;
function check(name, ok, detail = '') {
    if (!ok) {
        failed++;
        printerr(`FAIL ${name} ${detail}`);
    }
}
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const one = parseGpuCsv(fixture('query_gpu_1.csv'));
check('one', one.length === 1 && one[0].util === 37 && one[0].total === 4096 && one[0].temp === 62, JSON.stringify(one));

const two = parseGpuCsv(fixture('query_gpu_2.csv'));
check('two', two.length === 2 && two[1].name === 'NVIDIA RTX A2000', JSON.stringify(two));

const na = parseGpuCsv(fixture('query_gpu_na.csv'))[0];
check('naFields', na.power === 0 && na.cap === 60 && na.mclkMax === 1, JSON.stringify(na));

check('empty', parseGpuCsv('').length === 0);

const compute = parseComputeApps(fixture('compute_apps.csv'));
check('computeApps', same(compute.map(p => [p.pid, p.kind, p.mib]), [[4321, 'C', 1234], [5555, 'C', 2000]]), JSON.stringify(compute));

const changed = parseProcTable(fixture('smi_table_changed.txt'));
check('tableChangedParsesNothing', changed.length === 0);
check('mergeKeepsCompute', same(mergeProcs(compute, changed).map(p => p.pid), [4321, 5555]));

const merged = mergeProcs(compute, parseProcTable(fixture('smi_table.txt')));
check('mergeAddsGraphics', same(merged.map(p => p.pid), [4321, 5555, 2345]) && merged[2].kind === 'G', JSON.stringify(merged));

check('gpuLabel', gpuLabel(0, 1) === '' && gpuLabel(0, 2) === 'GPU 1 of 2');

check('versionSame', versionNote('1.1.0', '1.1.3', true) === null);
check('versionUnknown', versionNote('1.1.0', undefined, false) === null && versionNote('1.1.0', 'x', false) === null);
check('versionAppOlder', versionNote('1.1.0', '1.0.1', false) === 'Update the Voltmon app: pipx upgrade voltmon && voltmon setup');
check('versionStoreOlder', versionNote('1.1.0', '1.2.0', false) === 'Update the Voltmon extension in Extension Manager (the app is 1.2)');
check('versionSetupOlder', versionNote('1.1.0', '1.2.0', true) === 'Run voltmon setup to update the top bar to 1.2, then log out and back in');
check('versionMajor', versionNote('1.9.0', '2.0.0', true) === 'Run voltmon setup to update the top bar to 2.0, then log out and back in');

if (failed) {
    printerr(`${failed} check(s) failed`);
    System.exit(1);
}
print('all JS parse checks passed');
