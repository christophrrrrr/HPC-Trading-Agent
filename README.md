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
**Slides:** [PDF](docs/slides/Group06_Final_Presentation.pdf) / [PowerPoint](docs/slides/Group06_Final_Presentation.pptx) ·
**Reproduce:** [REPRODUCE.md](REPRODUCE.md) · **Journal (what worked, what didn't):** [docs/JOURNAL.md](docs/JOURNAL.md) ·
**Licence:** [MIT](LICENSE) · **Interactive dashboard:** [docs/dashboard/index.html](docs/dashboard/index.html) (download and open in a browser; built by `tools/build_dashboard.py`)

## Results at a glance

| | |
|---|---|
| Sweep: 918 variants × 1,000 assets × 5,040 bars (4.6·10⁹ bar updates) | 242.5 s serial → 8.3 s on 32 cores (29×, OpenMP) → 1.86 s with the O(1) kernel (130×) → **0.077 s on one GPU** (CUDA float32, incl. transfers) |
| Distributed CSCV, 918k strategies × 12,870 splits | 134 s → **4.96 s** on 32 cores (MPI × OpenMP, custom `Allreduce`); 184,756 splits in 52 s |
| Two nodes (Ethernet) | as fast as one node with dynamic distribution; ob1/TCP instead of UCX: 23 MB/s → 1.17 GB/s |
| US stocks 2000–2026, best stock × strategy picked in-sample | **PBO 0.80**, but 0.21–0.31 when thinly sampled stocks are excluded; best backtest Sharpe 1.53 in-sample → 0.33 out of sample |
| Data-snooping tests over all 918 variants | White's Reality Check / Hansen's SPA: the strategies beat cash, none beats buy-and-hold of the universe (stocks p = 1.0, crypto p ≥ 0.06); the Deflated Sharpe Ratio ranges 0.11–0.99 depending on the number of effective trials |
| Walk-forward agents | selecting the single best backtest trails equal weight and Hedge; on crypto Hedge beats equal weight (p = 0.002, Holm-corrected) and ties with buy-and-hold; Hedge is the most cost-robust |
| Reproducibility | every result JSON records git SHA, compiler, flags, modules, Slurm variables, input hashes and an order-independent results hash; `slurm/repro_check.sbatch` reproduces the hash and PBO bit for bit from a fresh clone |

Figures: [docs/figures/](docs/figures/) (each made by a script in [tools/](tools/) from committed results).

## Quick start (SciTech)

```bash
git clone https://github.com/christophrrrrr/HPC-Trading-Agent.git ~/hpcta && cd ~/hpcta
b=$(sbatch --parsable slurm/build.sbatch)                    # builds on a compute node (EESSI 2023.06 toolchain)
sbatch --dependency=afterok:$b slurm/tests.sbatch             # C++ golden test + pytest incl. C++/MPI oracles
sbatch --dependency=afterok:$b slurm/repro_check.sbatch       # prints REPRODUCED
```

Locally (Linux/WSL): `pip install -e ".[dev,plot,data]"`, `cmake --preset release && cmake --build build/release`,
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
