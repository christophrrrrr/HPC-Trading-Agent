"""Offline tests of the real-data pipeline (no network): adapters, QC, universe, panel builder."""

from datetime import datetime, timezone

import numpy as np
import pytest

from hpcta import io
from hpcta.data import qc
from hpcta.data.build import build_panel
from hpcta.data.raw import RawSeries, RawStore
from hpcta.data.sources import binance_parse
from hpcta.data.universe import month_ends, top_n_membership

DAY = 86400


def days(start: str, n: int) -> np.ndarray:
    """n weekdays from start (UTC midnight)."""
    t = int(datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
    out = []
    while len(out) < n:
        if datetime.fromtimestamp(t, timezone.utc).weekday() < 5:
            out.append(t)
        t += DAY
    return np.array(out, dtype=np.int64)


def series(sym, close, volume=None, start="2020-01-01", adj=None, open_=None):
    close = np.asarray(close, float)
    n = len(close)
    return RawSeries(sym, days(start, n), close if open_ is None else np.asarray(open_, float), close * 1.01,
                     close * 0.99, close, np.full(n, 1e6) if volume is None else np.asarray(volume, float),
                     np.ones(n) if adj is None else np.asarray(adj, float))


def test_store_roundtrip(tmp_path):
    st = RawStore(tmp_path, "test")
    s = series("BRK.B", np.linspace(10, 20, 30))
    st.write(s)
    st.save_manifest()
    back = RawStore(tmp_path, "test").read("BRK.B")
    assert np.array_equal(back.time, s.time) and np.allclose(back.close, s.close)
    assert RawStore(tmp_path, "test").symbols() == ["BRK.B"]


def test_yahoo_unadjusts_splits():
    pd = pytest.importorskip("pandas")
    from hpcta.data.sources import yahoo_to_raw

    idx = pd.to_datetime(["2020-01-02", "2020-01-03", "2020-01-06", "2020-01-07"])
    df = pd.DataFrame({  # Yahoo: split-adjusted Close/Volume; 2:1 split effective 2020-01-06
        "Open": [50.0, 51, 52, 53], "High": [51.0, 52, 53, 54], "Low": [49.0, 50, 51, 52],
        "Close": [50.0, 51, 52, 53], "Adj Close": [49.0, 50, 51, 53], "Volume": [200.0, 200, 100, 100],
        "Dividends": [0.0, 0, 0, 0], "Stock Splits": [0.0, 0, 2.0, 0]}, index=idx)
    s = yahoo_to_raw("X", df)
    assert np.allclose(s.close, [100, 102, 52, 53])        # as traded before the split
    assert np.allclose(s.volume, [100, 100, 100, 100])     # shares as traded
    assert np.allclose(s.adj_close, [49, 50, 51, 53])      # total-return series unchanged
    assert s.time[0] == int(datetime(2020, 1, 2, tzinfo=timezone.utc).timestamp())


def test_qc_repairs_unadjusted_split_only_with_volume_signature():
    n = 80
    close = np.r_[np.full(40, 100.0), np.full(40, 50.0)] * np.linspace(1, 1.02, n)
    vol = np.r_[np.full(40, 1e6), np.full(40, 2e6)]  # twice the shares after a 2:1 split
    s, rep = qc.check(series("SPL", close, vol))
    assert len(rep.split_repairs) == 1 and rep.split_repairs[0][1] == 0.5
    r = s.adj_close[1:] / s.adj_close[:-1]
    assert np.max(np.abs(r - 1)) < 0.01  # the jump is gone

    crash, rep2 = qc.check(series("CRASH", close, np.full(n, 1e6)))  # same price path, no volume change
    assert rep2.split_repairs == []
    assert np.allclose(crash.adj_close, close)


def test_qc_ignores_large_moves_without_split_signature():
    # +25% and -50% days with modest volume changes (like AMZN 2001) must not be "repaired".
    close = np.r_[np.full(30, 40.0), np.full(30, 50.0), np.full(30, 25.0)]
    vol = np.r_[np.full(30, 1e6), np.full(30, 1.3e6), np.full(30, 1.2e6)]
    s, rep = qc.check(series("VOLATILE", close, vol))
    assert rep.split_repairs == [] and np.allclose(s.adj_close, close)


def test_qc_drops_bad_rows_and_flags_extremes():
    close = np.r_[np.full(10, 10.0), [0.0, np.nan], np.full(10, 10.0), np.full(10, 1.0)]
    s, rep = qc.check(series("BAD", close))
    assert rep.dropped_rows == 2 and len(s) == 30
    assert len(rep.extreme_moves) == 1


def test_universe_has_no_lookahead():
    t = days("2020-01-01", 130)
    T, A = len(t), 3
    price = np.full((T, A), 20.0)
    vol = np.array([[1e6, 2e6, 3e6]] * T)
    member, log = top_n_membership(price, vol, t, n=2, lookback=20, min_obs=10)
    ends = month_ends(t)
    assert not member[: ends[0] + 1].any()                      # nothing before the first ranking
    assert member[ends[0] + 1].tolist() == [False, True, True]  # top-2 by dollar volume
    # Changing the future must not change earlier membership.
    vol2 = vol.copy()
    vol2[ends[2] + 1:, 0] = 1e9
    member2, _ = top_n_membership(price, vol2, t, n=2, lookback=20, min_obs=10)
    assert np.array_equal(member[: ends[3] + 1], member2[: ends[3] + 1])
    assert member2[ends[3] + 1, 0]  # asset 0 joins after the ranking that first sees the new volume
    # Penny-stock filter.
    cheap = price.copy()
    cheap[:, 2] = 2.0
    member3, _ = top_n_membership(cheap, vol, t, n=2, lookback=20, min_obs=10)
    assert member3[ends[0] + 1].tolist() == [True, True, False]


def test_build_panel_valid_with_gaps_and_late_listing():
    a = series("AAA", np.linspace(10, 30, 120), start="2020-01-01")
    b = series("BBB", np.linspace(50, 40, 60), start="2020-03-02")  # lists later
    keep = np.ones(120, bool)
    keep[50:53] = False  # 3 missing bars inside AAA's life
    a = a.subset(keep)
    panel, info = build_panel({"AAA": a, "BBB": b}, start="2020-01-01", top=2, lookback=10, min_obs=5,
                              min_price=0, name="t", log=lambda *_: None)
    io.validate_dataset(panel)
    assert panel.symbols == ["AAA", "BBB"]
    assert info["forward_filled_bars"] == 3
    j = panel.symbols.index("BBB")
    assert panel.first[j] > 0 and np.isnan(panel.close[panel.first[j] - 1, j])
    i = panel.symbols.index("AAA")
    gap = np.flatnonzero(np.isin(panel.time, days("2020-01-01", 120)[50:53]))
    assert np.all(panel.mask[gap, i] == 0)  # no new holdings decided on a filled bar


@pytest.mark.parametrize("scale", [1000, 1_000_000])
def test_binance_parse_ms_and_us(scale):
    ts = 1735689600  # 2025-01-01
    rows = [["open_time", "o", "h", "l", "c", "v", "ct", "qv"], [str(ts * scale), "1", "2", "0.5", "1.5", "10", "0", "15"]]
    a = binance_parse(rows)
    assert a.shape == (1, 6) and a[0, 0] == ts and a[0, 5] == 15


def test_clip_to_windows():
    from hpcta.data.build import clip_to_windows

    s = series("COMS", np.linspace(10, 20, 400), start="2010-01-01")
    a, b = int(s.time[200]), int(s.time[250])
    c = clip_to_windows(s, [(a, b)], before_days=30, after_days=0)
    assert c.time[0] >= a - 30 * DAY and c.time[-1] == b
    assert len(clip_to_windows(s, [])) == 0


def test_long_gap_splits_instrument():
    from hpcta.data.build import split_at_gaps

    s = series("TWO", np.linspace(10, 20, 100), start="2010-01-01")
    keep = np.ones(100, bool)
    keep[40:70] = False  # 30-bar hole: two instruments
    keep[80:83] = False  # 3-bar hole: stays one instrument (forward-filled later)
    out = split_at_gaps({"TWO": s.subset(keep)}, s.time, max_gap=10)
    assert sorted(out) == ["TWO", "TWO~2"]
    assert len(out["TWO"]) == 40 and len(out["TWO~2"]) == 27
