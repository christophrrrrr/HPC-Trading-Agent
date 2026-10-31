"""Sector explorer (survivors only): which rule families did what in which sector.

Sector labels come from Yahoo Finance for the stocks that are still listed at the end of the panel
(the delisted 76% have no point-in-time label we can get for free), so this view carries survivorship
bias and the dashboard says so. It reuses the per-family monthly returns cached by
tools/conditional_selection.py (data/processed/<name>_group_monthly_scaling.npz).

    python tools/sector_explorer.py --fetch     # look up sectors on Yahoo (cached in data/manifests/us_sectors_yahoo.json)
    python tools/sector_explorer.py             # compute results/sectors/us_eodhd_pit_top500/sectors.{json,txt}

Exploratory, not part of the report.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
from hpcta import io  # noqa: E402
from hpcta.metrics import sharpe  # noqa: E402
from conditional_selection import GROUP_NAMES, buy_and_hold_monthly, month_starts  # noqa: E402

NAME = "us_eodhd_pit_top500"
MANIFEST = ROOT / "data/manifests/us_sectors_yahoo.json"
MIN_ASSETS = 5


def survivors(P) -> list[str]:
    return [str(s) for s, last in zip(P.symbols, P.last) if last >= P.close.shape[0] - 5]


def fetch(symbols: list[str]) -> dict:
    import yfinance as yf
    cache = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    todo = [s for s in symbols if s not in cache]
    print(f"{len(symbols)} survivors, {len(todo)} to look up")
    for k, s in enumerate(todo):
        try:
            info = yf.Ticker(s.replace(".", "-")).info or {}
            cache[s] = dict(sector=info.get("sector") or "", industry=info.get("industry") or "")
        except Exception as e:  # noqa: BLE001
            cache[s] = dict(sector="", industry="", error=str(e)[:80])
        if k % 25 == 0:
            print(f"  {k}/{len(todo)}", flush=True)
            MANIFEST.write_text(json.dumps(cache, indent=0, sort_keys=True), encoding="utf-8")
        time.sleep(0.2)
    MANIFEST.write_text(json.dumps(cache, indent=0, sort_keys=True), encoding="utf-8")
    return cache


def nan_sharpe(x: np.ndarray) -> float:
    x = x[np.isfinite(x)]
    return float(sharpe(x, 12.0)) if len(x) > 2 else float("nan")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--out", type=Path, default=ROOT / "results/sectors" / NAME)
    a = ap.parse_args()
    P = io.load_dataset(ROOT / "data/processed" / f"{NAME}.h5")
    syms = survivors(P)
    labels = fetch(syms) if a.fetch else json.loads(MANIFEST.read_text(encoding="utf-8"))
    R = np.load(ROOT / "data/processed" / f"{NAME}_group_monthly_scaling.npz")["R"]  # [G, M, A]
    starts = month_starts(P.time)
    M = len(starts)
    BH = buy_and_hold_monthly(P, starts)
    member = P.mask[starts].astype(bool)
    sym = np.array([str(s) for s in P.symbols])
    sector_of = {s: labels.get(s, {}).get("sector", "") for s in syms}
    sectors = sorted({v for v in sector_of.values() if v}, key=lambda v: -sum(1 for s in syms if sector_of[s] == v))
    half = M // 2
    train, test = np.arange(M) < half, np.arange(M) >= half
    out = dict(dataset=NAME, months=int(M), half=int(half), survivors=len(syms),
               labelled=sum(1 for s in syms if sector_of[s]), groups=GROUP_NAMES, sectors=[],
               first_month=str(P.time[starts[0]].astype("datetime64[s]"))[:7],
               mid_month=str(P.time[starts[half]].astype("datetime64[s]"))[:7],
               last_month=str(P.time[starts[-1]].astype("datetime64[s]"))[:7])
    for sec in sectors + ["all survivors"]:
        in_sec = np.isin(sym, [s for s in syms if (sector_of[s] == sec or sec == "all survivors")])
        sel = member & in_sec[None, :]
        n = sel.sum(1)
        with np.errstate(invalid="ignore", divide="ignore"):
            cells = np.einsum("gma,ma->gm", R, sel.astype(float)) / n[None, :]
            bh = (BH * sel).sum(1) / n
        cells[:, n < MIN_ASSETS] = np.nan
        bh[n < MIN_ASSETS] = np.nan
        out["sectors"].append(dict(
            name=sec, stocks=int(in_sec.sum()), avg_members=float(np.nanmean(np.where(n > 0, n, np.nan))),
            first_half=[round(nan_sharpe(cells[g, train]), 2) for g in range(len(GROUP_NAMES))],
            second_half=[round(nan_sharpe(cells[g, test]), 2) for g in range(len(GROUP_NAMES))],
            full=[round(nan_sharpe(cells[g]), 2) for g in range(len(GROUP_NAMES))],
            buy_and_hold=dict(first_half=round(nan_sharpe(bh[train]), 2), second_half=round(nan_sharpe(bh[test]), 2),
                              full=round(nan_sharpe(bh), 2))))
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "sectors.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    L = [f"Sector explorer, survivors only ({len(syms)} stocks listed at the end, {out['labelled']} with a Yahoo sector); "
         f"annualised Sharpe of each rule family (equal weight over its variants) on the sector's members, "
         f"{out['first_month']}..{out['mid_month']} -> {out['mid_month']}..{out['last_month']}", ""]
    for s in out["sectors"]:
        L.append(f"== {s['name']} ({s['stocks']} stocks, {s['avg_members']:.0f} members/month on average); "
                 f"buy-and-hold {s['buy_and_hold']['first_half']:.2f} -> {s['buy_and_hold']['second_half']:.2f}")
        for g, gn in enumerate(GROUP_NAMES):
            L.append(f"   {gn:14s}{s['first_half'][g]:6.2f} -> {s['second_half'][g]:5.2f}")
    txt = "\n".join(L)
    (a.out / "sectors.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
