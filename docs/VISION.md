# VISION — HPC Trading Agent (north star)

> **Status: v1.1 (2026-10-28).** Cluster facts: [`../env/scitech/CLUSTER.md`](../env/scitech/CLUSTER.md). Decisions marked **DECIDED** in §10 are binding until revisited.
> Requirements we're graded against: [`ASSIGNMENT.md`](ASSIGNMENT.md). Plan: [`ROADMAP.md`](ROADMAP.md).
> Background: [`research/data-sources.md`](research/data-sources.md), [`research/related-work.md`](research/related-work.md).

## 1. Mission
Build a massively parallel **strategy-research engine**. It backtests millions of strategy variants across
thousands of instruments and walk-forward windows. It lets adaptive agents (from simple selection up to
ensembles and ML) choose strategies out of sample. It measures rigorously how much of any apparent edge is
overfitting, using PBO/CSCV, the Deflated Sharpe Ratio and, as a stretch, bootstrap Reality-Check/SPA tests.
The engine is engineered to scale from the SciTech teaching cluster to **MareNostrum 5**.

## 2. Three horizons
| Horizon | Goal | What it means for design |
|---|---|---|
| **H1 — Assignment** (now, a few weeks) | Maximum grade. The professor said **HPC is the main focus, not the agent's final returns.** | HPC depth, experiments and evidence come first. Trading quality is secondary but must be honest |
| **H2 — Research / paper** (after H1, on MN5) | Large-scale study of backtest overfitting and strategy-ensemble robustness | The same code must run on MN5: offline builds, Singularity, scaling to 100+ nodes and H100 GPUs |
| **H3 — Live trading** (later) | Trade what survives validation | Strict no-lookahead; point-in-time data; the same signal code for research and live; a pluggable cost model. *Live execution is out of scope for H1/H2.* |

Rule: **H1 decisions must not block H2/H3.** We don't build H2/H3 features now unless they also earn H1 marks.

## 3. Honest expectations
- Simple technical strategies on liquid markets have thin or no edges after costs. **The likely headline
  result is that naive "best backtest" selection is heavily overfit (high PBO), and that ensembles and
  online agents degrade less.** That result is valid and publishable, and it is exactly what makes the
  engine valuable for H3: it tells us what *not* to trade.
- The grade comes from the HPC story: baseline → parallel → scaling → bottleneck → optimization → EuroHPC.

## 4. System architecture
```
┌─ data/ ───────────────────────────────────────────────────────────────────────┐
│ fetch_* (Binance archive, equities vendor, yfinance)   gen_synthetic (seeded) │
│        ↓ clean, align, point-in-time universe masks                           │
│ canonical store: HDF5, time-major float arrays [T × A] + validity mask + meta │
└───────────────────────────────────────────────────────────────────────────────┘
          ↓ (replicated to every node; inputs are small relative to work)
┌─ Phase 1: SWEEP (C++ core) ───────────────────────────────────────────────────┐
│ work unit = (variant block × asset × walk-forward window)                     │
│ MPI ranks ── chunks (static block → dynamic master/worker)                    │
│   OpenMP threads ── variants          SIMD ── assets (time-major layout)      │
│   [experiment] CUDA: 1 thread per (variant, asset), coalesced over assets     │
│ output per variant: per-block sufficient stats (n, Σr, Σr², Σr³, Σr⁴)         │
│                     + full return series for shortlisted variants             │
│ → parallel HDF5 / MPI-IO write                                                │
└───────────────────────────────────────────────────────────────────────────────┘
          ↓
┌─ Phase 2: VALIDATE (C++ core, MPI-distributed over the strategy dimension N) ─┐
│ CSCV: C(S,S/2) splits; per split: local IS-argmax → Allreduce(MAXLOC) → OOS   │
│       rank (Allreduce count) → λ; PBO, performance degradation                │
│ DSR: N_eff (clustering of variants), V[SR], skew, kurtosis                    │
│ [stretch] Reality Check / SPA stationary bootstrap: B × N × T, GPU-heavy      │
└───────────────────────────────────────────────────────────────────────────────┘
          ↓
┌─ Agents (walk-forward, purged and embargoed) ─────────────────────────────────┐
│ L0 best-in-sample (what PBO judges)   L1 top-k ensemble                       │
│ L2 online learning: Hedge / exponentiated gradient (regret-bounded)           │
│ L3 ML meta-learner (PyTorch, GPU): predicts next-window strategy performance  │
│    from regime features → weights.  Every agent is itself scored by PBO/DSR.  │
└───────────────────────────────────────────────────────────────────────────────┘
          ↓
analysis/ (Python): metrics CSV, plots, report figures. Every run writes a metadata JSON:
git SHA, modules, compiler + flags, Slurm request, env vars, seed, dataset hash, command line.
```

### Why this shape
- **Inputs are small and intermediates are big.** Daily equities are ~100 MB, so every rank gets a full
  copy. The N × T strategy-return space (≈20 GB at 10⁶ variants × 5,000 days) is never fully materialised.
  We store per-block sufficient statistics, which makes each CSCV split O(N·S) instead of O(N·T). This is a
  headline optimization.
- **Phase 1 is bandwidth-/compute-bound with load imbalance.** Naive rolling windows cost O(L) for a lookback
  of L. The fixes are dynamic scheduling (treats the symptom), then O(1) incremental updates (removes the
  cause). That gives two before/after comparisons with one story.
- **Phase 2 has real communication** (global reductions per split). This is where the multi-node and
  network story lives. It matters on MN5 GPP, where nodes get ~100 Gb/s each.
- **Two datasets give two regimes.** Equities daily is compute-dominated with tiny I/O. Binance 1-minute
  data (~1.2B rows, ~34 GB zipped) brings real I/O and memory pressure. Synthetic data gives exact control
  of problem size for scaling curves.

## 5. Implementation stack
| Layer | Choice | Rationale |
|---|---|---|
| Core engine | **C++20**, CMake + presets | Real OpenMP `schedule()` control; clean perf/LIKWID/roofline profiling; runs on MN5 unchanged; reusable for live signals (H3) |
| Intra-node | **OpenMP** (threads + `simd`) | Main HPC approach #1 |
| Inter-node | **MPI** (cluster OpenMPI; C API via a thin C++ wrapper) | Main HPC approach #2; launched with `srun` |
| GPU (experiment) | **CUDA** sweep kernel | Additional technology (promised); first candidate for MN5 ACC |
| I/O library | **HDF5** (parallel if the module exists) | HPC library entry in the matrix; native on MN5 |
| Reference / baseline | **Python + NumPy** naive engine | The promised single-core NumPy baseline; also the correctness oracle |
| Data, analysis, agents | Python 3.11+ (pandas/polars, h5py, matplotlib, PyTorch for L3) | Productivity where speed doesn't matter |
| Validation oracles | vectorbt (PnL/fees), R `pbo` / pypbo (PBO) | Independent cross-checks |
| Environment | `env/` module files + `requirements.lock`; Apptainer/Singularity def (for MN5) | Reproducibility; MN5 has no internet |
| CI | GitHub Actions: build + unit tests + small synthetic run | Shows reproducibility; catches regressions |
| Report | LaTeX in `docs/report/`; figures generated from `results/` by script | Figures stay in sync with the data |

## 6. Strategy library
Every family is a parameterised kernel with the same interface (prices in, positions/returns out), so
it runs unchanged on the OpenMP, MPI and CUDA paths.
- **v1 (core):** time-series momentum (MOP-style), moving-average crossover, Donchian breakout,
  z-score/Bollinger mean reversion, RSI mean reversion.
- **Overlays (parameters, multiply the grid):** volatility targeting, stop-loss / take-profit, holding
  period, long-only vs long/short.
- **v2 (stretch):** cross-sectional momentum (Jegadeesh–Titman), **pairs trading** (distance and
  cointegration; O(A²) pairs, a big HPC workload).
- **Realism defaults:** signal at the close of t, execute at the t+1 open (crypto: next bar). Cost grid of
  0/5/10/20/30 bps one-way (equities base 5–10 bps; Binance spot 10 bps taker). Short borrow 25 bps/yr.
  Positions use ex-ante volatility only.

## 7. Technology matrix (planned)
| Technology | Role | Planned in final? |
|---|---|---|
| Slurm | all runs, job arrays for sweeps, `sacct` accounting | yes |
| OpenMP | intra-node parallelism, schedule experiments, SIMD | yes |
| MPI | multi-node sweep + distributed CSCV reductions | yes |
| HDF5 / MPI-IO | dataset + results storage, I/O timing | yes (parallel if available) |
| NumPy | baseline + oracle | yes (as the baseline) |
| CUDA | GPU sweep kernel vs CPU; RTX 6000 Ada vs Blackwell (1 GPU per user) | experiment, kept if it wins |
| OpenACC | port of the same kernel (`nvhpc/25.7` is available) | experiment |
| PyTorch (GPU) | L3 meta-learner | stretch |

## 8. Experiment plan (maps to ASSIGNMENT E1–E4)
- **E1 Baseline:** NumPy single-core *and* serial C++ (O(L) naive) on a fixed reference problem.
- **E2 Scaling:**
  - strong scaling 1→2→4→8→16→32 physical cores (QoS cap = 64 hardware threads), then SMT to 64 threads;
  - julia (Zen 5c) vs haskell (Zen 5); 2-node split 2 × 32 over Ethernet;
  - 1 vs 2 nodes;
  - ranks × threads matrix;
  - weak scaling (grid grows with cores);
  - CPU vs GPU.
- **E3 Sensitivity:**
  - OpenMP schedule (static/dynamic/guided, chunk size);
  - problem size (variants, assets, T);
  - float32 vs float64;
  - thread pinning / NUMA placement (`OMP_PROC_BIND`, `OMP_PLACES`, first-touch);
  - CSCV S (8/12/16);
  - data layout (time-major vs asset-major);
  - transaction-cost level (science side).
- **E4 Optimizations, each measured before and after:**
  1. O(1) rolling windows;
  2. dynamic load balancing;
  3. CSCV block sufficient statistics;
  4. memory layout and SIMD;
  5. GPU offload.
- **Profiling:**
  - `perf stat` counters (IPC, cache misses, bandwidth);
  - LIKWID / roofline if available;
  - MPI timers (compute vs communication);
  - Nsight Systems/Compute for CUDA;
  - `sacct` for memory and CPU.

## 9. Engineering principles
1. **Correctness before speed.** Every optimized path must match the oracle (≤1e-10 in float64, a stated
   tolerance in float32) in automated tests.
2. **Every run is reproducible.** It writes a metadata JSON and uses a fixed seed. Results are only
   reported from tagged commits.
3. **Nothing heavy on the login node.** Every benchmark is a script in `slurm/`.
4. **No vendor data in git.** The repo holds download scripts, checksums, manifests and synthetic samples.
5. **One integration branch.** Changes land on `main` after the tests pass; results name their commit.
6. **Cluster-portable.** No hard-coded paths. Module names live in `env/<cluster>.sh` (SciTech, MN5).
7. **Log what worked and what didn't.** Every experiment outcome, failure and pivot goes into
   [`JOURNAL.md`](JOURNAL.md) on the same day. The professor asked for this explicitly.

## 10. Decision log
| ID | Decision | Choice | Status |
|---|---|---|---|
| D1 | Vision | H1 assignment → H2 research/paper on MN5 → H3 live trading; HPC-first for grading | **DECIDED** |
| D2 | Core language | C++20 core + Python for data, analysis, agents and the baseline | **DECIDED** |
| D3 | Main HPC pair | MPI + OpenMP (+ HDF5 library) | **DECIDED** |
| D4 | Additional tech | CUDA sweep kernel (promised); OpenACC if NVHPC exists; PyTorch for L3 (stretch) | **DECIDED** |
| D5 | Data | Synthetic (generated inside jobs; scaling/CI) + Binance 1m (large scale; includes ETH) + **EODHD, one month at the student rate (~€10), incl. delisted names**, with a self-built point-in-time top-N dollar-volume universe (fja05680 S&P 500 as cross-check) + yfinance for dev only. Large raw data is stored **locally, not on the cluster** (professor). No WRDS. Sharadar rejected (30-day deletion clause). H3: equities first, then ETH | **DECIDED**, EODHD not bought: survivorship bias measured against RSP/SPY instead (report §9) |
| D6 | Strategy unit | Per-asset time-series first; cross-sectional + pairs as v2 | **DECIDED** |
| D7 | Agents | L0 best-IS, L1 top-k, L2 Hedge/EG, L3 ML (stretch); all walk-forward and scored by PBO/DSR | **DECIDED** |
| D8 | Storage | HDF5 canonical store, time-major layout; kernels work on asset-major copies (Phase 4) | **DECIDED** |
| D9 | Report | LaTeX in repo, figures generated from results | **DECIDED** |
| D10 | Team | Group 06; work split across implementation, experiments, report and presentation | **DECIDED** |
| D11 | Problem size | Scaling problem: `configs/grids/scaling.toml` (918 variants) × 1,000 assets × 5,040 bars (~4–5 min serial with naive kernels, ~8 s at 32 cores). Weak scaling: 28 variants per thread (`--take`). After Opt 1 (O(1) windows) the problem must grow again to keep runs ≥ 10 s. Usable: **32 physical cores (64 HW threads) + 1 GPU per user** (QoS), on 2 different nodes (Zen 5c / Zen 5), Ethernet between them | **DECIDED** (2026-10-28, job 25448) |
| D13 | Intra-node decomposition | Hybrid MPI rank per NUMA domain / L3 group × OpenMP inside, compared with pure OpenMP; placement experiments (1 vs 2 sockets, L3 packing, SMT) | PROPOSED (experiment decides) |
| D15 | Profiling toolset | No perf/LIKWID (paranoid=4): app timers + STREAM-based roofline + Valgrind cachegrind/callgrind + OSU + gprof + Nsight (GPU); perf only if support enables it | **DECIDED** |
| D14 | GPU precision | float32 kernels (workstation GPUs have weak FP64); fp64 vs fp32 as a sensitivity experiment | **DECIDED** |
| D12 | Local dev environment | WSL2 Ubuntu (gcc, CMake, OpenMPI, HDF5, CUDA for the local RTX 2060 / sm_75). Local PC: i7-9700F 8 cores, 16 GB RAM, ~100 GB free. **WSL2 is installed but can't start: CPU virtualisation is disabled** (BIOS + "Virtual Machine Platform"), so all C++ is built and tested on the cluster and in CI | **RESOLVED** (cluster + CI) |

## 11. Non-goals for H1
Live order execution, order-book or HFT simulation, fundamentals data, a GUI.

## 12. Glossary
- **CSCV**: Combinatorially Symmetric Cross-Validation.
- **PBO**: Probability of Backtest Overfitting, P(the IS-best strategy ranks below the OOS median).
- **DSR**: Deflated Sharpe Ratio, which corrects for the number of trials, non-normality and track-record length.
- **SPA / Reality Check**: bootstrap tests of whether the best of N rules beats a benchmark.
- **Walk-forward**: rolling train → select → test windows. **Purge/embargo**: drop observations near
  the boundary to prevent leakage.
- **IS / OOS**: in-sample / out-of-sample.
