# ROADMAP

> Plan written 2026-10-28; all phases are complete (status below). The plan assumed **~6 weeks** and front-loaded
> everything that earns HPC marks. Each phase has an exit check, so we always know whether we're done.
> IDs in brackets refer to [`ASSIGNMENT.md`](ASSIGNMENT.md).

## Phase 0 — Foundations (days 1–3)
- [x] Cluster access works; probe outputs saved to `env/scitech/` (unblocks D8, D11)
- [x] Repo scaffold: `src/ env/ slurm/ data/ results/ docs/ tests/`, README, .gitignore (MIT licence)
- [~] Local dev environment: Python venv done; WSL2 blocked (virtualisation disabled in BIOS), so C++ is built on the cluster
- [x] CMake project with presets (`release`, `scitech`, `debug`, `ci`); CI on GitHub Actions (`.github/workflows/`)
- [x] Run-metadata module (JSON: git SHA, modules, flags, Slurm env, seed, dataset hash)

**Exit:** a "hello" C++ binary built on SciTech via module env, run with `sbatch`, writes metadata. [R3, G3–G6]

## Phase 1 — Data + baseline (→ Milestone 2)
- [x] Synthetic generator (counter-based RNG, market factor, ground-truth groups) → HDF5
- [x] Binance downloader (monthly zips, SHA-256 checks, manifest) + converter → HDF5; small set (10 pairs, 1h) per Christoph's choice
- [~] Equities: Yahoo dev panel (fja05680 candidates, membership clipping, QC, top-N universe) done; EODHD panel built (survivorship-free, point-in-time top 500)
- [x] **NumPy reference engine** (naive, single core): all 5 families, cost model, metrics, CSCV/PBO, DSR
- [x] **Serial C++ engine**, same families, naive O(L) rolling
- [~] Tests: C++ == NumPy oracle (bit-identical) done; vectorbt cross-check still open
- [x] Baseline Slurm job + timing on a fixed reference problem (jobs 25428/9, 25438/9/40)

**Exit:** E1 baseline numbers in `results/`; both engines agree. [R1, R2, E1, M1]

## Phase 2 — OpenMP (→ Milestone 3)
- [x] Parallelise over variants; `schedule(static|dynamic|guided, chunk)` selectable at runtime (bit-identical to serial)
- [x] Thread scaling 1→all cores, 3 repetitions each; speedup/efficiency plots script (jobs 25449–25453: strong + weak, both nodes; `docs/figures/`)
- [x] Load-imbalance evidence: per-thread busy time with naive O(L) rolling (job 25448: static 2.25 vs dynamic,1 1.01)

**Exit:** strong-scaling curve + schedule sensitivity on one node. [R4, R6, E2, E3]

## Phase 3 — MPI + CSCV (→ Milestone 4)
- [x] MPI decomposition of the sweep (static blocks → dynamic master/worker): block/cyclic/dynamic, bit-identical (jobs 25490, 25501)
- [~] Per-block sufficient statistics output; gather to rank 0 + HDF5 write done (parallel HDF5 deferred: results are only ~0.3 GB)
- [~] Distributed CSCV/PBO (batched Allreduce, custom MAXLOC op) + count rebalance; bit-identical to the NumPy reference (DSR stays in Python; external check vs pypbo open)
- [x] Hybrid ranks × threads matrix; 1 vs 2 nodes; compute vs communication timers; transport (UCX vs TCP) and CSCV batch sensitivity (jobs 25491–25502)

**Exit:** two-node runs, initial measurement set, PBO numbers on synthetic + one real dataset. [R4, R7, M3] ✅ (real: stocks PBO 0.13/0.80, crypto 0.05/0.13; jobs 25513/25514)

## Phase 4 — Profile + optimize (→ Milestone 5)
- [x] Bottleneck evidence without counters (perf/LIKWID blocked): STREAM ceiling 90 GB/s vs kernel demand ≤ 9 GB/s (naive) → compute-bound; layout experiment confirms cache pressure [P1–P3]
- [x] Opt 1: O(1) rolling windows (before/after): 4.5× serial, 130× vs naive serial at 32 cores (job 25517)
- [x] Opt 2: dynamic load balancing (before/after): 2.15× at 32 threads (job 25448); MPI dynamic vs block 2.4× (job 25501); CSCV rebalance −10–12%
- [x] Opt 3: CSCV sufficient-statistics (O(N·T) → O(N·S)) (before/after): 33–67× in Python, identical PBO
- [x] Opt 4: layout (asset-major): eff. 91% → 96% at 32 cores; float32 on the GPU (D14): same PBO, 10× faster than float64
- [x] CUDA: 0.077 s incl. transfers on the RTX PRO 6000 (24× the 32-core CPU), Ada 0.10 s; PBO identical (jobs 25537, 25556) [R5]
- [x] OpenACC: 5.4 s → 0.148 s after fixing the loop mapping (gang → gang vector); 2.6× CUDA (jobs 25537, 25556) [R5]

**Exit:** before/after table for each optimization; bottleneck section evidence collected. [E4]

## Phase 5 — Science: strategies, agents, real data
- [ ] Full v1 strategy library + overlays; big sweeps on Binance + equities
- [x] Agents L0 → L1 → L2 (Hedge); walk-forward with embargo; DSR per agent + PBO across agents (jobs 25538/25539)
- [x] Switching costs + buy-and-hold benchmark (jobs 25558/25559): no agent beats buy-and-hold; compared with the literature in the report
- [ ] Stretch: L3 PyTorch meta-learner on GPU; pairs trading; Reality Check/SPA bootstrap

**Exit:** a defensible scientific result: how overfit naive selection is vs ensembles.

## Phase 6 — Communicate (last ~10 days, started early)
- [x] `REPRODUCE.md` tested from a clean clone on the cluster (25576–25578); release tag `v1.2` (v1.0, v1.1 = earlier states) [G11–G13]
- [x] LaTeX report (7 pp) with the technology matrix [A6]
- [x] EuroHPC scale-up plan for MN5 GPP/ACC (node-hours derived from measured scaling) [A7]
- [x] 5 slides [A8]; final PDF `docs/submission/Group06_Part2_Final_Report.pdf` [A9]

## Writing as we go
Each phase ends by adding its paragraph and figure(s) to `docs/report/` while the details are fresh.

## After submission (not part of the course deliverable)
- [x] Conditional selection, first pass (`tools/conditional_selection.py`, Fig. A7, 2026-10-31): rule family per
      volatility/liquidity/trend tercile, map on the first half of the months, traded on the second: no rule-by-type
      structure on stocks or crypto; what persists is an asset effect (past winners), not a rule effect.
- [ ] Conditional selection, nested version: many type definitions, CSCV instead of one split, bootstrapped map
      (item (e) of the EuroHPC plan: the nested validation multiplies the CSCV cost).
