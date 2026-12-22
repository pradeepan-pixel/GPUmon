// Pure parsing of nvidia-smi output for the top bar. No GNOME Shell imports here,
// so tests/js/test_parse.js can run it with plain gjs. Keep it in step with voltmon/core.py
// (tests/test_query_in_sync.py checks QUERY and NO_DRIVER_MSG).

export const QUERY = 'name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,power.limit,' +
    'clocks.gr,clocks.mem,clocks.max.gr,clocks.max.mem,pstate,compute_cap,driver_version';

export const NO_DRIVER_MSG = 'No NVIDIA driver found: Voltmon needs an NVIDIA GPU with its driver installed';

const DEFAULT_POWER_CAP = 60; // laptops often report [N/A] for power.limit
const PROC_ROW = /^\|\s+\S+\s+\S+\s+\S+\s+(\d+)\s+([CG+]+)\s+(.+?)\s+(\d+|N\/A)(?:MiB)?\s*\|$/;

const num = (s, d = 0) => (Number.isFinite(parseFloat(s)) ? parseFloat(s) : d);

// One object per GPU from `nvidia-smi --query-gpu=QUERY --format=csv,noheader,nounits`.
export function parseGpuCsv(text) {
    return text.split('\n').filter(l => l.trim()).map(line => {
        const f = line.split(',').map(s => s.trim());
        return {
            name: f[0] || 'GPU',
            util: num(f[1]), used: num(f[2]), total: num(f[3], 1), temp: num(f[4]),
            power: num(f[5]), cap: num(f[6], DEFAULT_POWER_CAP),
            clk: num(f[7]), mclk: num(f[8]), clkMax: num(f[9], 1), mclkMax: num(f[10], 1),
            pstate: f[11] || '?', cc: f[12] || '?', driver: f[13] || '?',
        };
    });
}

// Compute (CUDA) processes from `--query-compute-apps=pid,process_name,used_memory`.
export function parseComputeApps(text) {
    const out = [];
    for (const line of text.split('\n')) {
        const [pid, name, mib] = line.split(',').map(s => s.trim());
        if (pid && /^\d+$/.test(pid))
            out.push({pid: Number(pid), kind: 'C', name: name ?? '?', mib: /^\d+$/.test(mib ?? '') ? Number(mib) : null});
    }
    return out;
}

// Processes from the printed nvidia-smi table (lists graphics as well as compute).
export function parseProcTable(text) {
    const out = [];
    let inTable = false;
    for (const line of text.split('\n')) {
        if (line.includes('Processes:')) {
            inTable = true;
            continue;
        }
        if (!inTable) continue;
        const m = PROC_ROW.exec(line);
        if (m) out.push({pid: Number(m[1]), kind: m[2], name: m[3], mib: m[4] === 'N/A' ? null : Number(m[4])});
    }
    return out;
}

// Compute list first (stable source); the table only adds graphics processes.
export function mergeProcs(compute, table) {
    const out = compute.map(p => ({...p}));
    const byPid = new Map(out.map(p => [p.pid, p]));
    for (const t of table) {
        const have = byPid.get(t.pid);
        if (have) {
            if (t.kind.includes('G')) have.kind = t.kind;
        } else {
            const copy = {...t};
            out.push(copy);
            byPid.set(t.pid, copy);
        }
    }
    return out;
}

export function gpuLabel(index, count) {
    return count <= 1 ? '' : `GPU ${index + 1} of ${count}`;
}

// One menu line when the top bar and the app differ in their first two version numbers.
// fromSetup: this top bar was copied by `voltmon setup` (not installed from extensions.gnome.org).
export function versionNote(extVersion, appVersion, fromSetup) {
    const majorMinor = v => {
        const m = /^(\d+)\.(\d+)/.exec(v ?? '');
        return m ? [Number(m[1]), Number(m[2])] : null;
    };
    const ext = majorMinor(extVersion);
    const app = majorMinor(appVersion);
    if (!ext || !app || (ext[0] === app[0] && ext[1] === app[1])) return null;
    const appIsOlder = app[0] < ext[0] || (app[0] === ext[0] && app[1] < ext[1]);
    if (appIsOlder) return 'Update the Voltmon app: pipx upgrade voltmon && voltmon setup';
    const appShort = `${app[0]}.${app[1]}`;
    return fromSetup
        ? `Run voltmon setup to update the top bar to ${appShort}, then log out and back in`
        : `Update the Voltmon extension in Extension Manager (the app is ${appShort})`;
}
