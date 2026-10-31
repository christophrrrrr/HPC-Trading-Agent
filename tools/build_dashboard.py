"""Build the self-contained project dashboard (docs/dashboard/index.html) from the datasets and the
committed results. No server, no external libraries: the data is embedded as JSON and drawn with SVG.

    python tools/build_dashboard.py            # needs data/processed/*.h5 (see REPRODUCE.md §5)

Sections: the overfitting explorer (pick a training cut-off; every variant's in-sample vs out-of-sample
Sharpe), where the in-sample winner ranks out of sample (CSCV), walk-forward agents, HPC results, and two
exploratory sections not in the report: the momentum asset effect and a survivors-only sector explorer.
Per-variant portfolio returns are computed with the NumPy reference (hpcta.backtest, the oracle the C++
engines are tested against) and cached in data/processed/<name>_variant_returns.npz.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from datetime import datetime, timezone
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hpcta import io  # noqa: E402
from hpcta.backtest import buy_and_hold, execution_returns, held_positions, strategy_returns  # noqa: E402
from hpcta.grid import load_grid  # noqa: E402
from hpcta.strategies import FAMILY_NAMES, describe, target_states  # noqa: E402

R = ROOT / "results"
# survivorship-free panels: point-in-time top-N by trailing dollar volume over all listed AND delisted names
DATASETS = {
    "stocks": dict(name="us_eodhd_pit_top500", label="US stocks, daily, 2000-2026", job="julia_25819"),
    "crypto": dict(name="crypto_top10_pit_binance_1h", label="Crypto, hourly, 2018-2026", job="julia_25776"),
}
COST, BORROW = 5e-4, 25e-4

_P = _VT = _X = _DEN = None


def _init(name: str, grid: str) -> None:
    global _P, _VT, _X, _DEN
    _P = io.load_dataset(ROOT / "data/processed" / f"{name}.h5")
    _VT = load_grid(ROOT / grid)
    _X = execution_returns(_P, "next_open")
    U = _P.mask.sum(1).astype(float)
    _DEN = np.ones(_P.T)
    _DEN[2:] = np.maximum(1.0, U[:-2])


def _one(v: int):
    q = target_states(int(_VT.family[v]), _VT.params[v], _P.close, _P.first, _P.last)
    w = held_positions(q, int(_VT.mode[v]), _P.mask, _P.last)
    r = strategy_returns(w, _X, COST, BORROW / _P.periods_per_year)
    return v, r.sum(1) / _DEN


def variant_returns(name: str, grid: str, threads: int) -> np.ndarray:
    """[V, T] equal-weight portfolio returns of every variant (5 bp costs, 25 bp/yr borrow)."""
    cache = ROOT / "data/processed" / f"{name}_variant_returns.npz"
    if cache.exists():
        return np.load(cache)["R"]
    _init(name, grid)
    out = np.zeros((len(_VT), _P.T))
    with Pool(threads, initializer=_init, initargs=(name, grid)) as pool:
        for k, (v, r) in enumerate(pool.imap_unordered(_one, range(len(_VT)), chunksize=2)):
            out[v] = r
            if k % 100 == 0:
                print(f"  {name}: {k}/{len(_VT)} variants", flush=True)
    np.savez_compressed(cache, R=out)
    return out


def r6(x) -> list:
    return [float(f"{v:.6g}") for v in np.asarray(x).ravel()]


def r3(x) -> list:
    return [round(float(v), 3) for v in np.asarray(x).ravel()]


def explorer(key: str, grid: str, threads: int) -> dict:
    d = DATASETS[key]
    P = io.load_dataset(ROOT / "data/processed" / f"{d['name']}.h5")
    VT = load_grid(ROOT / grid)
    M = variant_returns(d["name"], grid, threads)
    bh = buy_and_hold(P)
    t = np.array([datetime.fromtimestamp(int(s), tz=timezone.utc) for s in P.time])
    years = np.array([x.year for x in t])
    months = np.array([x.year * 12 + x.month - 1 for x in t])
    ok = np.arange(P.T) >= 2  # no position before the 2-bar lag
    yrs = sorted(set(years[ok]))
    # per-year sufficient statistics (n, sum r, sum r^2): IS/OOS Sharpe for any cut-off in the browser
    stats = []
    for y in yrs:
        sel = ok & (years == y)
        stats.append([int(sel.sum()), M[:, sel].sum(1), (M[:, sel] ** 2).sum(1)])
    n = [s[0] for s in stats]
    s1 = np.stack([s[1] for s in stats], 1)
    s2 = np.stack([s[2] for s in stats], 1)
    # monthly cumulative log equity per variant and for buy-and-hold
    um = sorted(set(months[ok]))
    idx = {m: i for i, m in enumerate(um)}
    col = np.array([idx[m] for m in months[ok]])
    L = np.log1p(np.clip(M[:, ok], -0.99, None))
    mon = np.zeros((M.shape[0], len(um)))
    np.add.at(mon.T, col, L.T)
    bmon = np.zeros(len(um))
    np.add.at(bmon, col, np.log1p(np.clip(bh[ok], -0.99, None)))
    labels = [describe(int(VT.family[v]), VT.params[v], int(VT.mode[v])) for v in range(len(VT))]
    cum = np.cumsum(mon, axis=1)
    # the page only draws the in-sample winner of each cut-off: embed just those equity curves
    nn = np.array(n, dtype=float)
    winners = set()
    for c in range(1, len(yrs)):
        k = slice(0, c)
        N, A, B = nn[k].sum(), s1[:, k].sum(1), s2[:, k].sum(1)
        mu = A / N
        var = (B - N * mu * mu) / (N - 1)
        sr = np.where(var > 0, mu / np.sqrt(np.where(var > 0, var, 1)), 0.0)
        winners.add(int(np.argmax(sr)))
    return dict(
        label=d["label"], ppy=float(P.periods_per_year), years=[int(y) for y in yrs], n=n,
        s1=[r6(row) for row in s1], s2=[r6(row) for row in s2],
        months=[f"{m // 12}-{m % 12 + 1:02d}" for m in um],
        equity={str(v): r3(cum[v]) for v in sorted(winners)}, median=r3(np.median(cum, axis=0)),
        bh=r3(np.cumsum(bmon)), labels=labels, family=[FAMILY_NAMES[int(f)] for f in VT.family],
    )


def lambdas(key: str) -> dict:
    d = DATASETS[key]
    out = {}
    for level in ("asset", "portfolio"):
        rows = list(csv.DictReader(open(R / f"real/{d['name']}/{d['job']}/cscv_{level}_splits.csv")))
        lam = np.array([float(r["lambda"]) for r in rows])
        edges = np.arange(-6.0, 6.01, 0.5)
        h, _ = np.histogram(np.clip(lam, -5.999, 5.999), edges)
        out[level] = dict(edges=r3(edges), counts=[int(x) for x in h], pbo=float(np.mean(lam <= 0)),
                          n=int(len(lam)))
    rob = json.load(open(R / f"real/{d['name']}/{d['job']}/robustness.json"))
    filt = [x for x in rob.get("asset_level", []) if abs(x["min_member_frac"] - 0.5) < 1e-9]
    out["asset_well_sampled"] = filt[0]["pbo"] if filt else None
    return out


def agents(key: str) -> dict:
    d = DATASETS[key]
    a = json.load(open(R / f"real/{d['name']}/{d['job']}/agents.json"))
    P = io.load_dataset(ROOT / "data/processed" / f"{d['name']}.h5")
    wf = a["walk_forward"]
    eq = a["equity_log_sampled"]
    k = len(next(iter(eq.values())))
    bars = [min(wf["first_test_bar"] + i * wf["step"], P.T - 1) for i in range(k)]
    dates = [datetime.fromtimestamp(int(P.time[b]), tz=timezone.utc).strftime("%Y-%m-%d") for b in bars]
    keep = ["best", "top20", "equal", "hedge0.003", "buy_hold"]
    sharpe = {r["agent"]: r["oos_sharpe"] for r in a["agents"]}
    sharpe["buy_hold"] = a["benchmark"]["oos_sharpe"]
    return dict(dates=dates, series={s: r3(eq[s]) for s in keep if s in eq},
                sharpe={s: round(sharpe[s], 3) for s in keep if s in sharpe})


def hpc() -> dict:
    out = {"scaling": {}}
    for node, job in (("julia", "julia_25449"), ("haskell", "haskell_25450")):
        rows = list(csv.DictReader(open(R / f"scaling/omp_strong/{job}/scaling.csv")))
        for sched in ("dynamic,1", "static,0"):
            pts = [(int(r["threads"]), float(r["speedup"])) for r in rows if r["schedule"] == sched]
            if pts:
                out["scaling"][f"{node}, {sched.split(',')[0]}"] = sorted(pts)
    out["ladder"] = [["serial, naive kernel", 242.5], ["32 cores, static schedule", 17.5],
                     ["32 cores, dynamic schedule", 8.1], ["+ asset-major layout", 7.35],
                     ["+ O(1) rolling windows", 1.86], ["1 GPU, CUDA float32", 0.077]]
    rows = list(csv.DictReader(open(R / "gpu/profile/julia_25573/sizes.csv")))
    out["gpu_sizes"] = [[f"{r['assets']} x {int(r['bars']):,}", round(float(r["cpu_s"]) / float(r["gpu_total_s"]), 1)]
                        for r in rows]
    return out


def momentum(key: str) -> dict:
    """Exploratory: tools/momentum_asset_effect.py (survivorship-free cross-sectional momentum)."""
    return json.load(open(R / f"momentum/{DATASETS[key]['name']}/momentum.json"))


def sectors() -> dict | None:
    """Exploratory: tools/sector_explorer.py (Yahoo, survivors only) and tools/sector_edgar.py (SEC SIC, all names)."""
    out = {}
    for key, fn in (("yahoo", "sectors.json"), ("edgar", "sectors_edgar.json")):
        p = R / "sectors/us_eodhd_pit_top500" / fn
        if p.exists():
            out[key] = json.load(open(p))
    return out or None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--grid", default="configs/grids/scaling.toml")
    ap.add_argument("--threads", type=int, default=6)
    ap.add_argument("--out", type=Path, default=ROOT / "docs/dashboard/index.html")
    a = ap.parse_args()
    data = dict(
        built=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        explorer={k: explorer(k, a.grid, a.threads) for k in DATASETS},
        lambdas={k: lambdas(k) for k in DATASETS},
        agents={k: agents(k) for k in DATASETS},
        hpc=hpc(),
        momentum={k: momentum(k) for k in DATASETS},
        sectors=sectors(),
    )
    tpl = (ROOT / "tools/dashboard_template.html").read_text(encoding="utf-8")
    html = tpl.replace("/*__DATA__*/null", json.dumps(data, separators=(",", ":")))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(html, encoding="utf-8", newline="\n")
    print(f"wrote {a.out} ({a.out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
