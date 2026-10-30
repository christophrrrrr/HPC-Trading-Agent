from datetime import datetime, timezone

from hpcta.data.crypto_universe import is_crypto_risk_asset


def _t(y, m):
    return int(datetime(y, m, 1, tzinfo=timezone.utc).timestamp())


def test_crypto_risk_asset_filter():
    assert is_crypto_risk_asset("BTCUSDT", _t(2017, 8))
    assert is_crypto_risk_asset("LUNAUSDT", _t(2020, 8))          # crashed and delisted: kept
    assert is_crypto_risk_asset("BNBUSDT", _t(2017, 11))          # genuine crypto ending in B
    assert is_crypto_risk_asset("ARBUSDT", _t(2023, 3))
    assert not is_crypto_risk_asset("NVDABUSDT", _t(2026, 6))     # tokenized stock
    assert not is_crypto_risk_asset("SPYBUSDT", _t(2026, 7))      # tokenized ETF
    assert not is_crypto_risk_asset("USDCUSDT", _t(2018, 12))     # stablecoin
    assert not is_crypto_risk_asset("XAUTUSDT", _t(2024, 1))      # tokenized gold
    assert not is_crypto_risk_asset("BTCUPUSDT", _t(2020, 5))     # leveraged token
    assert not is_crypto_risk_asset("BTCBUSD", _t(2019, 1))       # not quoted in USDT
