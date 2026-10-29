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
    kernel: str = "naive"


def load_runs(directory: str | Path) -> list[Run]:
    runs = []
    for p in sorted(Path(directory).glob("*_rep*.json")):
        m = json.loads(p.read_text())
        omp = m.get("omp", {})
        tm = m["timings"]
        runs.append(Run(p.name, m.get("engine", "serial"), int(omp.get("threads", 1)), omp.get("schedule", "serial"),
                        int(m["V"]), p.stem.rsplit("_rep", 1)[1], tm["compute_s"], tm["total_s"],
                        tm.get("load_s", float("nan")), float(omp.get("imbalance", 1.0)), m.get("results_hash", ""),
                        m.get("hostname", ""), m.get("params", {}).get("kernel", "naive")))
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
    kernel: str = "naive"
    vs_naive_serial: float = float("nan")  # speedup against the naive serial baseline (optimizations)


def aggregate(runs: list[Run]) -> list[Config]:
    groups: dict[tuple, list[Run]] = {}
    for r in runs:
        groups.setdefault((r.engine, r.threads, r.schedule, r.V, r.kernel), []).append(r)
    configs = []
    for (engine, threads, schedule, V, kernel), rs in groups.items():
        c = [r.compute_s for r in rs]
        configs.append(Config(engine, threads, schedule, V, len(rs), statistics.median(c), min(c), max(c),
                              statistics.median(r.total_s for r in rs),
                              statistics.median(r.imbalance for r in rs), kernel=kernel))
    weak = len({c.V for c in configs}) > 1
    naive_serial = [c for c in configs if c.engine == "serial" and c.kernel == "naive"]
    for c in configs:
        if naive_serial and naive_serial[0].V == c.V:
            c.vs_naive_serial = naive_serial[0].compute_med / c.compute_med
        serial = [s for s in configs if s.engine == "serial" and s.kernel == c.kernel]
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
    configs.sort(key=lambda c: (c.kernel != "naive", c.kernel, c.engine != "serial", c.schedule, c.threads))
    return configs


def check_hashes(runs: list[Run]) -> list[str]:
    """Problems found; empty if every run with the same variant count gave identical bits. The fast
    kernel is not bit-identical to the others by design, so it forms its own group."""
    by_v: dict[tuple, set[str]] = {}
    for r in runs:
        by_v.setdefault((r.V, r.kernel == "fast"), set()).add(r.hash)
    return [f"V={v[0]}{' (fast)' if v[1] else ''}: {len(h)} different results hashes {sorted(h)}"
            for v, h in by_v.items() if len(h) > 1]


def write_csv(path: str | Path, configs: list[Config]) -> None:
    with open(path, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["kernel", "engine", "threads", "schedule", "V", "reps", "compute_med_s", "compute_min_s",
                    "compute_max_s", "total_med_s", "imbalance_med", "speedup", "efficiency", "vs_naive_serial"])
        for c in configs:
            w.writerow([c.kernel, c.engine, c.threads, c.schedule, c.V, c.reps, f"{c.compute_med:.6f}",
                        f"{c.compute_min:.6f}", f"{c.compute_max:.6f}", f"{c.total_med:.6f}", f"{c.imbalance_med:.4f}",
                        f"{c.speedup:.4f}", f"{c.efficiency:.4f}", f"{c.vs_naive_serial:.4f}"])


def summarize(directory: str | Path) -> int:
    if any(json.loads(p.read_text()).get("engine") == "mpi" for p in Path(directory).glob("*_rep*.json")):
        return summarize_mpi(directory)
    runs = load_runs(directory)
    if not runs:
        print(f"no runs in {directory}")
        return 1
    configs = aggregate(runs)
    write_csv(Path(directory) / "scaling.csv", configs)
    print(f"{len(runs)} runs on {sorted({r.hostname for r in runs})}; median compute time over repetitions")
    print(f"{'kernel':>10} {'engine':>6} {'p':>3} {'schedule':>11} {'V':>5} {'n':>2} {'compute_s':>10} {'spread%':>8} "
          f"{'imbal':>6} {'speedup':>8} {'eff':>6} {'vs naive':>9}")
    for c in configs:
        spread = 100 * (c.compute_max - c.compute_min) / c.compute_med
        print(f"{c.kernel:>10} {c.engine:>6} {c.threads:>3} {c.schedule:>11} {c.V:>5} {c.reps:>2} {c.compute_med:>10.3f} "
              f"{spread:>7.1f}% {c.imbalance_med:>6.3f} {c.speedup:>8.2f} {c.efficiency:>6.1%} {c.vs_naive_serial:>8.1f}x")
    problems = check_hashes(runs)
    for p in problems:
        print("RESULTS HASH MISMATCH:", p)
    if not problems:
        print("results hash: all runs with equal V are bit-identical")
    return 1 if problems else 0


# --- MPI runs (slurm/mpi_scaling.sbatch) ------------------------------------------------------------

@dataclass
class MpiRun:
    ranks: int
    threads: int
    nodes: int
    dist: str
    batch: int
    transport: str
    V: int
    sweep_s: float
    cscv_s: float
    cscv_comm_s: float
    rank_imbalance: float
    pbo: float
    hash: str
    rebalance: bool = False

    @property
    def cores(self) -> int:
        return self.ranks * self.threads


def load_mpi_runs(directory: str | Path) -> list[MpiRun]:
    runs = []
    for p in sorted(Path(directory).glob("*_rep*.json")):
        m = json.loads(p.read_text())
        if m.get("engine") != "mpi":
            continue
        mpi, cs, tm = m["mpi"], m.get("cscv", {}), m["timings"]
        transport = "tcp20" if "OMPI_MCA_btl_tcp_if_include" in m.get("env", {}) else "ucx"
        comm = max((r["cscv_comm_s"] for r in mpi["per_rank"]), default=0.0)
        runs.append(MpiRun(mpi["ranks"], m["omp"]["threads"], mpi["nodes"], mpi["dist"], int(cs.get("batch", 0)),
                           transport, int(m["V"]), tm["compute_s"], tm.get("cscv_s", 0.0), comm,
                           mpi["rank_imbalance"], float(cs.get("pbo", float("nan"))), m.get("results_hash", ""),
                           bool(cs.get("rebalance", False))))
    return runs


@dataclass
class MpiConfig:
    key: tuple  # (ranks, threads, nodes, dist, batch, transport, cscv rebalance)
    reps: int
    sweep_med: float
    sweep_min: float
    sweep_max: float
    cscv_med: float
    cscv_comm_med: float
    rank_imbalance_med: float
    pbo: float
    sweep_speedup: float = float("nan")
    cscv_speedup: float = float("nan")

    @property
    def cores(self) -> int:
        return self.key[0] * self.key[1]


def aggregate_mpi(runs: list[MpiRun]) -> list[MpiConfig]:
    groups: dict[tuple, list[MpiRun]] = {}
    for r in runs:
        groups.setdefault((r.ranks, r.threads, r.nodes, r.dist, r.batch, r.transport, r.rebalance), []).append(r)
    out = []
    for key, rs in groups.items():
        sw = [r.sweep_s for r in rs]
        out.append(MpiConfig(key, len(rs), statistics.median(sw), min(sw), max(sw),
                             statistics.median(r.cscv_s for r in rs), statistics.median(r.cscv_comm_s for r in rs),
                             statistics.median(r.rank_imbalance for r in rs), rs[0].pbo))
    base = [c for c in out if c.cores == 1]
    if base:
        for c in out:
            c.sweep_speedup = base[0].sweep_med / c.sweep_med
            if c.cscv_med > 0 and base[0].cscv_med > 0:
                c.cscv_speedup = base[0].cscv_med / c.cscv_med
    out.sort(key=lambda c: (c.key[2], c.key[5], c.key[6], c.key[3], c.key[4], c.cores, -c.key[0]))
    return out


def summarize_mpi(directory: str | Path) -> int:
    runs = load_mpi_runs(directory)
    configs = aggregate_mpi(runs)
    with open(Path(directory) / "scaling.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["ranks", "threads", "cores", "nodes", "dist", "cscv_batch", "transport", "rebalance", "reps",
                    "sweep_med_s",
                    "sweep_min_s", "sweep_max_s", "cscv_med_s", "cscv_comm_med_s", "rank_imbalance", "pbo",
                    "sweep_speedup", "cscv_speedup"])
        for c in configs:
            w.writerow([*c.key[:2], c.cores, *c.key[2:], c.reps, f"{c.sweep_med:.6f}", f"{c.sweep_min:.6f}",
                        f"{c.sweep_max:.6f}", f"{c.cscv_med:.6f}", f"{c.cscv_comm_med:.6f}",
                        f"{c.rank_imbalance_med:.4f}", f"{c.pbo:.6f}", f"{c.sweep_speedup:.4f}", f"{c.cscv_speedup:.4f}"])
    print(f"{len(runs)} MPI runs; median over repetitions; speedups vs the 1 rank x 1 thread run")
    print(f"{'R':>3}x{'T':<3} {'nodes':>5} {'dist':>8} {'batch':>6} {'net':>6} {'rb':>2} {'n':>2} {'sweep_s':>9} {'spread':>7} "
          f"{'r-imb':>6} {'cscv_s':>8} {'comm_s':>7} {'S_sweep':>8} {'S_cscv':>7} {'pbo':>7}")
    for c in configs:
        R, T, nodes, dist, batch, tr, rb = c.key
        spread = 100 * (c.sweep_max - c.sweep_min) / c.sweep_med
        print(f"{R:>3}x{T:<3} {nodes:>5} {dist:>8} {batch:>6} {tr:>6} {int(rb):>2} {c.reps:>2} {c.sweep_med:>9.3f} {spread:>6.1f}% "
              f"{c.rank_imbalance_med:>6.3f} {c.cscv_med:>8.3f} {c.cscv_comm_med:>7.3f} {c.sweep_speedup:>8.2f} "
              f"{c.cscv_speedup:>7.2f} {c.pbo:>7.4f}")
    hashes = {r.hash for r in runs}
    pbos = {r.pbo for r in runs}
    ok = len(hashes) <= 1 and len(pbos) <= 1
    print("results hash and PBO identical across all runs" if ok else
          f"MISMATCH: {len(hashes)} results hashes, {len(pbos)} PBO values")
    return 0 if ok else 1
