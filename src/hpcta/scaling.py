"""Aggregate the timing JSONs of a scaling job (slurm/omp_scaling.sbatch) into tables.

Each run writes one JSON (``serial_rep1.json``, ``p8_dynamic-1_rep2.json``, ...). Runs are grouped by
configuration (engine, threads, schedule, variant count); the median over repetitions is the
reported time, with min/max as the spread. Speedup and efficiency use the compute phase:

* strong scaling: S(p) = T_serial / T(p), E(p) = S(p) / p, with T_serial the serial engine;
* weak scaling (variant count grows with p): E(p) = T_serial(V_1) / T(p).

Runs with the same variant count must produce the same results hash (bit-identical output).
"""

from __future__ import annotations

import csv
import json
import statistics
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Run:
    file: str
    engine: str
    threads: int
    schedule: str
    V: int
    rep: str
    compute_s: float
    total_s: float
    load_s: float
    imbalance: float
    hash: str
    hostname: str


def load_runs(directory: str | Path) -> list[Run]:
    runs = []
    for p in sorted(Path(directory).glob("*_rep*.json")):
        m = json.loads(p.read_text())
        omp = m.get("omp", {})
        tm = m["timings"]
        runs.append(Run(p.name, m.get("engine", "serial"), int(omp.get("threads", 1)), omp.get("schedule", "serial"),
                        int(m["V"]), p.stem.rsplit("_rep", 1)[1], tm["compute_s"], tm["total_s"],
                        tm.get("load_s", float("nan")), float(omp.get("imbalance", 1.0)), m.get("results_hash", ""),
                        m.get("hostname", "")))
    return runs


@dataclass
class Config:
    engine: str
    threads: int
    schedule: str
    V: int
    reps: int
    compute_med: float
    compute_min: float
    compute_max: float
    total_med: float
    imbalance_med: float
    speedup: float = float("nan")
    efficiency: float = float("nan")


def aggregate(runs: list[Run]) -> list[Config]:
    groups: dict[tuple, list[Run]] = {}
    for r in runs:
        groups.setdefault((r.engine, r.threads, r.schedule, r.V), []).append(r)
    configs = []
    for (engine, threads, schedule, V), rs in groups.items():
        c = [r.compute_s for r in rs]
        configs.append(Config(engine, threads, schedule, V, len(rs), statistics.median(c), min(c), max(c),
                              statistics.median(r.total_s for r in rs),
                              statistics.median(r.imbalance for r in rs)))
    serial = [c for c in configs if c.engine == "serial"]
    weak = len({c.V for c in configs}) > 1
    for c in configs:
        if not serial:
            continue
        ref = serial[0].compute_med
        if weak:  # work grows with p: efficiency = T_serial(V_1) / T(p), scaled speedup = p * E
            if c.V != serial[0].V * c.threads:  # not a valid weak point (e.g. grid too small)
                continue
            c.efficiency = ref / c.compute_med
            c.speedup = c.threads * c.efficiency
        else:
            same = [s for s in serial if s.V == c.V]
            if same:
                c.speedup = same[0].compute_med / c.compute_med
                c.efficiency = c.speedup / c.threads
    configs.sort(key=lambda c: (c.engine != "serial", c.schedule, c.threads))
    return configs


def check_hashes(runs: list[Run]) -> list[str]:
    """Problems found; empty if every run with the same variant count gave identical bits."""
    by_v: dict[int, set[str]] = {}
    for r in runs:
        by_v.setdefault(r.V, set()).add(r.hash)
    return [f"V={v}: {len(h)} different results hashes {sorted(h)}" for v, h in by_v.items() if len(h) > 1]


def write_csv(path: str | Path, configs: list[Config]) -> None:
    with open(path, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["engine", "threads", "schedule", "V", "reps", "compute_med_s", "compute_min_s",
                    "compute_max_s", "total_med_s", "imbalance_med", "speedup", "efficiency"])
        for c in configs:
            w.writerow([c.engine, c.threads, c.schedule, c.V, c.reps, f"{c.compute_med:.6f}", f"{c.compute_min:.6f}",
                        f"{c.compute_max:.6f}", f"{c.total_med:.6f}", f"{c.imbalance_med:.4f}",
                        f"{c.speedup:.4f}", f"{c.efficiency:.4f}"])


def summarize(directory: str | Path) -> int:
    runs = load_runs(directory)
    if not runs:
        print(f"no runs in {directory}")
        return 1
    configs = aggregate(runs)
    write_csv(Path(directory) / "scaling.csv", configs)
    print(f"{len(runs)} runs on {sorted({r.hostname for r in runs})}; median compute time over repetitions")
    print(f"{'engine':>6} {'p':>3} {'schedule':>11} {'V':>5} {'n':>2} {'compute_s':>10} {'spread%':>8} "
          f"{'imbal':>6} {'speedup':>8} {'eff':>6}")
    for c in configs:
        spread = 100 * (c.compute_max - c.compute_min) / c.compute_med
        print(f"{c.engine:>6} {c.threads:>3} {c.schedule:>11} {c.V:>5} {c.reps:>2} {c.compute_med:>10.3f} "
              f"{spread:>7.1f}% {c.imbalance_med:>6.3f} {c.speedup:>8.2f} {c.efficiency:>6.1%}")
    problems = check_hashes(runs)
    for p in problems:
        print("RESULTS HASH MISMATCH:", p)
    if not problems:
        print("results hash: all runs with equal V are bit-identical")
    return 1 if problems else 0
