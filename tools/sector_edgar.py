"""Sector labels for every stock in the panel, delisted ones included, from SEC EDGAR SIC codes.

The Yahoo labels of tools/sector_explorer.py cover only today's survivors. EDGAR keeps every filer ever,
dead or alive, with its Standard Industrial Classification code, so this script assigns each panel symbol
a sector by (1) ticker, for companies EDGAR still lists under that ticker, and (2) company name, for the
rest, via the public name-to-CIK index. SIC codes are mapped to the Fama-French 12 industries, the
standard academic sector scheme. The SIC of a dead company is the one on its last filing, close to
point in time for our purpose. Coverage is reported; unmatched names are left out of the sector tables.

    python tools/sector_edgar.py names      # company names from the EODHD symbol lists (needs EODHD_API_TOKEN)
    python tools/sector_edgar.py match      # SEC: tickers + names -> CIK -> SIC (cached, ~10 requests/s)
    python tools/sector_edgar.py compute    # results/sectors/us_eodhd_pit_top500/sectors_edgar.{json,txt}

SEC asks automated clients to identify themselves in the User-Agent header. Exploratory, not in the report.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import sys
import time
from pathlib import Path

import numpy as np
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
from hpcta import io  # noqa: E402
from hpcta.metrics import sharpe  # noqa: E402
from conditional_selection import GROUP_NAMES, buy_and_hold_monthly, month_starts  # noqa: E402

NAME = "us_eodhd_pit_top500"
NAMES_MANIFEST = ROOT / "data/manifests/us_panel_names.json"
SIC_MANIFEST = ROOT / "data/manifests/us_sic_edgar.json"
SEC_RAW = ROOT / "data/raw/sec"
UA = {"User-Agent": "hpcta research script admin@example.com",  # SEC wants "name email"; a github.com URL in it gets a 403
      "Accept-Encoding": "gzip, deflate"}
MIN_ASSETS = 5

# Fama-French 12 industries by SIC range (Kenneth French's data library definitions).
FF12 = [
    ("Consumer non-durables", [(100, 999), (2000, 2399), (2700, 2749), (2770, 2799), (3100, 3199), (3940, 3989)]),
    ("Consumer durables", [(2500, 2519), (2590, 2599), (3630, 3659), (3710, 3711), (3714, 3714), (3716, 3716),
                           (3750, 3751), (3792, 3792), (3900, 3939), (3990, 3999)]),
    ("Manufacturing", [(2520, 2589), (2600, 2699), (2750, 2769), (3000, 3099), (3200, 3569), (3580, 3629),
                       (3700, 3709), (3712, 3713), (3715, 3715), (3717, 3749), (3752, 3791), (3793, 3799),
                       (3830, 3839), (3860, 3899)]),
    ("Energy", [(1200, 1399), (2900, 2999)]),
    ("Chemicals", [(2800, 2829), (2840, 2899)]),
    ("Business equipment (tech)", [(3570, 3579), (3660, 3692), (3694, 3699), (3810, 3829), (7370, 7379)]),
    ("Telecom", [(4800, 4899)]),
    ("Utilities", [(4900, 4949)]),
    ("Shops (retail, wholesale)", [(5000, 5999), (7200, 7299), (7600, 7699)]),
    ("Health", [(2830, 2839), (3693, 3693), (3840, 3859), (8000, 8099)]),
    ("Finance", [(6000, 6999)]),
]


def ff12(sic: int | None) -> str:
    if not sic:
        return ""
    for name, ranges in FF12:
        if any(lo <= sic <= hi for lo, hi in ranges):
            return name
    return "Other"


def norm(name: str) -> str:
    s = name.upper()
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    s = re.sub(r"\b(THE|INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|PLC|LLC|LP|HOLDINGS?|GROUP|"
               r"TRUST|SA|NV|AG|DE|NEW|OLD|CL|CLASS|A|B|COM|COMMON|STOCK|SHS|SHARES|ADR|ADS|ORD)\b", " ", s)
    return " ".join(s.split())


def eodhd_names() -> dict:
    tok = os.environ.get("EODHD_API_TOKEN")
    if not tok:
        sys.exit("set EODHD_API_TOKEN")
    P = io.load_dataset(ROOT / "data/processed" / f"{NAME}.h5")
    def base(s):  # panel codes carry "_old" and "~n" (duplicate series) suffixes
        return re.sub(r"~\d+$", "", s).replace("_old", "")
    want = {base(s).replace("-", "."): s for s in P.symbols}
    want.update({base(s): s for s in P.symbols})
    want.update({s: s for s in P.symbols})
    out = {}
    for ex in ("NYSE", "NASDAQ"):
        for delisted in (0, 1):
            r = requests.get(f"https://eodhd.com/api/exchange-symbol-list/{ex}",
                             params=dict(api_token=tok, fmt="json", delisted=delisted), timeout=180)
            r.raise_for_status()
            for row in r.json():
                code = row.get("Code", "")
                if code in want and want[code] not in out:
                    out[want[code]] = dict(name=row.get("Name", ""), exchange=ex, delisted=bool(delisted),
                                           isin=row.get("Isin") or "", type=row.get("Type", ""))
    missing = [s for s in P.symbols if s not in out]
    print(f"{len(out)}/{len(P.symbols)} panel symbols named; missing: {missing[:20]}{' ...' if len(missing) > 20 else ''}")
    NAMES_MANIFEST.write_text(json.dumps(out, indent=0, sort_keys=True), encoding="utf-8")
    return out


def sec_get(url: str, sess: requests.Session, tries: int = 4):
    for k in range(tries):
        r = sess.get(url, headers=UA, timeout=60)
        if r.status_code == 200:
            return r
        if r.status_code == 404:
            return None
        time.sleep(2 ** k)
    return None


def match() -> dict:
    names = json.loads(NAMES_MANIFEST.read_text(encoding="utf-8"))
    cache = json.loads(SIC_MANIFEST.read_text(encoding="utf-8")) if SIC_MANIFEST.exists() else {}
    sess = requests.Session()
    SEC_RAW.mkdir(parents=True, exist_ok=True)
    # 1. current tickers -> CIK
    tick = SEC_RAW / "company_tickers.json"
    if not tick.exists():
        tick.write_bytes(sec_get("https://www.sec.gov/files/company_tickers.json", sess).content)
    by_ticker = {v["ticker"].upper(): int(v["cik_str"]) for v in json.loads(tick.read_text(encoding="utf-8")).values()}
    # 2. every name ever -> CIK (one 80 MB text file: "NAME:CIK:")
    look = SEC_RAW / "cik-lookup-data.txt"
    if not look.exists():
        r = sec_get("https://www.sec.gov/Archives/edgar/cik-lookup-data.txt", sess)
        look.write_bytes(r.content)
    by_name: dict[str, int] = {}
    with open(look, encoding="latin-1") as f:
        for line in f:
            parts = line.rstrip("\n").split(":")
            if len(parts) >= 3 and parts[-2].isdigit():
                nm = norm(":".join(parts[:-2]))
                if nm and nm not in by_name:
                    by_name[nm] = int(parts[-2])
    print(f"SEC index: {len(by_ticker):,} tickers, {len(by_name):,} names")
    # 3. resolve each panel symbol
    todo = [s for s in names if s not in cache]
    for k, s in enumerate(todo):
        base = re.sub(r"~\d+$", "", s).replace("_old", "").upper().replace(".", "-")
        cik, how = None, ""
        if base in by_ticker and not names[s]["delisted"]:
            cik, how = by_ticker[base], "ticker"
        else:
            nm = norm(names[s]["name"])
            if nm in by_name:
                cik, how = by_name[nm], "name"
            else:  # try without the last word (e.g. "XYZ TECHNOLOGIES" vs "XYZ TECHNOLOGIES CORP" already stripped)
                words = nm.split()
                for n in range(len(words) - 1, 1, -1):
                    cand = " ".join(words[:n])
                    if cand in by_name:
                        cik, how = by_name[cand], f"name_prefix{n}"
                        break
        rec = dict(cik=cik, how=how, sic=None, sic_desc="", sector="")
        if cik:
            r = sec_get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", sess)
            if r is not None:
                j = r.json()
                sic = int(j["sic"]) if str(j.get("sic", "")).isdigit() else None
                rec.update(sic=sic, sic_desc=j.get("sicDescription", ""), sector=ff12(sic),
                           edgar_name=j.get("name", ""), tickers=j.get("tickers", [])[:3])
            time.sleep(0.11)
        cache[s] = rec
        if k % 50 == 0:
            print(f"  {k}/{len(todo)}", flush=True)
            SIC_MANIFEST.write_text(json.dumps(cache, indent=0, sort_keys=True), encoding="utf-8")
    SIC_MANIFEST.write_text(json.dumps(cache, indent=0, sort_keys=True), encoding="utf-8")
    n_cik = sum(1 for v in cache.values() if v["cik"])
    n_sec = sum(1 for v in cache.values() if v["sector"])
    print(f"matched {n_cik}/{len(cache)} to a CIK, {n_sec} with a sector")
    return cache


def nan_sharpe(x: np.ndarray) -> float:
    x = x[np.isfinite(x)]
    return float(sharpe(x, 12.0)) if len(x) > 2 else float("nan")


def compute(out_dir: Path) -> None:
    P = io.load_dataset(ROOT / "data/processed" / f"{NAME}.h5")
    labels = json.loads(SIC_MANIFEST.read_text(encoding="utf-8"))
    R = np.load(ROOT / "data/processed" / f"{NAME}_group_monthly_scaling.npz")["R"]
    starts = month_starts(P.time)
    M = len(starts)
    BH = buy_and_hold_monthly(P, starts)
    member = P.mask[starts].astype(bool)
    sector_of = np.array([labels.get(s, {}).get("sector", "") for s in P.symbols])
    T = P.close.shape[0]
    delisted = P.last < T - 5
    # coverage, weighted by membership months
    mm = member.sum(0)
    cov_all = float(mm[sector_of != ""].sum() / mm.sum())
    cov_dead = float(mm[(sector_of != "") & delisted].sum() / max(1, mm[delisted].sum()))
    sectors = sorted({v for v in sector_of if v}, key=lambda v: -int(mm[sector_of == v].sum()))
    half = M // 2
    train, test = np.arange(M) < half, np.arange(M) >= half
    out = dict(dataset=NAME, source="SEC EDGAR SIC -> Fama-French 12 industries", months=int(M), half=int(half),
               assets=int(P.A), labelled=int((sector_of != "").sum()), labelled_delisted=int(((sector_of != "") & delisted).sum()),
               delisted=int(delisted.sum()), coverage_membership=cov_all, coverage_membership_delisted=cov_dead,
               groups=GROUP_NAMES, sectors=[],
               first_month=str(P.time[starts[0]].astype("datetime64[s]"))[:7],
               mid_month=str(P.time[starts[half]].astype("datetime64[s]"))[:7],
               last_month=str(P.time[starts[-1]].astype("datetime64[s]"))[:7])
    for sec in sectors + ["all labelled"]:
        in_sec = (sector_of == sec) if sec != "all labelled" else (sector_of != "")
        sel = member & in_sec[None, :]
        n = sel.sum(1)
        with np.errstate(invalid="ignore", divide="ignore"):
            cells = np.einsum("gma,ma->gm", R, sel.astype(float)) / n[None, :]
            bh = (BH * sel).sum(1) / n
        cells[:, n < MIN_ASSETS] = np.nan
        bh[n < MIN_ASSETS] = np.nan
        out["sectors"].append(dict(
            name=sec, stocks=int(in_sec.sum()), delisted=int((in_sec & delisted).sum()),
            avg_members=float(np.nanmean(np.where(n > 0, n, np.nan))),
            first_half=[round(nan_sharpe(cells[g, train]), 2) for g in range(len(GROUP_NAMES))],
            second_half=[round(nan_sharpe(cells[g, test]), 2) for g in range(len(GROUP_NAMES))],
            full=[round(nan_sharpe(cells[g]), 2) for g in range(len(GROUP_NAMES))],
            buy_and_hold=dict(first_half=round(nan_sharpe(bh[train]), 2), second_half=round(nan_sharpe(bh[test]), 2),
                              full=round(nan_sharpe(bh), 2))))
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "sectors_edgar.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    L = [f"Sector explorer, all names incl. delisted (SEC EDGAR SIC -> Fama-French 12): {out['labelled']}/{out['assets']} "
         f"stocks labelled ({out['labelled_delisted']}/{out['delisted']} delisted); coverage of membership months "
         f"{100 * cov_all:.0f}% (delisted names {100 * cov_dead:.0f}%); Sharpe per rule family, "
         f"{out['first_month']}..{out['mid_month']} -> {out['mid_month']}..{out['last_month']}", ""]
    for s in out["sectors"]:
        L.append(f"== {s['name']} ({s['stocks']} stocks, {s['delisted']} delisted, {s['avg_members']:.0f} members/month); "
                 f"buy-and-hold {s['buy_and_hold']['first_half']:.2f} -> {s['buy_and_hold']['second_half']:.2f}")
        for g, gn in enumerate(GROUP_NAMES):
            L.append(f"   {gn:14s}{s['first_half'][g]:6.2f} -> {s['second_half'][g]:5.2f}")
    txt = "\n".join(L)
    (out_dir / "sectors_edgar.txt").write_text(txt, encoding="utf-8")
    print(txt)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["names", "match", "compute"])
    ap.add_argument("--out", type=Path, default=ROOT / "results/sectors" / NAME)
    a = ap.parse_args()
    if a.cmd == "names":
        eodhd_names()
    elif a.cmd == "match":
        match()
    else:
        compute(a.out)


if __name__ == "__main__":
    main()
