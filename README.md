# HPC Trading Agent

Massively parallel strategy-backtesting and overfitting-validation engine (C++ · OpenMP · MPI · CUDA · Slurm),
with adaptive strategy-selection agents and Probability-of-Backtest-Overfitting / Deflated-Sharpe analysis.
Group 06 HPC assignment, designed to scale from the SciTech teaching cluster to MareNostrum 5.

> 🚧 Early stage. Code, build instructions and `REPRODUCE.md` will follow.

## Documents
| File | Purpose |
|---|---|
| [docs/VISION.md](docs/VISION.md) | North star: architecture, stack, decision log |
| [docs/ASSIGNMENT.md](docs/ASSIGNMENT.md) | Assignment requirements + compliance checklist |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Phased plan with exit criteria |
| [docs/JOURNAL.md](docs/JOURNAL.md) | What worked, what didn't, pivots |
| [docs/research/](docs/research/) | Data-source and related-work research |
| [docs/CLUSTER_FIRST_STEPS.md](docs/CLUSTER_FIRST_STEPS.md) | Getting started on the cluster |

## Repository layout
```
src/      source code          env/      modules, dependencies, cluster probes
slurm/    Slurm job scripts    data/     download scripts + small sample data (no vendor data)
results/  CSV, plots, logs     docs/     report, EuroHPC plan, slides, research notes
```
