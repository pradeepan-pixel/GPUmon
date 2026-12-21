import subprocess

import pytest

from voltmon import core
from voltmon.core import GpuError, NoDriverError


def test_parse_samples_one(fixture_text):
    s = core.parse_samples(fixture_text("query_gpu_1.csv"))
    assert len(s) == 1
    assert (s[0].util, s[0].mem_total, s[0].temp) == (37.0, 4096.0, 62.0)


def test_parse_samples_two(fixture_text):
    s = core.parse_samples(fixture_text("query_gpu_2.csv"))
    assert len(s) == 2
    assert s[1].name == "NVIDIA RTX A2000"


def test_parse_samples_na_fields(fixture_text):
    s = core.parse_samples(fixture_text("query_gpu_na.csv"))[0]
    assert s.power == 0.0
    assert s.power_cap == 60.0
    assert s.clock_mem_max == 1.0


def test_parse_samples_empty_raises():
    with pytest.raises(GpuError):
        core.parse_samples("")


def test_read_samples_no_driver(monkeypatch):
    def missing(*a, **k):
        raise FileNotFoundError("nvidia-smi")

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(NoDriverError) as e:
        core.read_samples()
    assert str(e.value) == core.NO_DRIVER_MSG


def test_pick_gpu_out_of_range(fixture_text):
    two = core.parse_samples(fixture_text("query_gpu_2.csv"))
    with pytest.raises(GpuError) as e:
        core.pick_gpu(two, 2)
    assert str(e.value) == "GPU 2 not found: this computer has 2"
    with pytest.raises(GpuError):
        core.pick_gpu(two, -1)
    assert core.pick_gpu(two, 1).name == "NVIDIA RTX A2000"


def test_gpu_label():
    assert core.gpu_label(0, 1) == ""
    assert core.gpu_label(0, 2) == "GPU 1 of 2"


def test_parse_compute_apps(fixture_text):
    procs = core.parse_compute_apps(fixture_text("compute_apps.csv"))
    assert [(p.pid, p.kind, p.mib) for p in procs] == [(4321, "C", 1234), (5555, "C", 2000)]
    assert procs[0].short == "python3"


def test_merge_keeps_compute_when_table_layout_changes(fixture_text):
    compute = core.parse_compute_apps(fixture_text("compute_apps.csv"))
    table = core.parse_proc_table(fixture_text("smi_table_changed.txt"))
    assert table == []
    assert [p.pid for p in core.merge_procs(compute, table)] == [4321, 5555]


def test_merge_adds_graphics(fixture_text):
    compute = core.parse_compute_apps(fixture_text("compute_apps.csv"))
    table = core.parse_proc_table(fixture_text("smi_table.txt"))
    merged = core.merge_procs(compute, table)
    assert [p.pid for p in merged] == [4321, 5555, 2345]
    assert merged[2].kind == "G"
