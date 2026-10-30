"""List every spot pair with a USDT quote in Binance's public archive (data.binance.vision), including
delisted ones, minus stablecoins, fiat and leveraged tokens. Output: one symbol per line.

    python tools/binance_symbols.py --out data/manifests/binance_usdt_spot_symbols.txt

The archive keeps delisted pairs (e.g. BCCUSDT 2017-11 to 2018-11), so a universe built from this list
and point-in-time volume ranks has no survivorship bias from picking today's coins.
"""

from __future__ import annotations

import argparse
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

BUCKET = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
PREFIX = "data/spot/monthly/klines/"
NS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}

# not tradable risk assets for a trend/mean-reversion study: stablecoins, fiat, gold tokens, wrapped
EXCLUDE_BASE = {
    "USDC", "BUSD", "TUSD", "USDP", "PAX", "DAI", "FDUSD", "USDS", "USDSB", "SUSD", "UST", "USTC", "USDD",
    "EUR", "GBP", "AUD", "TRY", "BRL", "RUB", "NGN", "UAH", "ZAR", "IDRT", "BIDR", "BVND", "AEUR", "EURI",
    "PAXG", "XUSD", "USD1", "BFUSD", "WBTC", "WBETH", "BKRW",
}
LEVERAGED = re.compile(r"(UP|DOWN|BULL|BEAR)$")


def list_pairs(session: requests.Session) -> list[str]:
    out, marker = [], ""
    while True:
        r = session.get(BUCKET, params={"prefix": PREFIX, "delimiter": "/", "marker": marker}, timeout=60)
        r.raise_for_status()
        root = ET.fromstring(r.content)
        for cp in root.findall("s3:CommonPrefixes/s3:Prefix", NS):
            out.append(cp.text[len(PREFIX):].rstrip("/"))
        if root.findtext("s3:IsTruncated", namespaces=NS) != "true":
            return out
        marker = root.findall("s3:CommonPrefixes/s3:Prefix", NS)[-1].text


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    with requests.Session() as s:
        pairs = list_pairs(s)
    usdt = [p for p in pairs if p.endswith("USDT")]
    keep = sorted(p for p in usdt if p.isascii() and p.isalnum()
                  and p[:-4] not in EXCLUDE_BASE and not LEVERAGED.search(p[:-4]))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text("\n".join(keep) + "\n", encoding="utf-8")
    print(f"{len(pairs)} spot pairs in the archive, {len(usdt)} quoted in USDT, {len(keep)} kept -> {a.out}")


if __name__ == "__main__":
    main()
