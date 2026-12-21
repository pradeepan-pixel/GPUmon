"""Shared GPU logic for Voltmon: reading nvidia-smi, processes, kill, ML helpers."""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass, field

QUERY = (
    "name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,power.limit,"
    "clocks.gr,clocks.mem,clocks.max.gr,clocks.max.mem,pstate,compute_cap,driver_version"
)
HOT_C = 80
DEFAULT_POWER_CAP = 60.0  # laptops often report [N/A] for power.limit


def _num(s: str | None, fallback: float = 0.0) -> float:
    try:
        return float((s or "").strip())
    except ValueError:
        return fallback


@dataclass
class Sample:
    name: str
    util: float
    mem_used: float
    mem_total: float
    temp: float
    power: float
    power_cap: float
    clock_gr: float
    clock_mem: float
    clock_gr_max: float
    clock_mem_max: float
    pstate: str
    compute_cap: str
    driver: str
    at: float = field(default_factory=time.time)

    @property
    def short_name(self) -> str:
        n = re.sub(r"^NVIDIA\s+", "", self.name)
        n = re.sub(r"^GeForce\s+", "", n)
        return re.sub(r"\s+Laptop GPU$", "", n)

    @property
    def mem_frac(self) -> float:
        return self.mem_used / max(1.0, self.mem_total)

    @property
    def power_frac(self) -> float:
        return self.power / max(1.0, self.power_cap)

    @property
    def free_gb(self) -> float:
        return (self.mem_total - self.mem_used) / 1024


@dataclass
class Proc:
    pid: int
    kind: str  # C = compute (CUDA), G = graphics, C+G = both
    name: str
    mib: int | None

    @property
    def short(self) -> str:
        return self.name.rsplit("/", 1)[-1]


class GpuError(RuntimeError):
    pass


NO_DRIVER_MSG = "No NVIDIA driver found: Voltmon needs an NVIDIA GPU with its driver installed"


class NoDriverError(GpuError):
    """nvidia-smi is not installed: no NVIDIA driver on this computer."""


def _nvidia_sysfs() -> str | None:
    import glob
    for d in glob.glob("/sys/bus/pci/devices/*"):
        try:
            with open(f"{d}/vendor") as v, open(f"{d}/class") as c:
                if v.read().strip() == "0x10de" and c.read().strip().startswith("0x03"):
                    return d
        except OSError:
            continue
    return None


_SYSFS = _nvidia_sysfs()


def gpu_asleep() -> bool:
    """True when the GPU is powered down (runtime D3). Reading this never wakes it."""
    if not _SYSFS:
        return False
    try:
        with open(f"{_SYSFS}/power/runtime_status") as f:
            return f.read().strip() == "suspended"
    except OSError:
        return False


def have_nvidia_smi() -> bool:
    return shutil.which("nvidia-smi") is not None


def _sample_from_fields(f: list[str]) -> Sample:
    f = f + [""] * (14 - len(f))
    return Sample(
        name=f[0] or "GPU",
        util=_num(f[1]), mem_used=_num(f[2]), mem_total=_num(f[3], 1),
        temp=_num(f[4]), power=_num(f[5]), power_cap=_num(f[6], DEFAULT_POWER_CAP),
        clock_gr=_num(f[7]), clock_mem=_num(f[8]),
        clock_gr_max=_num(f[9], 1), clock_mem_max=_num(f[10], 1),
        pstate=f[11] or "?", compute_cap=f[12] or "?", driver=f[13] or "?",
    )


def parse_samples(csv_text: str) -> list[Sample]:
    """One Sample per GPU from `nvidia-smi --query-gpu=QUERY --format=csv,noheader,nounits`."""
    out = [
        _sample_from_fields([x.strip() for x in line.split(",")])
        for line in csv_text.splitlines()
        if line.strip()
    ]
    if not out:
        raise GpuError("nvidia-smi returned no GPUs")
    return out


def _smi(args: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["nvidia-smi", *args], capture_output=True, text=True, timeout=8)
    except FileNotFoundError as e:
        raise NoDriverError(NO_DRIVER_MSG) from e
    except subprocess.TimeoutExpired as e:
        raise GpuError("nvidia-smi timed out") from e


def read_samples() -> list[Sample]:
    r = _smi([f"--query-gpu={QUERY}", "--format=csv,noheader,nounits"])
    if r.returncode != 0:
        msg = (r.stdout + r.stderr).strip().splitlines()
        raise GpuError(msg[0] if msg else "nvidia-smi failed")
    return parse_samples(r.stdout)


def pick_gpu(samples: list[Sample], index: int) -> Sample:
    if not 0 <= index < len(samples):
        raise GpuError(f"GPU {index} not found: this computer has {len(samples)}")
    return samples[index]


def gpu_label(index: int, count: int) -> str:
    return "" if count <= 1 else f"GPU {index + 1} of {count}"


_PROC_ROW = re.compile(
    r"^\|\s+\S+\s+\S+\s+\S+\s+(\d+)\s+([CG+]+)\s+(.+?)\s+(\d+|N/A)(?:MiB)?\s*\|$"
)


def parse_compute_apps(csv_text: str) -> list[Proc]:
    """Compute (CUDA) processes from `--query-compute-apps=pid,process_name,used_memory`."""
    out: list[Proc] = []
    for line in csv_text.splitlines():
        parts = [x.strip() for x in line.split(",")]
        if len(parts) >= 2 and parts[0].isdigit():
            mib = parts[2] if len(parts) > 2 else ""
            out.append(Proc(int(parts[0]), "C", parts[1], int(mib) if mib.isdigit() else None))
    return out


def parse_proc_table(text: str) -> list[Proc]:
    """Processes from the printed nvidia-smi table (lists graphics as well as compute)."""
    out: list[Proc] = []
    in_table = False
    for line in text.splitlines():
        if "Processes:" in line:
            in_table = True
            continue
        if not in_table:
            continue
        m = _PROC_ROW.match(line)
        if m:
            out.append(Proc(int(m[1]), m[2], m[3], None if m[4] == "N/A" else int(m[4])))
    return out


def merge_procs(compute: list[Proc], table: list[Proc]) -> list[Proc]:
    """Compute list first (stable source); the table only adds graphics processes."""
    out = list(compute)
    by_pid = {p.pid: p for p in out}
    for t in table:
        if t.pid in by_pid:
            if "G" in t.kind:
                by_pid[t.pid].kind = t.kind
        else:
            out.append(t)
            by_pid[t.pid] = t
    return out


def read_procs() -> list[Proc]:
    try:
        apps = _smi(["--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader,nounits"])
        table = _smi([])
    except GpuError:
        return []
    compute = parse_compute_apps(apps.stdout) if apps.returncode == 0 else []
    return merge_procs(compute, parse_proc_table(table.stdout))


def kill(pid: int, force: bool = False) -> str:
    """Signal a process; returns a human-readable result."""
    sig = signal.SIGKILL if force else signal.SIGTERM
    try:
        os.kill(pid, sig)
        return f"Sent {sig.name} to {pid}"
    except ProcessLookupError:
        return f"{pid} already exited"
    except PermissionError:
        return f"Not permitted to kill {pid} (owned by root/another user): use  sudo kill {pid}"


def fit_table(billions: float, vram_gb: float) -> list[tuple[str, float, bool]]:
    """Rough inference memory per precision (+20% for activations / KV cache)."""
    rows = []
    for label, nbytes in (("fp32", 4), ("fp16/bf16", 2), ("int8", 1), ("4-bit", 0.5)):
        gb = billions * nbytes * 1.2
        rows.append((label, gb, gb <= vram_gb))
    return rows


def max_params(free_gb: float) -> tuple[float, float]:
    """Billions of params that fit in free VRAM at fp16 and 4-bit."""
    return free_gb / 2 / 1.2, free_gb / 0.5 / 1.2


ENV_SCRIPT = r'''
import importlib.util as u, sys
print(f"python {sys.version.split()[0]}  ({sys.executable})")
if u.find_spec("torch"):
    import torch
    ok = torch.cuda.is_available()
    print(f"torch {torch.__version__}  cuda build {torch.version.cuda}  cuda available: {ok}")
    if ok:
        p = torch.cuda.get_device_properties(0)
        print(f"device {p.name}  sm_{p.major}{p.minor}  {p.total_memory // 2**20} MiB")
        print(f"bf16 supported: {torch.cuda.is_bf16_supported()}  cudnn {torch.backends.cudnn.version()}")
        x = torch.randn(2048, 2048, device="cuda"); torch.cuda.synchronize()
        import time; t = time.time(); [x @ x for _ in range(20)]; torch.cuda.synchronize()
        dt = time.time() - t
        print(f"matmul 2048x2048 x20: {dt*1000:.0f} ms  ~ {20*2*2048**3/dt/1e12:.2f} TFLOP/s fp32")
else:
    print("torch: not installed  (pip install torch)")
for m in ("tensorflow", "jax", "transformers", "vllm", "bitsandbytes"):
    print(f"{m}: {'yes' if u.find_spec(m) else 'no'}")
'''


def env_check(python: str | None = None) -> str:
    """CUDA / PyTorch environment report. Uses the active python (venv/conda) if any."""
    py = python or os.environ.get("GPUMON_PYTHON") or shutil.which("python3") or "python3"
    lines: list[str] = []
    try:
        r = subprocess.run([py, "-c", ENV_SCRIPT], capture_output=True, text=True, timeout=120)
        lines.append(r.stdout.strip())
        if r.returncode != 0:
            lines.append("\n".join(r.stderr.strip().splitlines()[-2:]))
    except Exception as e:  # noqa: BLE001
        lines.append(f"python check failed: {e}")
    if shutil.which("nvcc"):
        r = subprocess.run(["nvcc", "--version"], capture_output=True, text=True)
        lines.append(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "nvcc: ?")
    else:
        lines.append("nvcc: not installed (only needed to compile CUDA code)")
    return "\n".join(x for x in lines if x)


class History:
    def __init__(self, size: int = 60) -> None:
        self.size = size
        self.util: list[float] = []
        self.mem: list[float] = []
        self.temp: list[float] = []

    def push(self, s: Sample) -> None:
        for lst, v in ((self.util, s.util), (self.mem, s.mem_used), (self.temp, s.temp)):
            lst.append(v)
            del lst[: -self.size]


SPARK = "▁▂▃▄▅▆▇█"


def spark(vals: list[float], top: float, width: int) -> str:
    tail = vals[-width:]
    s = "".join(SPARK[min(7, max(0, round(v / max(1.0, top) * 7)))] for v in tail)
    return s.rjust(width)
