"""Command-line entry point: `python -m hpcta <command> ...` (run `-h` for help)."""

from __future__ import annotations

import argparse
import json
import sys
import time

import numpy as np

from . import io, runmeta


def cmd_gen_synthetic(a) -> None:
    from .synthetic import SyntheticParams, generate

    t0 = time.perf_counter()
    p = SyntheticParams(periods_per_year=a.periods_per_year)
    panel = generate(a.assets, a.bars, a.seed, p)
    io.save_dataset(a.out, panel)
    print(f"wrote {a.out}: T={panel.T} A={panel.A} ({time.perf_counter() - t0:.2f}s)")


def cmd_make_grid(a) -> None:
    from .grid import load_grid
    from .strategies import FAMILY_NAMES

    vt = load_grid(a.grid)
    io.save_variants(a.out, vt)
    counts = {FAMILY_NAMES[f]: int(np.sum(vt.family == f)) for f in np.unique(vt.family)}
    print(f"wrote {a.out}: V={len(vt)} {counts}")


def cmd_sweep_ref(a) -> None:
    from .backtest import run_reference

    panel = io.load_dataset(a.data)
    vt = io.load_variants(a.variants)
    if a.max_variants:
        vt = vt.subset(slice(0, a.max_variants))
    params = dict(exec=a.exec, cost_bps=a.cost_bps, borrow_bps_annual=a.borrow_bps, n_blocks=a.blocks)
    meta = runmeta.collect("python-reference", params, dict(data=a.data, variants=a.variants))

    def progress(i, n):
        if not a.quiet and (i == n or i % max(1, n // 20) == 0):
            print(f"  {i}/{n} variants", file=sys.stderr, flush=True)

    res = run_reference(panel, vt, exec_mode=a.exec, cost_bps=a.cost_bps, borrow_bps_annual=a.borrow_bps,
                        n_blocks=a.blocks, debug=a.debug, progress=progress)
    res.metadata = {**meta, **res.metadata, "finished": runmeta.now_utc()}
    io.save_results(a.out, res)
    tm = res.metadata["timings"]
    print(f"wrote {a.out}: V={len(vt)} A={panel.A} T={panel.T} backtests={len(vt) * panel.A} "
          f"total={tm['total_s']:.2f}s signals={tm['signals_s']:.2f}s "
          f"bar-updates/s={res.metadata['bar_updates_per_s']:.3e}")
    if a.timing_json:
        with open(a.timing_json, "w") as f:
            json.dump(res.metadata, f, indent=2, default=str)


def cmd_cscv(a) -> None:
    from .cscv import asset_level_stats, cscv_from_stats, cscv_series

    r = io.load_results(a.results)
    S = a.blocks or (len(r.block_edges) - 1)
    t0 = time.perf_counter()
    if a.level == "portfolio":
        res = cscv_series(r.portfolio_returns, S)
    else:
        if S != len(r.block_edges) - 1:
            sys.exit("asset level uses the stored blocks; --blocks must match the sweep")
        res = cscv_from_stats(*asset_level_stats(r.block_count, r.block_sum, r.block_sumsq))
    out = dict(level=a.level, seconds=time.perf_counter() - t0, **res.summary())
    print(json.dumps(out, indent=2))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, indent=2)


def cmd_summary(a) -> None:
    from .metrics import max_drawdown, sharpe
    from .strategies import describe

    r = io.load_results(a.results)
    ppy = a.periods_per_year
    sr = sharpe(r.portfolio_returns, ppy)
    order = np.argsort(-sr)[: a.top]
    mdd = max_drawdown(r.portfolio_returns)
    print(f"{'rank':>4}  {'sharpe':>7}  {'maxDD':>6}  variant")
    for i, v in enumerate(order, 1):
        vt = r.variants
        print(f"{i:>4}  {sr[v]:7.3f}  {mdd[v]:6.1%}  {describe(int(vt.family[v]), vt.params[v], int(vt.mode[v]))}")


def cmd_scaling_summary(a) -> None:
    from .scaling import summarize

    sys.exit(summarize(a.dir))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="hpcta", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("gen-synthetic", help="generate a synthetic dataset")
    g.add_argument("--assets", type=int, required=True)
    g.add_argument("--bars", type=int, required=True)
    g.add_argument("--seed", type=int, default=42)
    g.add_argument("--periods-per-year", type=float, default=252.0)
    g.add_argument("--out", required=True)
    g.set_defaults(fn=cmd_gen_synthetic)

    g = sub.add_parser("make-grid", help="expand a TOML grid into a variant table")
    g.add_argument("--grid", required=True)
    g.add_argument("--out", required=True)
    g.set_defaults(fn=cmd_make_grid)

    g = sub.add_parser("sweep-ref", help="run the NumPy reference sweep")
    g.add_argument("--data", required=True)
    g.add_argument("--variants", required=True)
    g.add_argument("--out", required=True)
    g.add_argument("--exec", default="next_open", choices=["next_open", "next_close"])
    g.add_argument("--cost-bps", type=float, default=5.0)
    g.add_argument("--borrow-bps", type=float, default=25.0)
    g.add_argument("--blocks", type=int, default=16)
    g.add_argument("--max-variants", type=int, default=0)
    g.add_argument("--debug", action="store_true", help="store per-backtest positions/returns")
    g.add_argument("--timing-json")
    g.add_argument("--quiet", action="store_true")
    g.set_defaults(fn=cmd_sweep_ref)

    g = sub.add_parser("cscv", help="CSCV / PBO on a results file")
    g.add_argument("--results", required=True)
    g.add_argument("--level", default="portfolio", choices=["portfolio", "asset"])
    g.add_argument("--blocks", type=int, default=0)
    g.add_argument("--json")
    g.set_defaults(fn=cmd_cscv)

    g = sub.add_parser("summary", help="top variants by Sharpe")
    g.add_argument("--results", required=True)
    g.add_argument("--top", type=int, default=15)
    g.add_argument("--periods-per-year", type=float, default=252.0)
    g.set_defaults(fn=cmd_summary)

    g = sub.add_parser("scaling-summary", help="aggregate a scaling job's timing JSONs (writes scaling.csv)")
    g.add_argument("dir")
    g.set_defaults(fn=cmd_scaling_summary)

    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
