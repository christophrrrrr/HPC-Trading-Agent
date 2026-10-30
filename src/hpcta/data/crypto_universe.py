"""Survivorship-free crypto universe: every Binance USDT spot pair in the public archive (delisted pairs
included), ranked point-in-time by trailing quote volume each month.

Only crypto risk assets are kept. Excluded: stablecoins and fiat, tokenized gold, leveraged tokens, and
Binance's tokenized stocks/ETFs (e.g. AAPLB, NVDAB, SPYB: base ending in "B", first listed from June
2026; genuine crypto with a "B" suffix such as BNB, ARB, SHIB or TRB was listed years earlier).

    python -m hpcta crypto-candidates --raw data/raw/binance_1d_all --top 10 --since 2018-01-01 \
        --out data/manifests/crypto_top10_candidates.txt
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

import numpy as np

from .build import build_panel, load_checked
from .raw import RawStore

NOT_RISK_ASSETS = {
    "USDC", "BUSD", "TUSD", "USDP", "PAX", "DAI", "FDUSD", "USDS", "USDSB", "SUSD", "UST", "USTC", "USDD",
    "USDE", "RLUSD", "USD1", "BFUSD", "XUSD", "U", "EUR", "GBP", "AUD", "TRY", "BRL", "RUB", "NGN", "UAH",
    "ZAR", "IDRT", "BIDR", "BVND", "AEUR", "EURI", "PAXG", "XAUT", "WBTC", "WBETH", "BKRW",
}
LEVERAGED = re.compile(r"(UP|DOWN|BULL|BEAR)$")
TOKENIZED_EQUITY_FROM = int(datetime(2026, 6, 1, tzinfo=timezone.utc).timestamp())


def is_crypto_risk_asset(pair: str, first_time: int | None = None) -> bool:
    if not pair.endswith("USDT") or not pair.isascii() or not pair.isalnum():
        return False
    base = pair[:-4]
    if base in NOT_RISK_ASSETS or LEVERAGED.search(base):
        return False
    if base.endswith("B") and first_time is not None and first_time >= TOKENIZED_EQUITY_FROM:
        return False  # a tokenized stock or ETF
    return True


def candidates(daily_raw, top: int, since: str, lookback_days: int = 30, log=print) -> list[str]:
    """Pairs that were in the monthly top-N by trailing quote volume at least once since `since`."""
    store = RawStore(daily_raw, "binance")
    keep = []
    for s in store.symbols():
        raw = store.read(s)
        if len(raw) and is_crypto_risk_asset(s, int(raw.time[0])):
            keep.append(s)
    # >75% one-bar moves are real crashes in crypto (LUNA 2022): keep them, or the universe loses its losers
    series, _ = load_checked(store, keep, max_extreme=10**9, log=lambda *a: None)
    panel, _ = build_panel(series, start=since, top=top, lookback=lookback_days, min_obs=lookback_days // 2,
                           min_price=0.0, periods_per_year=365.0, equity_calendar=False, max_gap=10,
                           log=lambda *a: None)
    ever = np.flatnonzero(panel.mask.any(axis=0))
    out = sorted({panel.symbols[i].split("~")[0] for i in ever})
    log(f"{len(keep)} crypto risk assets in the archive; {len(out)} were in the monthly top {top} since {since}")
    return out
