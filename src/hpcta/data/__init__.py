"""Real-data pipeline: fetch raw bars per symbol, quality-check them, select a point-in-time universe and
assemble the canonical panel (ENGINE.md §2). Raw and processed data stay on the local machine
(data/raw, data/processed; git-ignored); only code, manifests and checksums are committed.

    raw.py       per-symbol bar store (CSV.gz) + manifest
    sources.py   adapters: Yahoo (dev, survivorship-biased), EODHD (incl. delisted), Binance (crypto)
    qc.py        data-quality checks and conservative repairs, every change logged
    universe.py  monthly top-N by trailing median dollar volume, no look-ahead
    build.py     raw bars -> Panel (adjusted prices, mask, first/last), equity and crypto
"""
