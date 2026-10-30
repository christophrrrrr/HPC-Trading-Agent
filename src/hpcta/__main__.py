"""Command-line entry point: `python -m hpcta <command> ...` (run `-h` for help)."""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

from . import io, runmeta


def _meta(implementation: str, a: argparse.Namespace, **inputs: str) -> dict:
    """Provenance for a JSON written by a CLI command: git SHA, versions, command, arguments, input hashes."""
    params = {k: v for k, v in vars(a).items() if k != "fn"}
    return {**runmeta.collect(implementation, params, inputs), "finished": runmeta.now_utc()}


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
            json.dump({**out, "meta": _meta("python-cscv", a, results=a.results)}, f, indent=2, default=str)


def cmd_summary(a) -> None:
    from .metrics import max_drawdown, sharpe
    from .strategies import describe

    from .metrics import deflated_sharpe

    r = io.load_results(a.results)
    ppy = a.periods_per_year or float(r.metadata.get("periods_per_year", 252.0))
    M = r.portfolio_returns
    sr = sharpe(M, ppy)
    order = np.argsort(-sr)[: a.top]
    mdd = max_drawdown(M)
    # Deflated Sharpe: the V variants are the trials (an upper bound on the independent trials, so
    # conservative); var_sr is the variance of the per-period Sharpe ratios across all variants.
    sr_pp = sharpe(M, 1.0)
    var_sr = float(np.var(sr_pp, ddof=1))
    print(f"{len(sr)} variants, {M.shape[1]} bars, {ppy:g} bars/year; DSR with N = {len(sr)} trials, "
          f"Var[SR] = {var_sr:.3g} (per bar)")
    print(f"{'rank':>4}  {'sharpe':>7}  {'maxDD':>6}  {'DSR':>5}  variant")
    for i, v in enumerate(order, 1):
        vt = r.variants
        dsr = deflated_sharpe(M[v], len(sr), var_sr)["dsr"]
        print(f"{i:>4}  {sr[v]:7.3f}  {mdd[v]:6.1%}  {dsr:5.3f}  "
              f"{describe(int(vt.family[v]), vt.params[v], int(vt.mode[v]))}")


def cmd_data_fetch(a) -> None:
    from .data import sources
    from .data.raw import RawStore

    store = RawStore(a.raw, a.source)
    if a.symbols.startswith("@"):  # @file: one symbol per line
        a.symbols = ",".join(x.strip() for x in Path(a.symbols[1:]).read_text(encoding="utf-8").split() if x.strip())
    if a.source == "binance":
        sources.fetch_binance(a.symbols.split(","), store, interval=a.interval, start=a.start[:7],
                              refresh=a.refresh, threads=a.threads)
        return
    if a.symbols:
        tickers = a.symbols.split(",")
    elif a.candidates == "sp500-history":
        tickers = sources.sp500_history_tickers(a.start, cache=Path(a.raw) / "sp500_ticker_start_end.csv")
    elif a.candidates == "eodhd-us":
        rows = sources.eodhd_symbols("US")
        if a.exchanges:
            keep = set(a.exchanges.split(","))
            rows = [r for r in rows if r.get("Exchange") in keep]
        tickers = sorted({r["Code"] for r in rows})
        Path(a.raw).mkdir(parents=True, exist_ok=True)
        (Path(a.raw) / "eodhd_symbols.json").write_text(json.dumps(rows), encoding="utf-8")
    else:
        tickers = [ln.strip() for ln in Path(a.candidates).read_text().splitlines() if ln.strip()]
    if a.limit:
        tickers = tickers[: a.limit]
    if a.source == "yahoo":
        sources.fetch_yahoo(tickers, store, start=a.start, refresh=a.refresh)
    else:
        sources.fetch_eodhd(tickers, store, start=a.start, refresh=a.refresh, threads=a.threads)
    print(f"store {a.raw}: {len(store.symbols())} symbols, {len(store.manifest['failed'])} failed")


def cmd_crypto_candidates(a) -> None:
    from .data.crypto_universe import candidates

    syms = candidates(a.raw, a.top, a.since, a.lookback_days)
    Path(a.out).write_text("\n".join(syms) + "\n", encoding="utf-8")
    print(f"wrote {a.out}")


def cmd_data_build(a) -> None:
    from . import io
    from .data.build import build_panel, load_checked
    from .data.raw import RawStore

    store = RawStore(a.raw, a.source or "")
    windows = None
    if a.clip_to_sp500:
        from .data.sources import sp500_membership_windows

        windows = sp500_membership_windows(cache=Path(a.raw) / "sp500_ticker_start_end.csv")
    # crypto: >75% moves are real crashes (e.g. LUNA 2022), not reused tickers; keep them (no survivorship bias)
    series, qc_reports = load_checked(store, windows=windows, max_extreme=2 if a.kind == "equity" else 10**9)
    equity = a.kind == "equity"
    panel, info = build_panel(
        series, start=a.start, end=a.end, top=a.top if a.top > 0 else None, lookback=a.lookback,
        min_obs=a.min_obs, min_price=a.min_price if equity else 0.0,
        periods_per_year=a.periods_per_year or (252.0 if equity else 8760.0), name=a.name,
        source=store.manifest.get("source", ""), equity_calendar=equity,
        extra_attrs=dict(survivorship_biased=bool(a.survivorship_biased), clipped_to_sp500=bool(a.clip_to_sp500)))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    io.save_dataset(a.out, panel)
    report = dict(name=a.name, out=str(a.out), raw=str(a.raw), sha256=_sha256(a.out), attrs=panel.attrs, **info,
                  failed_symbols=store.manifest.get("failed", {}), qc=qc_reports)
    if a.report:
        Path(a.report).parent.mkdir(parents=True, exist_ok=True)
        Path(a.report).write_text(json.dumps(report, indent=1, default=str))
    print(f"wrote {a.out} ({Path(a.out).stat().st_size / 1e6:.1f} MB), report {a.report}")


def _sha256(path) -> str:
    import hashlib

    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def cmd_compare(a) -> None:
    """How far two results files differ (e.g. the fast kernel against the naive reference)."""
    from .cscv import cscv_series

    A, B = io.load_results(a.a), io.load_results(a.b)
    out = {}
    for name in ("portfolio_returns", "block_sum", "block_sumsq"):
        x, y = getattr(A, name), getattr(B, name)
        rel = np.abs(x - y) / np.maximum(np.abs(x), 1e-12)
        out[name] = dict(bit_identical=float(np.mean(x == y)), max_rel=float(rel.max()),
                         frac_rel_gt_1e9=float(np.mean(rel > 1e-9)))
    S = len(A.block_edges) - 1
    pa, pb = cscv_series(A.portfolio_returns, S), cscv_series(B.portfolio_returns, S)
    out["pbo_portfolio"] = dict(a=pa.pbo, b=pb.pbo, same_best=float(np.mean(pa.best == pb.best)))
    print(json.dumps(out, indent=2))
    if a.json:
        Path(a.json).write_text(json.dumps({**out, "meta": _meta("python-compare", a)}, indent=2, default=str))


def cmd_export_bundle(a) -> None:
    from .bundle import export

    h = export(a.data, a.variants, a.out, exec_mode=a.exec, cost_bps=a.cost_bps, borrow_bps_annual=a.borrow_bps,
               n_blocks=a.blocks)
    print(f"bundle {a.out}: T={h['T']} A={h['A']} V={h['V']} S={h['S']}")


def cmd_import_bundle(a) -> None:
    from .bundle import import_results

    import_results(a.bundle, a.run, a.variants, a.data, a.out)
    print(f"wrote {a.out}")


def cmd_agents(a) -> None:
    from .agents import WalkForward, evaluate

    r = io.load_results(a.results)
    ppy = a.periods_per_year or float(r.metadata.get("periods_per_year", 252.0))
    daily = ppy <= 400
    wf = WalkForward(lookback=a.lookback or (504 if daily else 24 * 90),
                     step=a.step or (63 if daily else 24 * 7), embargo=a.embargo, switch_cost=a.switch_bps * 1e-4)
    bench = None
    if a.data:
        from .backtest import buy_and_hold

        par = r.metadata.get("params")
        par = par if isinstance(par, dict) else r.metadata
        bench = buy_and_hold(io.load_dataset(a.data), exec_mode=par.get("exec", "next_open"),
                             cost_bps=float(par.get("cost_bps", 5.0)))
    out = evaluate(r.portfolio_returns, ppy, wf, ks=tuple(a.k), etas=tuple(a.eta), blocks=a.blocks, benchmark=bench)
    O = out.pop("oos")
    names = [row["agent"] for row in out["agents"]]
    if bench is not None:
        O = np.vstack([O, out.pop("benchmark_oos")])
        names.append("buy_hold")
    # equity curves (log), sampled once per rebalance, for plotting
    logeq = np.cumsum(np.log1p(O), axis=1)[:, :: wf.step]
    out["equity_log_sampled"] = {n: [round(float(x), 6) for x in eq] for n, eq in zip(names, logeq)}
    print(f"walk-forward: lookback {wf.lookback}, step {wf.step}, embargo {wf.embargo}, switch cost "
          f"{wf.switch_cost * 1e4:g} bp; {out['walk_forward']['test_bars']} "
          f"OOS bars; PBO across {len(out['agents'])} agent configurations = {out['pbo_across_agents']:.3f}")
    print(f"{'agent':>9} {'OOS SR':>7} {'total':>8} {'maxDD':>6} {'DSR':>5} {'IS SR of pick':>13} {'turnover':>8}")
    for row in out["agents"]:
        print(f"{row['agent']:>9} {row['oos_sharpe']:7.3f} {row['oos_total_return']:8.1%} {row['oos_max_drawdown']:6.1%} "
              f"{row['dsr']:5.3f} {row['chosen_is_sharpe']:13.3f} {row['turnover_per_rebalance']:8.3f}")
    if bench is not None:
        b = out["benchmark"]
        print(f"{'buy_hold':>9} {b['oos_sharpe']:7.3f} {b['oos_total_return']:8.1%} {b['oos_max_drawdown']:6.1%}"
              "   (benchmark: equal weight long the universe; not a trial)")
    bs = out["bootstrap"]
    print(f"Sharpe differences, {bs['method']} (block {bs['block']} bars, {bs['n_boot']} resamples): diff [95% CI] p")
    for row in out["agents"]:
        cells = [f"{k[3:]}: {t['diff']:+.2f} [{t['ci_lo']:+.2f}, {t['ci_hi']:+.2f}] p={t['p']:.3f}"
                 for k in ("vs_equal", "vs_buy_hold") if (t := row.get(k))]
        print(f"{row['agent']:>9}  " + "   ".join(cells))
    if a.json:
        inputs = dict(results=a.results, **({"data": a.data} if a.data else {}))
        Path(a.json).write_text(json.dumps({**out, "meta": _meta("python-agents", a, **inputs)}, indent=1, default=str))


def cmd_robustness(a) -> None:
    from .backtest import buy_and_hold
    from .robustness import asset_level_filtered, dsr_table, pbo_bootstrap, reality_check

    t0 = time.perf_counter()
    r = io.load_results(a.results)
    P = io.load_dataset(a.data)
    ppy = float(r.metadata.get("periods_per_year", P.periods_per_year))
    block = a.boot_block or (21 if ppy <= 400 else 168)
    M = r.portfolio_returns
    S = len(r.block_edges) - 1
    par = r.metadata.get("params")
    par = par if isinstance(par, dict) else r.metadata
    out = dict(periods_per_year=ppy, bootstrap_block=block, n_blocks=S)

    out["dsr"] = d = dsr_table(M, ppy)
    print(f"DSR of the best variant (Sharpe {d['sharpe_annual']:.2f}); mean pairwise correlation "
          f"{d['effective']['mean_corr']:.3f}")
    for row in d["rows"]:
        print(f"  N = {row['n_trials']:7.1f} ({row['trials']:<19}) Var[SR] {row['variance']:<15} "
              f"SR0 {row['sr0_annual']:5.2f}/yr  DSR {row['dsr']:.3f}")

    bh = buy_and_hold(P, exec_mode=par.get("exec", "next_open"), cost_bps=float(par.get("cost_bps", 5.0)))
    X, b = M[:, 2:], bh[2:]  # the first two bars carry no position under the 2-bar lag
    sd, sdb = X.std(axis=1, ddof=1), b.std(ddof=1)
    vol_matched = X * np.where(sd > 0, sdb / np.where(sd > 0, sd, 1.0), 0.0)[:, None]
    out["reality_check"] = rc = {}
    for name, D in (("vs_buy_hold", X - b[None, :]), ("vs_buy_hold_vol_matched", vol_matched - b[None, :]),
                    ("vs_cash", X)):
        rc[name] = reality_check(D, block, a.n_boot, seed=a.seed)
    print(f"Reality Check / SPA, best of {M.shape[0]} variants (circular blocks of {block} bars, {a.n_boot} resamples):")
    for name, x in rc.items():
        print(f"  {name:<24} variants with higher mean {x['n_positive']:4d}  best t {x['best_t']:+5.2f}  "
              f"RC p {x['rc_p']:.3f}  SPA_c p {x['spa_c_p']:.3f}  SPA_l p {x['spa_l_p']:.3f}")

    out["pbo_portfolio"] = pb = pbo_bootstrap(M, S, block, a.n_boot_pbo, seed=a.seed)
    print(f"portfolio-level PBO {pb['observed']:.3f}; block bootstrap of the returns: mean {pb['bootstrap']['mean']:.3f} "
          f"[{pb['bootstrap']['q05']:.3f}, {pb['bootstrap']['q95']:.3f}]; no-skill null (demeaned): mean "
          f"{pb['null']['mean']:.3f} [{pb['null']['q05']:.3f}, {pb['null']['q95']:.3f}] ({a.n_boot_pbo} resamples, 5-95%)")

    if a.asset:
        out["asset_level"] = rows = asset_level_filtered(r, P.mask, tuple(a.fracs))
        print("asset-level PBO by minimum membership share in every block:")
        for x in rows:
            if x["pbo"] is None:
                print(f"  >= {x['min_member_frac']:4.0%}: {x['assets']:4d} assets qualify, skipped")
                continue
            print(f"  >= {x['min_member_frac']:4.0%}: {x['assets']:4d} assets, {x['strategies']:7d} strategies  PBO "
                  f"{x['pbo']:.3f}  median SR IS {x['median_sr_is'] * math.sqrt(ppy):5.2f} OOS "
                  f"{x['median_sr_oos'] * math.sqrt(ppy):5.2f}/yr  best absent OOS {x['share_best_absent_oos']:.1%}  "
                  f"PBO when present {x['pbo_best_present_oos']:.3f}")
    out["seconds"] = time.perf_counter() - t0
    if a.json:
        Path(a.json).write_text(json.dumps({**out, "meta": _meta("python-robustness", a, results=a.results, data=a.data)},
                                           indent=1, default=str))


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
    g.add_argument("--periods-per-year", type=float, default=0.0, help="0 = from the run metadata (fallback 252)")
    g.set_defaults(fn=cmd_summary)

    g = sub.add_parser("data-fetch", help="download raw bars into a local raw store (data/raw/...)")
    g.add_argument("--source", required=True, choices=["yahoo", "eodhd", "binance"])
    g.add_argument("--raw", required=True, help="raw store directory, e.g. data/raw/yahoo")
    g.add_argument("--candidates", default="sp500-history", help="sp500-history | eodhd-us | file with tickers")
    g.add_argument("--symbols", default="", help="comma-separated symbols/pairs, or @file with one per line (overrides --candidates)")
    g.add_argument("--threads", type=int, default=8, help="parallel downloads per Binance pair")
    g.add_argument("--start", default="2000-01-01")
    g.add_argument("--interval", default="1h", help="binance kline interval")
    g.add_argument("--limit", type=int, default=0)
    g.add_argument("--exchanges", default="", help="eodhd-us: keep only these exchanges, e.g. NYSE,NASDAQ")
    g.add_argument("--refresh", action="store_true")
    g.set_defaults(fn=cmd_data_fetch)

    g = sub.add_parser("crypto-candidates", help="pairs ever in the monthly top-N by volume (daily Binance store)")
    g.add_argument("--raw", required=True)
    g.add_argument("--top", type=int, required=True)
    g.add_argument("--since", required=True)
    g.add_argument("--lookback-days", type=int, default=30)
    g.add_argument("--out", required=True)
    g.set_defaults(fn=cmd_crypto_candidates)

    g = sub.add_parser("data-build", help="raw store -> canonical panel HDF5 (+ JSON report)")
    g.add_argument("--raw", required=True)
    g.add_argument("--source", default="")
    g.add_argument("--kind", default="equity", choices=["equity", "crypto"])
    g.add_argument("--out", required=True)
    g.add_argument("--report", default="")
    g.add_argument("--name", default="")
    g.add_argument("--start", default="2000-01-01")
    g.add_argument("--end", default=None)
    g.add_argument("--top", type=int, default=1000, help="universe size (0 = every listed asset)")
    g.add_argument("--lookback", type=int, default=60)
    g.add_argument("--min-obs", type=int, default=40)
    g.add_argument("--min-price", type=float, default=5.0)
    g.add_argument("--periods-per-year", type=float, default=0.0)
    g.add_argument("--survivorship-biased", action="store_true")
    g.add_argument("--clip-to-sp500", action="store_true",
                   help="keep each ticker only around its S&P 500 membership (Yahoo ticker-reuse guard)")
    g.set_defaults(fn=cmd_data_build)

    g = sub.add_parser("export-bundle", help="raw problem bundle for the standalone GPU engines")
    g.add_argument("--data", required=True)
    g.add_argument("--variants", required=True)
    g.add_argument("--out", required=True)
    g.add_argument("--exec", default="next_open", choices=["next_open", "next_close"])
    g.add_argument("--cost-bps", type=float, default=5.0)
    g.add_argument("--borrow-bps", type=float, default=25.0)
    g.add_argument("--blocks", type=int, default=16)
    g.set_defaults(fn=cmd_export_bundle)

    g = sub.add_parser("import-bundle", help="GPU engine raw outputs -> results HDF5")
    g.add_argument("--bundle", required=True)
    g.add_argument("--run", required=True, help="directory with portfolio.f64, bsum.f64, bsq.f64, run.json")
    g.add_argument("--variants", required=True)
    g.add_argument("--data", required=True)
    g.add_argument("--out", required=True)
    g.set_defaults(fn=cmd_import_bundle)

    g = sub.add_parser("agents", help="walk-forward selection agents on a sweep's portfolio returns")
    g.add_argument("--results", required=True)
    g.add_argument("--data", help="the sweep's dataset: adds the buy-and-hold benchmark of the universe")
    g.add_argument("--json")
    g.add_argument("--lookback", type=int, default=0, help="training bars (0 = 2 years daily / 90 days hourly)")
    g.add_argument("--step", type=int, default=0, help="rebalance bars (0 = quarterly daily / weekly hourly)")
    g.add_argument("--embargo", type=int, default=5)
    g.add_argument("--switch-bps", type=float, default=5.0, help="cost per unit of L1 weight change (bp)")
    g.add_argument("--k", type=int, nargs="+", default=[5, 20, 50])
    g.add_argument("--eta", type=float, nargs="+", default=[0.003, 0.01, 0.03])
    g.add_argument("--blocks", type=int, default=16)
    g.add_argument("--periods-per-year", type=float, default=0.0)
    g.set_defaults(fn=cmd_agents)

    g = sub.add_parser("robustness", help="DSR sensitivity, Reality Check/SPA, PBO bootstrap and null, "
                                          "asset-level PBO of well-sampled strategies")
    g.add_argument("--results", required=True)
    g.add_argument("--data", required=True, help="the sweep's dataset (membership mask, buy-and-hold benchmark)")
    g.add_argument("--json")
    g.add_argument("--boot-block", type=int, default=0, help="bootstrap block in bars (0 = 21 daily / 168 hourly)")
    g.add_argument("--n-boot", type=int, default=2000, help="Reality Check / SPA resamples")
    g.add_argument("--n-boot-pbo", type=int, default=200, help="PBO bootstrap resamples (each is a full CSCV)")
    g.add_argument("--asset", action="store_true", help="also the asset-level PBO by membership filter (slow)")
    g.add_argument("--fracs", type=float, nargs="+", default=[0.25, 0.5, 0.9])
    g.add_argument("--seed", type=int, default=0)
    g.set_defaults(fn=cmd_robustness)

    g = sub.add_parser("compare", help="differences between two results files (kernel agreement)")
    g.add_argument("a")
    g.add_argument("b")
    g.add_argument("--json")
    g.set_defaults(fn=cmd_compare)

    g = sub.add_parser("scaling-summary", help="aggregate a scaling job's timing JSONs (writes scaling.csv)")
    g.add_argument("dir")
    g.set_defaults(fn=cmd_scaling_summary)

    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
