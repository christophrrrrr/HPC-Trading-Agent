# HPC Trading Agent — How Overfit Is Your Backtest?

A parallel engine that backtests large grids of trading strategies on stock and crypto panels and measures
how overfit picking the best one is: Combinatorially Symmetric Cross-Validation (CSCV), the Probability of
Backtest Overfitting (PBO), the Deflated Sharpe Ratio, and walk-forward selection agents.
C++20 with OpenMP, MPI (hybrid, 1–2 nodes) and GPUs (CUDA, OpenACC), run through Slurm on the SciTech
cluster.

**Group 06:** Hernán Chacón Villaverde, Jad El Aawar, Adrià Fijo Garriga, Alex Antonio Garcia Perdriau,
Nicolás González Erales, Christoph Rintz.

**Report (PDF):** [docs/submission/Group06_Part2_Final_Report.pdf](docs/submission/Group06_Part2_Final_Report.pdf)
(source [docs/report/main.tex](docs/report/main.tex)) ·
**Slides (final video):** [PDF](docs/slides/Group06_Final_Video_Deck.pdf) / [PowerPoint](docs/slides/Group06_Final_Video_Deck.pptx) (the video uses the slides from our progress review; the 128-core results, run on 11 Dec after the one-day limit raise, and the one- vs two-node comparison are in the final report, Sec. 5 and Fig. A8) ·
**Video (11 min):** [docs/video/Group06_Final_Video.mp4](docs/video/Group06_Final_Video.mp4) ·
**Reproduce:** [REPRODUCE.md](REPRODUCE.md) · **Journal (what worked, what didn't):** [docs/JOURNAL.md](docs/JOURNAL.md) ·
**Licence:** [MIT](LICENSE) · **Interactive dashboard:** [docs/dashboard/index.html](docs/dashboard/index.html) (download and open in a browser; built by `tools/build_dashboard.py`; sections 5–6 are exploratory follow-ups not in the report: the momentum asset effect and a sector explorer with two label sources: SEC EDGAR SIC codes for all names including the delisted ones, and Yahoo for survivors only)

## Results at a glance

| | |
|---|---|
| Sweep: 918 variants × 1,000 assets × 5,040 bars (4.6·10⁹ bar updates) | 242.5 s serial → 8.3 s on 32 cores (29×, OpenMP; 55× on 64 and 97× on 128 cores under one-day limit raises) → 1.86 s with the O(1) kernel (130×) → **0.077 s on one GPU** (CUDA float32, incl. transfers) |
| Distributed CSCV, 918k strategies × 12,870 splits | 134 s → **4.96 s** on 32 cores (MPI × OpenMP, custom `Allreduce`); 184,756 splits in 52 s |
| Two nodes (Ethernet) | 16+16 cores as fast as 32 on one node with dynamic distribution; 32+32 cores (one-day 128-CPU limit) as fast as 64 on one node: sweep 4.35 vs 4.4–4.6 s, CSCV 3.05 vs 3.3 s; 64+64 (one-day 256-CPU limit) 2.2 / 2.0 s vs 2.8 / 3.1 s on one node (Fig. A8); ob1/TCP instead of UCX: 23 MB/s → 1.17 GB/s |
| US stocks 2000–2026 (survivorship-free: point-in-time top 500 of NYSE+NASDAQ incl. 16k delisted names), best stock × strategy picked in-sample | **PBO 0.46**, 0.12–0.17 when thinly sampled stocks are excluded; best backtest Sharpe 1.43 in-sample → 0.20 out of sample |
| Data-snooping tests over all 918 variants | White's Reality Check / Hansen's SPA: the strategies beat cash, none beats buy-and-hold of the universe (stocks p = 1.0, crypto p = 0.37); the Deflated Sharpe Ratio ranges 0.25–0.99 depending on the number of effective trials |
| Walk-forward agents | selecting on backtests loses significantly to equal weight (stocks: −0.51 Sharpe, p = 0.011); equal weight and Hedge are indistinguishable from buy-and-hold; on the real crypto top-10 (buy-and-hold −47%) Hedge is the only agent above buy-and-hold (Sharpe 0.60 vs 0.34) |
| Rule per asset type (conditional selection, first pass) | choosing the rule family by an asset's volatility, liquidity or trend tercile never beats equal weight or buy-and-hold; on stocks it trails the single best family (p = 0.02–0.07), on crypto it picks the same family everywhere; what persists is an asset effect (past winners), not a rule effect (`tools/conditional_selection.py`, Fig. A7) |
| Exploratory, dashboard only: the asset effect traded directly (survivorship-free cross-sectional momentum, terciles, 5 bp) | stocks 2001–2026: past losers lag buy-and-hold (−0.26 Sharpe, p < 0.001), winners − losers +0.36 (p = 0.014), the winners leg alone is not significantly better than holding everything (+0.11, p = 0.20); crypto top-10 shows the opposite sign on a tiny sample (`tools/momentum_asset_effect.py`) |
| Survivorship bias, measured | the same crypto universe built from today's survivors turns −47% into +3,142% (Sharpe 0.34 → 0.91); stocks: buy-and-hold 0.65 → 0.72, the year 2000 flips from −18% to +34% |
| Reproducibility | every result JSON records git SHA, compiler, flags, modules, Slurm variables, input hashes and an order-independent results hash; `slurm/repro_check.sbatch` reproduces the hash and PBO bit for bit from a fresh clone |

Figures: [docs/figures/](docs/figures/) (each made by a script in [tools/](tools/) from committed results).

## Quick start (SciTech)

```bash
git clone https://github.com/christophrrrrr/HPC-Trading-Agent.git ~/hpcta && cd ~/hpcta
b=$(sbatch --parsable slurm/build.sbatch)                    # builds on a compute node (EESSI 2023.06 toolchain)
sbatch --dependency=afterok:$b slurm/tests.sbatch             # C++ golden test + pytest incl. C++/MPI oracles
sbatch --dependency=afterok:$b slurm/repro_check.sbatch       # prints REPRODUCED
```

Locally (Linux/WSL; needs g++ >= 13, CMake >= 3.21, libhdf5-dev, libopenmpi-dev, as in `.github/workflows/ci.yml`):
`pip install -e ".[dev,plot,data]"`, `cmake --preset release && cmake --build build/release`,
`pytest`. CI (GitHub Actions) builds all CPU engines and runs the tests on every push.

## Components

| Path | What |
|---|---|
| `src/engine/` | C++ engine: per-variant kernels (naive, asset-major, O(1)), serial/OpenMP sweep, hybrid MPI engine with distributed CSCV, STREAM benchmark; standalone CUDA (`cuda/`) and OpenACC (`openacc/`) engines |
| `src/hpcta/` | Python: data pipeline (Yahoo, EODHD, Binance; QC; point-in-time universe), NumPy reference engine (the oracle), CSCV/PBO, DSR, walk-forward agents, bootstrap tests, CLI (`python -m hpcta`) |
| `slurm/` | one script per experiment (scaling, MPI, kernels, GPU, real data, sensitivity, profiling, reproduction) |
| `env/scitech/` | module and MPI transport setup, cluster notes |
| `configs/` | strategy grids (TOML) |
| `data/` | dataset manifests; raw and processed data are fetched by `python -m hpcta data-fetch/data-build` and not committed |
| `results/` | timing JSONs, CSVs, Slurm logs and accounting of every reported run |
| `tools/` | plotting, result sync, dataset upload, Slurm accounting, survivorship check |
| `docs/` | report, slides, figures, design spec (`design/ENGINE.md`), vision, roadmap, journal, assignment checklist |

Small reproducible input: the seeded synthetic market (`python -m hpcta gen-synthetic --assets 1000 --bars 5040
--seed 42`) used by all scaling experiments; its SHA-256 is recorded in each job's `inputs.sha256`.
