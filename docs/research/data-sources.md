# Market data sources (researched 2026-10-28)

`[unverified]` = taken from third-party pages or memory, so check it before relying on it. Everything else
was checked on official vendor pages, PyPI, GitHub, or by listing the Binance S3 bucket directly.

| Source | Coverage | Delisted stocks? | Index membership? | Intraday | Cost | Licence / repo | Notes |
|---|---|---|---|---|---|---|---|
| **Sharadar** (Nasdaq Data Link) | US, ~1998→ [unverified start] | ✅ | ✅ (`SP500` table) | ❌ | $39/mo or $299/yr (prices only, personal use) | personal use, no redistribution [unverified] | Bulk REST/Python download on any OS |
| **Norgate** Platinum/Diamond | US from 1990 / 1950 | ✅ | ✅ (`index_constituent_timeseries`) | ❌ | $346.50 / 6 mo (Platinum) | no redistribution [unverified] | Windows-only updater app, `norgatedata` Python package |
| **WRDS / CRSP** | daily from 1962 | ✅ incl. delisting returns | ✅ | ❌ | free *if the university subscribes* | strictly no redistribution | academic gold standard |
| **EODHD** | 30+ yrs EOD, ~26k delisted US tickers | partial (pre-2018 prices only) | ? | US 1m from 2004 | €19.99/mo; 50% student discount | personal vs commercial plans | 100k API calls/day |
| **Tiingo** | 30+ yrs | not documented | ❌ | IEX only | free / $30 mo | internal use only | free tier: 500 symbols/mo |
| **FirstRate Data** | US 2000–2026, 16k tickers incl. 7k delisted | ✅ | ❌ | 1m/5m/30m/1h | ~$300–400 one-off [unverified] | perpetual licence, no republication | adjusted + unadjusted |
| **yfinance** | live tickers only | ❌ | ❌ | 1m for last ~30 days only | free | "personal use only" | v1.7.0 (Aug 2026); rate limits and IP blocks common |
| **Stooq** | daily | ❌ | ❌ | limited | free | unclear | API key needed since ~Mar 2026 |
| **fja05680/sp500** (GitHub) | S&P 500 membership 1996→ | – | ✅ (tickers only) | – | free | **MIT**, so it can go in the repo | hand-maintained; start ≥2001 (daily count drifts 487–507); ticker reuse is a trap |
| **Binance public archive** (data.binance.vision) | spot 2017-08→, USD-M futures 2020-01→ | ✅ delisted pairs kept | – | 1s / 1m klines, trades, aggTrades | free | **CC BY-NC-SA 4.0, non-commercial; live-trading use prohibited** | 757 USDT spot pairs, ~28k symbol-months, **~34 GB zipped (1m)**, ~1.2B rows; SHA-256 checksums; ticker reuse (LUNA) |
| Tardis.dev | tick + order book | – | – | ✅ | academic $350–650/mo | paid | overkill for now |

## Recommendation
- **Large-scale tier (free, main HPC dataset): Binance 1m spot klines, all USDT pairs.** These are big enough
  to create real I/O and memory pressure. Treat each pair as a time-bounded instrument, which also handles
  delisted pairs and reused tickers.
  ⚠ The licence forbids live-trading use. For later live trading, record our own data through the Binance
  API instead (normal practice anyway).
- **Rigorous equities tier: check WRDS/CRSP access at the university first. If there is none, buy Sharadar**
  (one month at $39 may be enough for a full download, but first check the terms on keeping data after
  cancelling).
- **Dev / fallback tier:** yfinance + fja05680 membership lists, clearly labelled *survivorship-biased*.
- **Synthetic tier:** a seeded generator (GBM / regime-switching) that controls the problem size exactly.
  It is used for scaling experiments, CI tests and the small reproducible input in `data/`.
- Repo policy: commit download scripts, checksums and manifests, never vendor data.

## Sources
norgatedata.com/stockmarketpackages.php · sharadar.com/subscribe · quantrocket.com/pricing/data/sharadar ·
eodhd.com/pricing · tiingo.com/about/pricing · firstratedata.com · pypi.org/project/yfinance ·
github.com/fja05680/sp500 · github.com/binance/binance-public-data (+ TERMS_AND_CONDITIONS.md) · tardis.dev

---

## Update 2026-10-28 — licence terms checked (one month paid, keep the data afterwards)
The professor confirmed there is **no WRDS/CRSP access**, and that large datasets should be stored on our
own machine, not the cluster.

| Vendor | One-month cost | Delisted coverage | Index membership | Keep data after cancelling? |
|---|---|---|---|---|
| **Sharadar** Prices, Full History | $39 | ✅ Dec 1997→, ~21k tickers, `permaticker`, `isdelisted` | ✅ `SP500` table | ❌ **NO**. [Terms §10](https://www.sharadar.com/terms): *"Within thirty (30) days of termination, delete … all copies of the Services Data"*, including bulk files and extracts; only derived results may be kept. §2/§3 also exclude "professional research" and acceptance on behalf of an educational institution |
| **EODHD** Historian (EOD All-World) | €19.99, **~€10 with the 50% student discount** | ✅ 26k+ dead US tickers, mostly from 2000. Names delisted before 2018 have **prices only** (no split/dividend records); reused tickers carry an `_old` suffix | ❌ | ⚠ **Probably yes.** The current and 2024 terms contain no deletion clause. "Non-Professional Users are permitted to store, manipulate, and analyze the data for private, non-commercial purposes." **Get written confirmation before paying** |
| Tiingo Power | $30 | ⚠ only ~8.2k ended tickers, almost all after 2014 | ❌ | unclear |
| Norgate trial | free | ✅ but only 2 years of history | ✅ | ❌ |
| QuantConnect free | free | ✅ 1998→, 27.5k symbols | ✅ | ❌ data may only be used inside their platform |

**Decision: EODHD Historian, one month at the student rate**, conditional on written confirmation that we
may keep the data. Sharadar's data quality is better, but its deletion clause defeats the purpose.

Mitigations for EODHD's weaknesses:
- **No index membership.** We define the universe ourselves and point-in-time: the **top-N US stocks by
  trailing 60-day median dollar volume, rebalanced monthly**. This is computable from the prices alone,
  survivorship-free because delisted names are included, and standard in academic work. As a cross-check
  we use the S&P 500 membership history from fja05680/sp500 (MIT).
- **Delisted names before 2018 may lack split adjustment.** A data-QC step flags split-like overnight
  jumps (ratios near 2, 3, 1/2, 1/3, …) with no matching return in the open, and corrects or excludes
  them. Every exclusion is logged in the dataset manifest.
- **History starts in 2000.** That gives 25 years of daily data, which is enough.
