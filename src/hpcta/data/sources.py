"""Source adapters. Each one turns a vendor's data into RawSeries in a RawStore (see raw.py).

* Yahoo (yfinance): development only. Live tickers only, so **survivorship-biased**. Yahoo's Close and
  Volume are split-adjusted; we undo the splits with the split events to recover as-traded values.
* EODHD: survivorship-free (includes delisted US tickers). Needs an API token (env EODHD_API_TOKEN);
  the public "demo" token serves a handful of symbols (AAPL.US, TSLA.US, AMZN.US, VTI.US), enough to
  test the adapter.
* Binance public archive (data.binance.vision): monthly kline zips with SHA-256 checksum files.
  Licence CC BY-NC-SA 4.0: research use only, no live trading on this data.
"""

from __future__ import annotations

import csv
import hashlib
import io
import os
import time
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

from .raw import RawSeries, RawStore

DAY = 86400

# --- candidate lists -------------------------------------------------------------------------------

SP500_HISTORY_URL = "https://raw.githubusercontent.com/fja05680/sp500/master/sp500_ticker_start_end.csv"


def _sp500_history_text(cache: str | Path | None) -> str:
    import requests

    text = None
    if cache and Path(cache).exists():
        text = Path(cache).read_text()
    if text is None:
        r = requests.get(SP500_HISTORY_URL, timeout=60)
        r.raise_for_status()
        text = r.text
        if cache:
            Path(cache).parent.mkdir(parents=True, exist_ok=True)
            Path(cache).write_text(text)
    return text


def sp500_history_tickers(since: str = "2000-01-01", cache: str | Path | None = None) -> list[str]:
    """Tickers that were S&P 500 members at any time since `since` (fja05680/sp500, MIT licence)."""
    out = set()
    for row in csv.DictReader(io.StringIO(_sp500_history_text(cache))):
        end = row.get("end_date") or "9999-12-31"
        if end >= since:
            out.add(row["ticker"].strip())
    return sorted(out)


def sp500_membership_windows(cache: str | Path | None = None) -> dict[str, list[tuple[int, int]]]:
    """ticker -> [(start, end)] unix seconds of its S&P 500 membership periods (end open = far future).

    Used to clip Yahoo data to the period in which a ticker belonged to the company that was in the
    index: Yahoo serves a historical ticker with the data of whoever holds the ticker *today*."""
    def ts(d: str) -> int:
        return int(datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())

    out: dict[str, list[tuple[int, int]]] = {}
    for row in csv.DictReader(io.StringIO(_sp500_history_text(cache))):
        end = row.get("end_date") or "2999-12-31"
        out.setdefault(row["ticker"].strip(), []).append((ts(row["start_date"]), ts(end)))
    return out


# --- Yahoo -----------------------------------------------------------------------------------------

def _yahoo_symbol(ticker: str) -> str:
    return ticker.replace(".", "-")


def yahoo_to_raw(symbol: str, df) -> RawSeries:
    """yfinance frame (auto_adjust=False, actions=True) -> as-traded RawSeries."""
    df = df.dropna(subset=["Close"])
    df = df[df["Close"] > 0]
    import pandas as pd

    t = (df.index.tz_localize(None) if df.index.tz is not None else df.index).normalize()
    secs = np.asarray((t - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1), dtype=np.int64)
    split = df["Stock Splits"].to_numpy(dtype=float) if "Stock Splits" in df else np.zeros(len(df))
    split = np.where(split > 0, split, 1.0)
    # F[t] = product of split ratios strictly after t: Yahoo's prices are divided by it, volume multiplied.
    after = np.cumprod(split[::-1])[::-1]
    F = np.append(after[1:], 1.0)
    close, adjc = df["Close"].to_numpy(float), df["Adj Close"].to_numpy(float)
    raw_close = close * F
    return RawSeries(
        symbol, secs,
        df["Open"].to_numpy(float) * F, df["High"].to_numpy(float) * F, df["Low"].to_numpy(float) * F,
        raw_close, df["Volume"].to_numpy(float) / F, adjc / raw_close)


def fetch_yahoo(tickers: list[str], store: RawStore, start: str = "2000-01-01", chunk: int = 40,
                pause: float = 2.0, refresh: bool = False, log=print) -> None:
    import yfinance as yf

    todo = [t for t in tickers if refresh or not store.has(t)]
    log(f"yahoo: {len(todo)} of {len(tickers)} tickers to fetch")
    for i in range(0, len(todo), chunk):
        part = todo[i:i + chunk]
        df = yf.download([_yahoo_symbol(t) for t in part], start=start, auto_adjust=False, actions=True,
                         group_by="ticker", threads=True, progress=False)
        for t in part:
            try:
                sub = df[_yahoo_symbol(t)] if len(part) > 1 else df
                s = yahoo_to_raw(t, sub)
                if len(s) == 0:
                    store.fail(t, "no rows")
                else:
                    store.write(s, note="yahoo; as-traded via split events; survivorship-biased")
            except Exception as e:  # noqa: BLE001 - record and continue
                store.fail(t, f"{type(e).__name__}: {e}")
        store.save_manifest()
        log(f"  {min(i + chunk, len(todo))}/{len(todo)} done, {len(store.manifest['failed'])} failed so far")
        time.sleep(pause)


# --- EODHD -----------------------------------------------------------------------------------------

EODHD = "https://eodhd.com/api"


def _eodhd_token(token: str | None) -> str:
    return token or os.environ.get("EODHD_API_TOKEN") or "demo"


def eodhd_symbols(exchange: str = "US", token: str | None = None, delisted: bool = True,
                  types: tuple[str, ...] = ("Common Stock",)) -> list[dict]:
    """Exchange symbol list incl. delisted tickers (needs a paid token)."""
    import requests

    out = []
    for flag in ((0, 1) if delisted else (0,)):
        r = requests.get(f"{EODHD}/exchange-symbol-list/{exchange}",
                         params=dict(api_token=_eodhd_token(token), fmt="json", delisted=flag), timeout=120)
        r.raise_for_status()
        for row in r.json():
            if row.get("Type") in types:
                row["Delisted"] = bool(flag)
                out.append(row)
    return out


def eodhd_to_raw(symbol: str, rows: list[dict]) -> RawSeries:
    rows = [r for r in rows if r.get("close") not in (None, 0) and r.get("adjusted_close") not in (None, 0)]
    secs = np.array([int(datetime.strptime(r["date"], "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
                     for r in rows], dtype=np.int64)
    col = lambda k: np.array([float(r.get(k) or np.nan) for r in rows])  # noqa: E731
    close = col("close")
    return RawSeries(symbol, secs, col("open"), col("high"), col("low"), close, col("volume"),
                     col("adjusted_close") / close)


def fetch_eodhd(tickers: list[str], store: RawStore, start: str = "2000-01-01", token: str | None = None,
                exchange: str = "US", refresh: bool = False, pause: float = 0.0, log=print, threads: int = 8) -> None:
    """One /eod call per ticker (the paid plan allows 100k calls/day), `threads` in parallel; 429/5xx are
    retried with backoff. Writes to the store from the main thread only."""
    from concurrent.futures import ThreadPoolExecutor

    import requests

    tok = _eodhd_token(token)
    todo = [t for t in tickers if refresh or not store.has(t)]
    log(f"eodhd: {len(todo)} of {len(tickers)} tickers to fetch (token {'demo' if tok == 'demo' else 'set'})")

    def get(sess, t):
        for attempt in range(6):
            try:
                r = sess.get(f"{EODHD}/eod/{t}.{exchange}", params=dict(api_token=tok, fmt="json", period="d",
                                                                         **{"from": start}), timeout=60)
            except requests.RequestException as e:  # noqa: PERF203
                if attempt == 5:
                    return t, None, f"{type(e).__name__}: {e}"
                time.sleep(2 ** attempt)
                continue
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(min(60, 2 ** attempt))
                continue
            if r.status_code != 200:
                return t, None, f"HTTP {r.status_code}"
            try:
                return t, r.json(), None
            except ValueError:
                return t, None, "bad JSON"
        return t, None, f"HTTP {r.status_code} after retries"

    with requests.Session() as sess, ThreadPoolExecutor(threads) as pool:
        for i, (t, rows, err) in enumerate(pool.map(lambda t: get(sess, t), todo), 1):
            if err:
                store.fail(t, err)
            else:
                try:
                    s = eodhd_to_raw(t, rows)
                    store.write(s, note="eodhd eod; raw OHLCV + adjusted_close") if len(s) else store.fail(t, "no rows")
                except Exception as e:  # noqa: BLE001
                    store.fail(t, f"{type(e).__name__}: {e}")
            if i % 500 == 0 or i == len(todo):
                store.save_manifest()
                log(f"  {i}/{len(todo)} done, {len(store.manifest['failed'])} failed so far")
    store.save_manifest()


# --- Binance public archive ------------------------------------------------------------------------

BINANCE = "https://data.binance.vision/data/spot/monthly/klines"
BINANCE_BUCKET = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"


def binance_archive_months(session, pair: str, interval: str) -> set[str] | None:
    """Months (YYYY-MM) for which the archive holds a monthly kline zip, from one bucket listing;
    None if the listing fails (the caller then probes month by month)."""
    import xml.etree.ElementTree as ET

    ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
    prefix = f"data/spot/monthly/klines/{pair}/{interval}/"
    try:
        r = session.get(BINANCE_BUCKET, params={"prefix": prefix}, timeout=60)
        r.raise_for_status()
        keys = [k.text for k in ET.fromstring(r.content).findall("s3:Contents/s3:Key", ns)]
    except Exception:
        return None
    out = set()
    for k in keys:
        name = k.rsplit("/", 1)[-1]
        if name.endswith(".zip"):
            out.add(name[len(pair) + len(interval) + 2:-4])
    return out


def _months(start: str, end: date | None = None):
    y, m = map(int, start.split("-")[:2])
    end = end or date.today().replace(day=1)
    while (y, m) < (end.year, end.month):
        yield f"{y:04d}-{m:02d}"
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def binance_parse(rows) -> np.ndarray:
    """Kline CSV rows -> array [n, 6] (open_time_s, o, h, l, c, quote_volume). Since 2025 the spot
    archive uses microsecond timestamps instead of milliseconds."""
    out = []
    for r in rows:
        if not r or not r[0].strip().isdigit():
            continue  # header line in some files
        ts = int(r[0])
        ts = ts // 1_000_000 if ts > 10**14 else ts // 1000
        out.append((ts, float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[7])))
    return np.array(out, dtype=np.float64).reshape(-1, 6)


def fetch_binance(pairs: list[str], store: RawStore, interval: str = "1h", start: str = "2018-01",
                  cache: str | Path | None = None, refresh: bool = False, log=print, threads: int = 8) -> None:
    """Monthly kline zips, checksum-verified. `volume` is stored in base units derived from the quote
    (USDT) volume, so close × volume is exactly the USDT traded in the bar."""
    import requests

    from concurrent.futures import ThreadPoolExecutor

    cache = Path(cache) if cache else store.root / "_zips"
    cache.mkdir(parents=True, exist_ok=True)

    def get(sess, url: str, timeout: int):
        """GET with retries: the archive answers 429/5xx under load; back off and try again."""
        for attempt in range(8):
            r = sess.get(url, timeout=timeout)
            if r.status_code not in (429, 500, 502, 503, 504):
                return r
            time.sleep(min(60, 2 ** attempt))
        return r

    def download(sess, name: str) -> bool:
        """Fetch one monthly zip into the cache (checksum-verified); False if the archive has none."""
        zpath = cache / name
        if zpath.exists():
            return True
        url = f"{BINANCE}/{name.split('-')[0]}/{interval}/{name}"
        r = get(sess, url, 120)
        if r.status_code == 404:
            return False
        r.raise_for_status()
        c = get(sess, url + ".CHECKSUM", 60)
        c.raise_for_status()
        if hashlib.sha256(r.content).hexdigest() != c.text.split()[0]:
            raise RuntimeError(f"checksum mismatch for {name}")
        zpath.write_bytes(r.content)
        return True

    with requests.Session() as sess, ThreadPoolExecutor(threads) as pool:
        for pair in pairs:
            if store.has(pair) and not refresh:
                continue
            wanted = list(_months(start))
            listed = binance_archive_months(sess, pair, interval)
            months = [ym for ym in wanted if listed is None or ym in listed]
            names = [f"{pair}-{interval}-{ym}.zip" for ym in months]
            ok = list(pool.map(lambda n: download(sess, n), names))
            missing = len(wanted) - sum(ok)
            parts = []
            for name, present in zip(names, ok):
                if not present:
                    continue
                with zipfile.ZipFile(cache / name) as z:
                    with z.open(z.namelist()[0]) as fh:
                        parts.append(binance_parse(csv.reader(io.TextIOWrapper(fh))))
            if not parts:
                store.fail(pair, "no monthly files")
                continue
            a = np.concatenate(parts)
            a = a[np.unique(a[:, 0], return_index=True)[1]]  # sorted, deduplicated
            n = len(a)
            store.write(RawSeries(pair, a[:, 0].astype(np.int64), a[:, 1], a[:, 2], a[:, 3], a[:, 4],
                                  a[:, 5] / np.where(a[:, 4] > 0, a[:, 4], np.nan), np.ones(n)),
                        note=f"binance spot {interval}; volume = quote volume / close (base units); "
                             f"{missing} months before listing/after delisting absent; CC BY-NC-SA 4.0")
            store.save_manifest()
            log(f"binance {pair}: {n} bars {datetime.fromtimestamp(a[0, 0], timezone.utc):%Y-%m-%d} -> "
                f"{datetime.fromtimestamp(a[-1, 0], timezone.utc):%Y-%m-%d}")
