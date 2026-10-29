"""Per-symbol raw bar store.

One gzip CSV per symbol: ``time,open,high,low,close,volume,adj``.
* ``open/high/low/close/volume`` are **as traded** (not split-adjusted), so dollar volume and price
  filters see what a trader saw at the time (no look-ahead from later splits).
* ``adj`` is the total-return factor: adjusted price = raw price × adj (splits and dividends).
* ``time`` is unix seconds (UTC); daily bars use 00:00 UTC of the trading date.

``manifest.json`` in the store directory records, per symbol, the source, row count, date range,
SHA-256 of the file and fetch time, plus symbols that could not be fetched.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

COLUMNS = ("time", "open", "high", "low", "close", "volume", "adj")


@dataclass
class RawSeries:
    symbol: str
    time: np.ndarray  # int64 unix seconds, strictly increasing
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray
    adj: np.ndarray

    def __len__(self) -> int:
        return len(self.time)

    def validate(self) -> None:
        n = len(self.time)
        for c in COLUMNS[1:]:
            if len(getattr(self, c)) != n:
                raise ValueError(f"{self.symbol}: column {c} has the wrong length")
        if n > 1 and not np.all(np.diff(self.time) > 0):
            raise ValueError(f"{self.symbol}: time is not strictly increasing")

    def subset(self, keep: np.ndarray) -> "RawSeries":
        return RawSeries(self.symbol, *(getattr(self, c)[keep] for c in COLUMNS))

    @property
    def adj_close(self) -> np.ndarray:
        return self.close * self.adj

    @property
    def adj_open(self) -> np.ndarray:
        return self.open * self.adj


def safe_name(symbol: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in symbol)


class RawStore:
    def __init__(self, root: str | Path, source: str):
        self.root = Path(root)
        self.source = source
        self.root.mkdir(parents=True, exist_ok=True)
        mf = self.root / "manifest.json"
        self.manifest = json.loads(mf.read_text()) if mf.exists() else {"source": source, "symbols": {}, "failed": {}}

    def path(self, symbol: str) -> Path:
        return self.root / f"{safe_name(symbol)}.csv.gz"

    def has(self, symbol: str) -> bool:
        return symbol in self.manifest["symbols"] and self.path(symbol).exists()

    def write(self, s: RawSeries, note: str = "") -> None:
        s.validate()
        buf = io.StringIO()
        buf.write(",".join(COLUMNS) + "\n")
        for row in zip(s.time, s.open, s.high, s.low, s.close, s.volume, s.adj):
            buf.write(f"{int(row[0])}," + ",".join(repr(float(x)) for x in row[1:]) + "\n")
        data = gzip.compress(buf.getvalue().encode(), mtime=0)
        self.path(s.symbol).write_bytes(data)
        self.manifest["symbols"][s.symbol] = dict(
            file=self.path(s.symbol).name, rows=len(s), sha256=hashlib.sha256(data).hexdigest(),
            first=_iso(s.time[0]) if len(s) else None, last=_iso(s.time[-1]) if len(s) else None,
            fetched=datetime.now(timezone.utc).isoformat(timespec="seconds"), note=note)
        self.manifest["failed"].pop(s.symbol, None)

    def fail(self, symbol: str, reason: str) -> None:
        self.manifest["failed"][symbol] = reason

    def read(self, symbol: str) -> RawSeries:
        text = gzip.decompress(self.path(symbol).read_bytes()).decode()
        arr = np.loadtxt(io.StringIO(text), delimiter=",", skiprows=1, ndmin=2)
        if arr.size == 0:
            arr = np.zeros((0, len(COLUMNS)))
        return RawSeries(symbol, arr[:, 0].astype(np.int64), *(arr[:, i] for i in range(1, len(COLUMNS))))

    def symbols(self) -> list[str]:
        return sorted(s for s in self.manifest["symbols"] if self.path(s).exists())

    def save_manifest(self) -> None:
        (self.root / "manifest.json").write_text(json.dumps(self.manifest, indent=1, sort_keys=True))


def _iso(t: int) -> str:
    return datetime.fromtimestamp(int(t), tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
