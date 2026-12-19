# Project journal: what worked, what didn't, and how we pivoted

The professor asked us explicitly to document what worked, what didn't, and how we changed direction. This
log feeds the report directly (§8 Technology exploration, §9 Conclusions) and the "lessons learned" slide.

**Rules**
- Add an entry whenever an experiment finishes, something fails, or a decision changes. Write it the same
  day, while the details are fresh.
- Negative results go in too, together with *why* they failed. Those entries are worth marks.
- Link the evidence: commit SHA, Slurm job ID, results file, plot.
- Never rewrite old entries. If one was wrong, add a new entry that corrects it.

**Entry template**
```
### YYYY-MM-DD — <short title>            [type: decision | experiment | failure | pivot]
- Context:   what we were trying to do
- Tried:     what we did (config, commit, job ID)
- Result:    what happened (numbers + evidence link)
- Decision:  what we keep / change / drop, and why
```

---

## Pivots from the Part 1 proposal

| # | Proposal said | Now | Why | Date |
|---|---|---|---|---|
| P1 | Python + Numba (OpenMP layer) + mpi4py | C++20 core with OpenMP + MPI; Python for data, analysis and the NumPy baseline | Numba gives little control over OpenMP scheduling, which weakens the promised static-vs-dynamic experiment. Profiling just-in-time-compiled code with perf/LIKWID is unclear. The C++ engine ports directly to MareNostrum 5 | 2026-10-28 |
| P2 | S&P 500 daily data (implicitly yfinance) | Tiered data: synthetic + Binance 1m + survivorship-free equities (yfinance for development only) | Free sources only cover stocks that exist today (survivorship bias). One small dataset can't show I/O or memory scaling | 2026-10-28 |
| P3 | One adaptive agent (walk-forward best selection) | Agent ladder L0 best-in-sample → L1 top-k → L2 Hedge/EG → L3 ML (stretch), each scored by PBO/DSR | Compares selection methods instead of reporting a single result. Ensembles are the realistic route to live trading | 2026-10-28 |
| P4 | Optimizations: O(1) rolling + dynamic load balancing | Same two, plus CSCV per-block sufficient statistics, memory layout/SIMD and GPU offload | The research showed that CSCV costs O(N·T) per split when done naively. Sufficient statistics cut this to O(N·S) | 2026-10-28 |
| P5 | "1 to 128 cores, one versus two nodes" | 1 → 32 physical cores + SMT to 64 threads (QoS cap), on 1 node or split 2 × 32; placement (socket/L3/SMT) and Zen 5 vs Zen 5c experiments; hybrid MPI × OpenMP | The real cluster has 2 large but *different* nodes (EPYC 9745 vs 9755); student QoS = 64 CPUs + 1 GPU per user. First assumed 256+ cores, then corrected, see entries | 2026-10-28 |
| P6 | CUDA as the only additional technology | CUDA (Ada + Blackwell GPUs) **and** OpenACC via `nvhpc/25.7` | The cluster provides NVHPC, so an OpenACC port of the same kernel is cheap and gives a direct programming-model comparison | 2026-10-28 |

---

## Entries

### 2026-10-28 — Project kickoff and stack decisions            [type: decision]
- Context: the proposal was approved. The professor said the grade depends mainly on the HPC part, not
  the agent's returns.
- Tried: researched data vendors, the overfitting literature, open-source backtesters and the MareNostrum 5
  environment (see `research/`).
- Result: decisions D1–D10 in `VISION.md`, and pivots P1–P4 above.
- Decision: prioritise the HPC work in the roadmap. Results from the trading science are reported
  honestly, even if they are negative.

### 2026-10-28 — Local development environment blocked            [type: failure]
- Context: we want local C++/MPI/CUDA development under WSL2 (Ubuntu is installed) on an i7-9700F with an
  RTX 2060.
- Tried: `wsl -d Ubuntu`.
- Result: `HCS_E_HYPERV_NOT_INSTALLED`. CPU virtualisation is disabled in the firmware.
- Decision: enable VT-x in the BIOS and run `wsl --install --no-distribution`. Until then, compile on the
  cluster.

### 2026-10-28 — Cluster turned out much bigger than assumed            [type: pivot]
- Context: the proposal assumed ~128 cores over 2 nodes.
- Tried: `sinfo`, `scontrol show node`, `srun -p cpu` on julia (job 25412).
- Result: 2 shared nodes, each 2× AMD EPYC 9745 (256 cores, 512 threads) with ~0.5 TB RAM. GPUs:
  2× RTX 6000 Ada (haskell) and 1× RTX 6000 Blackwell-class (julia). EESSI + nvhpc/25.7 + CUDA 12.8 +
  PyTorch 2.8 modules. Details in `env/scitech/CLUSTER.md`.
- Decision: pivots P5 and P6. The scaling story moves from "does it scale" to "where does memory bandwidth
  and NUMA stop it, and how does hybrid MPI × OpenMP help". The nodes are shared with other groups, so
  every measurement is repeated and reported as median ± spread.

### 2026-10-28 — Equity data source: Sharadar rejected, EODHD chosen            [type: decision]
- Context: we need survivorship-free US equities (incl. delisted names) for ≤ €40, kept locally after a
  one-month subscription. There is no WRDS access, and the professor asked us to store large datasets
  ourselves, not on the cluster.
- Tried: read the licence terms of Sharadar, EODHD, Tiingo, Norgate and QuantConnect (see
  `research/data-sources.md`).
- Result: Sharadar's terms require deleting all data within 30 days of cancelling. QuantConnect data can't
  leave their platform. Tiingo has almost no delisted names before 2014. EODHD (~€10 at the student rate)
  has no deletion clause and covers 26k+ delisted tickers from 2000, but has no index membership and weak
  corporate actions for names delisted before 2018.
- Decision: EODHD for one month, after written confirmation of retention. Use a self-built point-in-time
  dollar-volume universe plus a split-detection QC step.

### 2026-10-28 — Correction: we can use at most 64 cores, and the nodes differ            [type: pivot]
- Context: the previous entry assumed we could scale to 256–1,024 threads.
- Tried: `sacctmgr show qos`; probe jobs 25424 (julia) and 25426 (haskell).
- Result: QoS `student` limits each user to **64 CPUs and 1 GPU** at a time (4 running jobs). julia is
  EPYC 9745 (Zen 5c, 16 cores per L3) and haskell is EPYC 9755 (Zen 5, 8 cores per L3). The interconnect is
  Ethernet, with no InfiniBand. `perf`/LIKWID are absent and `perf_event_paranoid=4`. Batch scripts need
  `bash -l` for modules.
- Decision: P5 is corrected to 1 → 64 cores. New experiments: placement (1 vs 2 sockets, L3 packing),
  Zen 5 vs Zen 5c, and a fast-node + slow-node load balance. Bottleneck evidence comes from timers,
  roofline-from-STREAM, cachegrind and OSU, since we have no hardware counters. Ask support about perf,
  and the professor about a temporary QoS raise.

### 2026-10-28 — Assumptions confirmed: no QoS raise, no perf            [type: decision]
- Context: we considered asking for more cores/GPUs and for `perf` access.
- Decision: we assume both requests would be refused. We plan for 64 CPUs + 1 GPU and profile without
  hardware counters (D15).

### 2026-10-28 — First synthetic market was far too easy            [type: failure]
- Context: the first end-to-end run of the NumPy reference engine (208 variants × 100 assets × 2,520 bars).
- Tried: generator v1 (independent assets, idiosyncratic AR(1) with φ ∈ [0.03, 0.12]).
- Result: long-only trend rules reached Sharpe ≈ 2.6 with ~3% max drawdown, and PBO ≈ 0.005. Lowering
  φ to the realistic 0.01–0.05 did **not** help. The real cause: the assets were independent, so the
  equal-weight portfolio diversified away almost all risk.
- Decision: generator v2 adds a common market factor (β ∈ [0.5, 1.5], 1% daily market vol, shared crisis
  regime). Same grid afterwards: best Sharpe ≈ 0.73, drawdowns ~15%, **PBO = 0.18**, median selected
  Sharpe ≈ 0.95 annualised in-sample vs ≈ 0.1 out-of-sample, and P(OOS loss) = 41%. Lesson: validate
  synthetic data against stylised facts before trusting any strategy result.

### 2026-10-28 — NumPy reference engine working            [type: experiment]
- Result: 34 tests pass (hand-computed families, return accounting, no-look-ahead property, CSCV
  sufficient statistics vs brute force, PBO ≈ 0.5 on pure noise). Local i7-9700F, 1 core:
  **2.25 × 10⁶ bar-updates/s** (20,800 backtests × 2,520 bars in 23 s; 92% of the time is signal
  computation). Portfolio CSCV over 208 strategies takes 0.8 s. Asset-level CSCV over 20,800 strategies
  takes 45 s, which makes it a real HPC workload at 10⁶+ strategies.

### 2026-10-28 — First Slurm jobs: NumPy baseline (E1) and the real core limit            [type: experiment]
- Tried: `slurm/ref_baseline.sbatch` on julia (job 25428) and haskell (job 25429): fixed problem of
  208 variants × 100 assets × 2,520 bars, 1 CPU, 3 repetitions each.
- Result: NumPy reference at **3.75 × 10⁶ bar-updates/s on julia (Zen 5c)** and **3.97 × 10⁶ on haskell
  (Zen 5)**, about 14 s per sweep, spread < 1% across repetitions. Portfolio results are bit-identical to
  the local Windows run (reproducibility check passed).
- Surprise: `sacct` shows `AllocCPUS=2` for `--cpus-per-task=1`. Slurm allocates whole cores (2 hardware
  threads) and bills both, so the 64-CPU QoS limit means **32 physical cores**.
- Decision: the scaling series is 1 → 32 physical cores + an SMT run at 64 threads. Thread counts in job
  scripts are set per core, and `--hint` / `--threads-per-core` is used deliberately.

### 2026-10-28 — Binaries built on the login node do not run on compute nodes            [type: failure]
- Tried: built the C++ engine on `rust` (the login VM) and ran the tests on haskell (job 25430).
- Result: exit 127, `libhdf5.so.310: cannot open shared object file` and `GLIBCXX_3.4.32 not found`.
  EESSI selects a software stack per CPU micro-architecture: `x86_64/generic` on the login VM,
  `x86_64/amd/zen4` on julia/haskell. EESSI links through RPATH, not LD_LIBRARY_PATH, so the binary pointed
  at generic-stack paths that the zen4 environment doesn't provide.
- Decision: always build inside a Slurm job on a compute node (`slurm/build.sbatch`). Dependent jobs use
  `--dependency=afterok`. One build serves both nodes (same zen4 stack).
- Follow-up (job 25433): building on a compute node was *not* enough. The binary's RUNPATH contained only
  the OpenMPI directories (added by MPI's own link flags). CMake recorded no RPATH for HDF5 or for the
  GCC 13 `libstdc++`, so the loader fell back to the EESSI compat layer's older `libstdc++` (GCC 10).
  Fix: CMake now adds `-Wl,-rpath` explicitly for the HDF5 library directories and the compiler's
  `libstdc++` directory.

### 2026-10-28 — Serial C++ engine matches NumPy bit for bit; first C++ baseline            [type: experiment]
- Tried: tests job 25437 (oracle test) and C++ baseline jobs 25438 (julia), 25439 (haskell) and 25440
  (julia, 5× larger problem).
- Result:
  - **The C++ block statistics are 100% bit-identical to the NumPy reference** under both execution modes.
  - Serial C++ throughput is **2.1 × 10⁷ bar-updates/s** on both nodes (2.45 s vs 14 s for NumPy).
    That is only **5.7× faster than NumPy**.
  - Throughput is unchanged on the 500-asset × 5,040-bar problem: 2.05 × 10⁷ bar-updates/s, 25.5 s.
- Interpretation: the naive C++ loop scans one (variant, asset) pair at a time. It reads the time-major
  panel with a stride of A × 8 bytes and recomputes every window (O(L) per bar). NumPy instead streams
  contiguous rows across all assets. So the language change alone buys little, and memory access and
  algorithmic cost dominate. These are the targets of the layout and O(1)-window optimizations (E4).
- Decision: the scaling experiments need a problem of ~5–10 min serial (≈ 15 s at 32 cores). Grid and
  problem sizes will be set accordingly (D11).

### 2026-10-28 — OpenMP engine: bit-identical at any thread count; schedule matters 2×            [type: experiment]
- Tried: `run_sweep_omp` parallelises the variant loop with `schedule(runtime)` (set by `--schedule`).
  Each variant owns its output rows, so no locks or reductions are needed. Tests job 25447: results
  bit-identical to the serial engine for 1–5 threads and static/dynamic/guided schedules.
  Scaling problem chosen (D11): `configs/grids/scaling.toml`, 918 variants × 1,000 assets × 5,040 bars.
  E3 job 25448 on julia: 10 schedules at 32 threads, 3 repetitions each.
- Result:
  - **dynamic,1: 8.1 s** (imbalance max/mean busy = 1.01).
  - **static (default block): 17.5 s** (imbalance 2.25).
  - static,1: 9.0 s · guided,1: 9.2 s · dynamic,16: 13.6 s · dynamic,64: 27.8 s (only 15 chunks for 32 threads).
  - Repetition spread ≤ 3.6%. All 30 runs bit-identical (results hash).
- Interpretation: with naive O(L) windows the variants differ **26×** in measured cost (0.03 s for
  TSMOM up to 0.7 s for z-score L=150; job 25449, `docs/figures/variant_costs.pdf`). That is less than the
  300× ratio of window lengths, because the per-bar overhead (masks, returns, block stats) is fixed.
  The grid is family-major. Default static hands each thread one
  contiguous block, so a few threads get all the expensive MA/z-score variants. Fine-grained
  dynamic scheduling fixes it; the per-variant scheduling overhead is invisible because each variant
  is ~0.3 s of work. guided loses here because its first, large chunks land on the expensive families.
- Decision: dynamic,1 is the default for the scaling runs; the strong-scaling job also runs static
  for comparison. "Opt 2: dynamic load balancing" is now measured (2.15× at 32 threads), not assumed.
  Whether O(1) windows (Opt 1) shrink this gap is the next question, since they flatten variant costs.

### 2026-10-28 — Strong scaling on julia: 29× on 32 cores, 40× with SMT            [type: experiment]
- Tried: job 25449, scaling problem (918 × 1,000 × 5,040), serial engine + OpenMP at 1–64 threads,
  static vs dynamic,1, 3 repetitions (rep-major order). Slurm gave cores 4–35 of socket 0
  (`Cpus_allowed_list 4-35,260-291`), i.e. one NUMA node, spread over 3 of the 16-core L3 groups.
- Result (median compute time; serial engine 241.8 s):

  | threads | dynamic,1 | speedup | eff. | static | speedup | eff. |
  |---|---|---|---|---|---|---|
  | 1 | 241.7 s | 1.00 | 100% | 241.4 s | 1.00 | 100% |
  | 8 | 30.7 s | 7.88 | 98.5% | 45.9 s | 5.27 | 66% |
  | 16 | 15.7 s | 15.4 | 96.3% | 26.1 s | 9.25 | 58% |
  | 32 | 8.3 s | 29.1 | 91.0% | 17.7 s | 13.7 | 43% |
  | 64 (SMT) | 6.1 s | 39.7 | 62.0% | 11.8 s | 20.5 | 32% |

  OpenMP with 1 thread costs nothing against the serial engine (241.7 vs 241.8 s). All 45 runs bit-identical.
- Interpretation:
  - The static curve is a pure load-imbalance curve: its imbalance grows from 1.02 (2 threads) to 2.25
    (32), and efficiency falls in step.
  - dynamic,1 stays within 1% of perfect balance, yet efficiency still drops to 91% at 32 cores. The
    remaining loss is not imbalance. Candidates: shared L3/memory bandwidth (the strided panel reads),
    and lower all-core clock speed. This is the bottleneck question for Phase 4, to be tested with the
    STREAM roofline and an L3-packing experiment.
  - SMT adds 36% on top of 32 cores: the naive kernel stalls on memory/latency often enough that a
    second hardware thread finds idle issue slots.
- Decision: dynamic,1 is the production schedule. Figures: `docs/figures/omp_strong_scaling.pdf`,
  `omp_thread_busy_p32.pdf`, `variant_costs.pdf`, `omp_schedules.pdf` (made by `tools/plot_scaling.py`).

### 2026-10-28 — Haskell vs julia, weak scaling, and a broken weak point            [type: experiment]
- Tried: the same strong-scaling and schedule jobs on haskell (25450, 25451), then weak scaling with
  28 variants per thread (`--take 28·p`, dynamic,1) on julia (25452) and haskell (25453).
- Result:
  - Strong (dynamic,1): **haskell 29.5× at 32 cores (92.1%), 44.3× with SMT**; julia 29.1× (91.0%),
    39.7×. Serial engine: 232 s on haskell vs 242 s on julia. The schedule ranking is identical on both
    nodes (dynamic,1 7.8 s · static 16.1 s · dynamic,64 26.4 s).
  - Weak efficiency at 32 threads: **haskell 92.8%, julia 86.5%**.
  - Every job: all runs with the same variant count bit-identical.
- Failure: the weak job's 64-thread point asked for 28 × 64 = 1,792 variants. The grid has only 918, and
  `--take` silently fell back to the whole grid, so that point measured a *smaller* problem and reported
  a nonsense efficiency of 116–138%. Fix: `--take` larger than the table is now an error,
  `scaling-summary` refuses to score a weak point whose V ≠ V₁·p, and weak runs stop at 32 threads.
  (The SMT point is not a weak-scaling point anyway: 64 threads still means 32 cores.)
- Interpretation: haskell (Zen 5, 8 cores per 32 MB L3) scales and uses SMT better than julia
  (Zen 5c, 16 cores per L3, i.e. half the L3 per core). The gap is widest exactly where cores share caches
  most (32 threads, SMT). That supports the hypothesis from the julia run: the residual loss is shared
  cache/memory pressure from the strided panel reads, not load imbalance (imbalance ≤ 1.013 throughout).
  julia's weak job also got a fragmented cpuset (`34-50,67-81`), spread over more L3 groups. Placement
  noise is real, so `cpus.csv` is now kept with every run.
- Decision: Phase 2 exit criteria met (strong-scaling curve + schedule sensitivity on one node, on both
  node types). Bottleneck evidence (roofline, L3 packing, layout) moves to Phase 4.

### 2026-10-28 — The default MPI transport uses a 50× slower network path            [type: failure]
- Tried: OSU micro-benchmarks between julia and haskell under `srun --mpi=pmix` (EESSI OpenMPI 4.1.6),
  probe jobs 25483 and 25485.
- Result:

  | path | latency (8 B) | bandwidth (4 MB) | allreduce 1 MB, 4 ranks |
  |---|---|---|---|
  | default (pml ucx) | 297 µs | 23 MB/s | 41.8 ms |
  | ob1 + TCP on 10.205.10.0/24 (VLAN 10) | 298 µs | 12 MB/s | 135 ms |
  | **ob1 + TCP on 10.205.20.0/24** | **16 µs** | **1,171 MB/s** | **1.9 ms** |
  | intra-node, shared memory (vader) | 0.2 µs | 28–45 GB/s | — |

  Also: with `--cpus-per-task=1`, Slurm put two ranks on the two hardware threads of one core.
- Interpretation: each node has two networks. UCX picked the VLAN-10 path, which behaves like a heavily
  shared or routed 100 Mbit link. The 10.205.20.0/24 network (julia `bond0`, haskell `vmbr1`) is a
  ~10 GbE path. Without this check, every 2-node result would have measured the wrong network.
- Decision: all MPI jobs source `env/scitech/mpi.sh` (ob1/TCP pinned to 10.205.20.0/24). UCX stays in
  the experiments as a comparison point. Ranks always get whole cores (`-c 2·threads`). The metadata
  now records the `OMPI_MCA_*` variables.

### 2026-10-28 — MPI engine and distributed CSCV, bit-identical to serial and NumPy            [type: decision]
- Built `hpcta_mpi`:
  - **Sweep:** variants spread over ranks as `block`, `cyclic` or `dynamic`. In `dynamic`, a global
    counter lives on rank 0, served by a helper thread, and every OpenMP thread on every rank fetches its
    next variant from it (`MPI_THREAD_MULTIPLE`).
  - **CSCV:** distributed over strategies. Per batch of B splits it needs 2 collectives: an Allreduce
    with a custom op that picks the IS-best (ties → lowest id) and carries its OOS Sharpe, then an
    Allreduce(SUM) of the rank counts.
  - The results hash is now order-independent (a sum of per-variant hashes), so ranks combine it
    without moving data.
- Tests (job 25490, 55 passed):
  - The MPI sweep is bit-identical to the serial engine under all three distributions.
  - CSCV best strategy, Sharpe ratios and PBO equal the NumPy reference exactly, at both levels and for
    batch sizes 1, 7 and all.
- Two reproducibility traps found on the way:
  1. NumPy 1.26 on the cluster sums 16 columns pairwise, NumPy 2.5 on the PC sums them sequentially.
     The reference now sums blocks with explicit left-to-right loops (ENGINE.md §7).
  2. `log` differs by ≤ 1 ulp between NumPy's SVML (AVX-512) and glibc. λ is compared within ulps; PBO
     must be exact (ENGINE.md §9).

  Also added `-ffp-contract=off`, so GCC can no longer fuse `a*b+c` differently from NumPy.

### 2026-10-29 — First MPI measurements: the sweep scales, the CSCV inherits the sweep's balance            [type: experiment]
- Tried: jobs 25491 (julia) and 25492 (haskell): ranks × threads matrix at 32 cores
  (1×32 … 32×1, dynamic distribution, CSCV at asset level, N = 918,000 strategies, 12,870 splits,
  batch 64), plus 1×1. Job 25494 (2 nodes) and 25495 (julia): CSCV batch size 1 … 1024.
- Result:
  - **1 rank × 1 thread:** sweep 233 s (haskell) / 281 s (julia), CSCV 134 s / 154 s. PBO = 0.2534 in
    every run, all results hashes identical.
  - **Sweep at 32 cores:** 29–31× for every ranks × threads split (7.6–7.8 s on haskell). MPI vs OpenMP
    inside a node makes no difference for this embarrassingly parallel phase.
  - **CSCV at 32 cores:** only **20.7× (32×1) to 23.5× (2×16)**. With 32 ranks, ranks spent up to 2.4 s
    inside collectives.
  - **Batch size:**

    | B | CSCV, 2 nodes | CSCV, 1 node |
    |---|---|---|
    | 1 | 31.6 s | 39.9 s |
    | 16 | **5.6 s** (best) | 6.2 s |
    | 1024 | 6.6 s | 6.7 s |

    B = 1 is slow mostly because every batch re-reads all strategy statistics from memory (12,870
    passes); the 2 × 12,870 collectives themselves cost ~4 s with TCP and ~9.5 s with UCX.
- Diagnosis (per-rank JSON, haskell 32×1): the dynamic sweep balances *time*, so ranks that drew cheap
  variants hold more of them: **24 to 34 variants per rank**. The CSCV cost is proportional to the
  number of strategies, so CSCV compute ranged **4.0–6.4 s across ranks**. The "communication" time is
  mostly fast ranks waiting at the Allreduce for the slowest one.
- Decision: rebalance strategies by count before the CSCV (`cscv_rebalance`: one `MPI_Alltoallv`; rank r
  gets the global ids [rN/P, (r+1)N/P)). It is switchable (`--cscv-rebalance 0|1`) and measured on and
  off in the same jobs (25499/25500). The lesson for the report: a two-phase pipeline needs a different
  decomposition per phase: time-balanced for the sweep, count-balanced for the CSCV.
- Side notes:
  - julia was heavily loaded by other users during 25491 (load ~103, 200 CPUs allocated), hence its
    slower 1×1 (281 s vs 242 s in Phase 2) and the 13–18% repetition spread. Comparisons stay within one
    job.
  - **Job 25493 (2 nodes) crashed in the UCX library:** with the default transport and 16 ranks per node,
    UCX's shared-memory init failed on haskell (`open(2)` ENOENT) and the ranks segfaulted in `libucs`.
    With `set -e` that killed the remaining configurations. Failed steps are now logged and skipped, and
    the UCX comparison stops at 8 ranks. All TCP runs worked.

### 2026-10-29 — Rebalance, two nodes, distributions and transports            [type: experiment]
- Tried:
  - CSCV rebalance off/on, interleaved in the same jobs (25499 haskell, 25500 julia).
  - 2 nodes × 16 cores (julia + haskell) with block/cyclic/dynamic distribution on TCP (25501) and on
    UCX (25502).
- Result:
  - **Rebalance:** CSCV at 32×1 goes from 5.99 to 5.41 s (haskell, −10%) and from 6.84 to 6.01 s (julia,
    −12%). The same holds at 16×2. No gain at ≤ 8 ranks, where the count imbalance is small. The exchange
    costs 0.06–0.3 s on TCP. It also cost 0.37 s for a single rank, where it does nothing, so it is now
    skipped there.
  - **Best CSCV:** 4.96 s vs 133.9 s for 1×1, i.e. **27.0×** on 32 cores (haskell 4×8). Best sweep: **30.8×**.
  - **2 nodes, dynamic:** sweep **7.95 s**, no worse than 32 cores of haskell (7.8 s) and better than
    32 cores of julia (8.85 s). Half the work runs on the faster Zen 5 cores, and each node's L3/memory is
    shared by 16 instead of 32 cores. The variant dispenser's ~918 small requests cost nothing at
    0.3 s of work per variant.
  - **2 nodes, block:** 19.1 s at 32×1 (rank imbalance 2.48), 11.7 s at 8×4. This is the MPI version of
    OpenMP's static schedule. Cyclic recovers most of it (8.9 s at 32×1, imbalance 1.13); dynamic is best
    everywhere.
  - **UCX vs TCP:** the sweep is unaffected. The CSCV is 2× slower on UCX (≈ 10 s vs 5.5 s) after a
    cyclic/dynamic sweep, because the rebalance then moves ~176 MB across nodes: **4.4 s on UCX vs
    0.2–0.3 s on TCP**. After a block sweep almost nothing crosses nodes, so UCX costs nothing there. UCX
    also crashed in 2 of 27 steps at 8×4 and in every 32×1 step (`libucs` segfault).
- Interpretation: the sweep is compute-bound and latency-tolerant, so any reasonable network and any
  distribution with good balance gets ~30×. The CSCV is where communication matters: the batched
  collectives are cheap, but the bulk rebalance is bandwidth-bound and exposes the bad default network
  path. The remaining CSCV gap to ideal (27× vs 32×) is not communication (≤ 0.3 s at 4×8). Candidates
  for Phase 4: memory traffic of the B × N OOS buffer and the per-batch re-read of all statistics.
- Decision: production settings are dynamic distribution, rebalance on, batch 16–64, ob1/TCP. Hybrid
  2×16 or 4×8 (one rank per socket/L3 group) is the default layout. Figures: `docs/figures/mpi_hybrid_matrix.pdf`,
  `mpi_two_node`, `mpi_cscv_batch`.

### 2026-10-29 — Real-data pipeline; Yahoo's ticker reuse; first real PBO numbers            [type: experiment]
- Context: EODHD did not answer the retention question, and Christoph decided to build with free data
  now and decide about buying later. Focus is stocks; crypto is a small side set (10 Binance USDT pairs,
  hourly).
- Built (`src/hpcta/data/`):
  - a per-symbol raw store with a manifest (SHA-256, date ranges, failures);
  - source adapters for Yahoo (development), EODHD (verified with the free demo key; ready for a paid
    month) and Binance (monthly zips, checksum-verified);
  - quality checks: bad rows dropped; unadjusted splits repaired only with the open-gap, persistence
    and inverse-volume signature; extreme and stale runs flagged;
  - a point-in-time universe: top N by trailing 60-day median dollar volume, monthly, as-traded prices,
    $5 floor;
  - a panel builder: total-return prices, gaps > 10 bars split into separate instruments.

  Raw and processed data stay on the PC (`data/`, git-ignored). Only manifests are committed
  (`data/manifests/`). Datasets go to the cluster per job and are deleted afterwards
  (`tools/upload_dataset.sh`, `slurm/real_data.sbatch`).
- Failures found and fixed on the way:
  1. **QC false positives:** EODHD's AMZN data (2001) triggered two "5:4 split" repairs that were real
     ±25% days. 3:2 and 5:4 ratios were removed, and the volume shift must now be at least half the
     split factor.
  2. **Ticker reuse on Yahoo:** Yahoo serves a historical ticker with the data of whoever owns it
     *today*. COMS (3Com) and CPWR (Compuware) are now unrelated penny stocks: 32× and 22× one-day
     jumps, 187 extreme moves in total. Fix: each ticker is clipped to its S&P 500 membership windows
     (fja05680, 1 year before to 1 month after), symbols with > 2 extreme moves are excluded (CPWR, EP,
     GR, PARA), and long gaps split instruments. EODHD avoids this natively (`_old` suffix).
  3. **A job stuck in the queue:** a 96 GB request did not fit haskell, which had 311 of 406 GB
     allocated to others. It was moved to julia with 64 GB.
  4. **Wrong Sharpe annualisation for hourly crypto:** results now carry `periods_per_year`.
- Survivorship, quantified: Yahoo has **718 of the 1,097** tickers that were S&P 500 members since 2000.
  **35% are missing** (delisted or renamed), and the dev universe has only 242 eligible names in 2000
  (500 by 2025).
- Result (scaling grid, 918 variants; jobs 25513 stocks, 25514 crypto):

  | | stocks (648 names, 2000–2026, daily) | crypto (10 pairs, 2018–2026, hourly) |
  |---|---|---|
  | sweep on 32 cores | 4.85 s (4.0 × 10⁹ bar updates) | 1.3 s |
  | PBO, portfolio level (918 strategies) | **0.13** | 0.05 |
  | PBO, asset level | **0.80** (595k strategies) | 0.13 (9.2k) |
  | best Sharpe (annualised) | 0.78 (long-only trend filters) | 1.46 (MA cross 15/100, long only) |
  | Deflated Sharpe of the best | 0.11 | 0.00 |

- Interpretation: choosing the best *single stock × strategy* in-sample is overfit 80% of the time.
  Choosing among whole portfolios is fairly robust (PBO 0.13). But after deflating for 918 trials, no
  winner is significant. The stock winners are long-only trend filters, i.e. mostly market beta on a
  survivorship-biased universe. This is exactly the kind of finding the tool exists for.

### 2026-10-29 — Phase 4 (CPU): layout, O(1) windows, STREAM ceiling, sufficient statistics            [type: experiment]
- Tried:
  - three kernels behind `--kernel` (same scaling problem, julia, job 25517):
    - `naive` (the reference);
    - `transposed`: asset-major copies, same arithmetic;
    - `fast`: O(1) windows from compensated running sums with an exact refresh every L bars, and
      monotonic deques for Donchian;
  - a STREAM triad benchmark (`hpcta_stream`) for the bandwidth ceiling, since there are no hardware
    counters;
  - Python CSCV brute force vs sufficient statistics for Opt 3.
- Result:

  | | 1 core | 32 cores | vs naive serial |
  |---|---|---|---|
  | naive | 242.5 s | 8.34 s (eff. 90.8%) | 29× |
  | + asset-major layout | 225.7 s | 7.35 s (eff. **96.0%**) | 33× |
  | + O(1) windows | **53.4 s** | **1.86 s** | **130×** |

  - Per family, naive → fast: MA cross 9.3×, z-score 5.5×, Donchian 3.4×, RSI 2.4×, TSMOM 2.0×. RSI's
    windows are only 2–30 bars, so it was never window-bound; it is now the most expensive family.
  - STREAM triad (julia, our 32 cores): 48 GB/s on 1 core, **90 GB/s on 32**. Even if every input byte
    came from DRAM, the naive kernel would need ≤ 9 GB/s and the fast kernel ≤ 42 GB/s.
  - CSCV sufficient statistics vs brute force (Python, PC): **33× at N=100, 67× at N=200**, with
    identical PBO and identical best strategy per split. It approaches T/S ≈ 157× as N grows.
  - Real panels (jobs 25519/25520): fast vs naive is 124× (stocks) and 122× (crypto) faster at 32 cores.
- Interpretation (the bottleneck section):
  - The naive kernel is compute-bound (O(L) window work), not memory-bound: it needs only ~10% of the
    bandwidth. Its residual parallel inefficiency (91%) came from shared-cache pressure of the strided
    reads, and the asset-major layout removes most of it (96%). That confirms the Phase 2 hypothesis.
  - The O(1) rewrite attacks the actual bottleneck (algorithmic window cost). The fast kernel now sits
    within ~2× of the bandwidth ceiling, so further CPU gains would need less data per bar: float32
    prices, byte masks packed into bits, or several variants per asset scan (reuse in L1/L2).
- Correctness: the fast kernel's results are **bit-identical on synthetic data** (returns depend only on
  discrete decisions, and none flipped). On real data a few decisions flip: 99.9999% of block sums are
  identical for stocks and 98.3% for crypto.
- Failure → fix: the crypto disagreements came from the **reference itself**. With tick-quantised or
  flat prices, two MAs or a window's standard deviation are mathematically equal or zero, and the naive
  decision is driven by the last bit of rounding (z = noise/noise). A relative tie tolerance ε = 1e-10
  was added to the spec and all implementations (ENGINE.md §5). After it: crypto 99.73% identical,
  PBO identical, the same best strategy in all 12,870 splits (job 25526). Python ↔ C++ stay bit-identical
  (job 25522).

### 2026-10-29 — Selection agents: selecting less beats selecting the best            [type: experiment]
- Tried: walk-forward agents on the sweep's portfolio returns (`src/hpcta/agents.py`, jobs 25538 stocks,
  25539 crypto):
  - L0: the trailing best Sharpe;
  - L1: equal weight on the top-k (k = 5, 20, 50), plus equal weight over all 918 variants;
  - L2: Hedge (multiplicative weights over variants, updated every bar).

  Training windows are 2 years (stocks) / 90 days (crypto), rebalancing is quarterly / weekly, with a
  5-bar embargo. Each configuration counts as a trial (DSR with N = 8, and a PBO across the
  configurations' OOS series).
- Failure → fix: the first η grid (0.5–8) saturated Hedge: weight turnover of ~6.7 per rebalance, and
  identical results for every η. The textbook rate η = √(8 ln N / T) maps to ≈ 0.01 in our units (η per
  typical |return|), so the grid became {0.003, 0.01, 0.03}.
- Result:

  | agent | stocks OOS SR (IS SR of pick) | crypto OOS SR (IS SR of pick) |
  |---|---|---|
  | best (L0) | 0.37 (1.53) | 0.15 (3.74), −25% total |
  | top 5 / 20 / 50 | 0.42 / 0.53 / 0.57 | 0.31 / 0.24 / 0.20 |
  | equal weight | 0.66, max DD 13% | 0.49 |
  | Hedge η = 0.003 / 0.01 / 0.03 | 0.69 / 0.64 / 0.53 | 0.92 / 0.52 / 0.59 |
  | PBO across the 8 configurations | 0.52 | 0.11 |

- Interpretation: on stocks, OOS performance falls monotonically with selection intensity. The best
  backtest keeps a quarter of its in-sample Sharpe; averaging and regret-bounded online weighting do best.
  Which agent is best is a coin flip (PBO 0.52), so no agent "wins" reliably. On crypto Hedge is
  consistently ahead (PBO 0.11). Caveats: switching costs between variants are not charged, and the
  equities are survivorship-biased. The ordering, not the level, is the finding. This matches the
  hypothesis in VISION §3.
- Next: charge switching costs, test on survivorship-free data, and an L3 (learned) agent as a stretch.
- Follow-up (jobs 25540/25541): re-weighting is now charged 5 bp per unit of L1 weight change (Hedge every
  bar). Stocks: best 0.33, top 5/20/50 0.39/0.50/0.55, equal 0.66, Hedge 0.68/0.62/0.50, PBO across
  agents 0.42. Crypto: best 0.09 (−41% total), equal 0.49, Hedge 0.88/0.45/0.53, PBO 0.10. Same
  ordering, so the conclusion is robust to switching costs.

### 2026-10-29 — GPUs: CUDA 24× the CPU; an OpenACC loop-mapping trap            [type: experiment]
- Tried: the standalone CUDA and OpenACC engines on both GPU types (job 25537, RTX 6000 Ada; job 25556,
  RTX PRO 6000 Blackwell), against the naive and O(1) CPU kernels on the same node. Synthetic problem:
  918 × 1,000 × 5,040.
- Result:
  - CUDA float32 takes 0.056 s for the kernel plus 0.021 s for transfers. That is 24× the 32-core O(1)
    CPU engine (1.86 s) and 3,100× the naive serial engine.
  - CUDA float64 takes 0.55 s. It is 10× slower because FP64 runs at 1/64 rate on these workstation GPUs.
  - Block sizes 64/128/256 perform the same. The kernel uses 56–64 registers with no spills.
  - Float64 block statistics are bit-identical to the CPU. Portfolio returns differ by ≤ 4e-10 relative
    (summation order).
  - Float32 changes 86% of the block statistics: decisions near thresholds flip. Yet the PBO is
    identical (0.348), and the IS-best strategy is the same in 99.9% of the splits.
- Failure → fix: OpenACC first took 5.4 s, 70× slower than CUDA. `-Minfo=accel` showed why: `parallel
  loop collapse(2)` mapped (variant, asset) to gangs only, and nvc++ vectorised the short
  window-refresh loops inside. So each pair got a 128-thread block whose time loop ran on one thread. The
  fix was `gang vector collapse(2)` plus `loop seq` on every inner loop: 0.148 s on Blackwell, 2.6× CUDA.
  A larger chunk (256 variants per launch instead of 64) gave another 1.45×, by filling the GPU.
- Interpretation: on these GPUs, single precision is the right choice for measuring overfitting. Even with
  directives, you have to read the compiler's mapping report.
- Next: the Ada rerun with the fixed mapping (25557), and a multi-GPU sweep on MareNostrum 5 (plan).

## 2026-10-29 — Ada OpenACC rerun, GPU problem sizes, profiler access

- Goal: close the last report TODO (OpenACC on Ada after the mapping fix) and answer *when* the GPU pays off.
- Result (25557, haskell, RTX 6000 Ada): OpenACC float32 5.41 s → 0.142 s with the same chunk (64), a 38×
  gain from the loop mapping alone; chunk 256 gives 0.140 s. On Ada the larger chunk barely helps (it
  gave 1.45× on Blackwell, which has more SMs to fill). OpenACC is now 1.8× CUDA on Ada (2.6× on
  Blackwell). Float64: 0.654 s, as fast as CUDA float64. PBO unchanged (0.348) in every precision.
  Correction: the earlier "36×" compared the Ada "before" with the Blackwell "after".
- Result (25573, julia, Blackwell): problem-size sweep, 918 variants × 5,040 bars, CPU O(1) kernel on 32
  cores vs CUDA float32 incl. transfers: 2.1× at 10 assets, 5.6× at 30, 7.0× at 100, 16.8× at 300,
  31× at 1,000, 28× at 3,000. The GPU time is flat from 10 to 30 assets (9k–28k threads do not fill
  the GPU). The crypto shape (10 assets × 76,646 bars) gains only 1.9×: few threads, each walking a
  long series sequentially.
- Failure: Nsight Compute stops with `ERR_NVGPUCTRPERM`: GPU performance counters are restricted to
  administrators on SciTech (like `perf_event_paranoid=4` on the CPUs). Nsight Systems needs no counters;
  a timeline job (`slurm/gpu_nsys.sbatch`, 25688) is queued.
- Side note: cluster access was interrupted for ~2 h (a gateway lockout after repeated failed logins from
  an expired credential in our tooling). Our ssh helper now stops after one failed attempt.
- Figure: `docs/figures/gpu_sizes.pdf` (appendix A2).

### 2026-10-29 — Buy-and-hold benchmark; comparison with the literature            [type: analysis]
- Tried: `buy_and_hold()` holds every universe member long, with the strategies' lag, costs and
  denominator. It is scored on the agents' OOS bars and is not a trial (jobs 25558/25559).
- Result: buy-and-hold has OOS Sharpe 0.72 on stocks (the best agent, Hedge, has 0.68) and 0.91 on
  crypto (Hedge 0.88; its drawdown is 63% vs 81%). **No agent beats buy-and-hold.**
- Comparison:
  - The best backtest's haircut is 1.53 → 0.33 (−78%). Suhonen et al. (2017) report a median −73% from
    backtest to live (−80% for equity strategies) across 215 bank strategies.
  - McLean & Pontiff (2016) report −26% OOS for published anomalies; ours is larger, as expected for
    the maximum over 918 unfiltered trials.
  - Agrees with Sullivan, Timmermann & White (1999) and Bajgrowicz & Scaillet (2012): technical rules
    lose to buy-and-hold after costs, and the future best rule cannot be picked ex ante.
  - Equal weight beating selection is the strategy-level version of DeMiguel et al. (2009).
  - Wiecki et al. (2016) found that IS Sharpe barely predicts OOS (R² < 0.025).
  - Hudson & Urquhart (2021) found crypto rules profitable, except for Bitcoin OOS. We find no reliably
    selectable rule.
- Interpretation: the engine reproduces the published picture, with PBO/DSR numbers on one reproducible
  grid. The survivorship bias flatters buy-and-hold most, so the comparison is optimistic for the market,
  not for the strategies.

### 2026-10-29 — Significance: the direction holds, single differences do not            [type: analysis]
- Tried: a paired circular block bootstrap of Sharpe differences, `metrics.sharpe_diff_bootstrap`,
  comparing each agent with equal weight and with buy-and-hold. Settings: blocks of 21 days / 168 hours,
  2,000 resamples, centred two-sided p. In a null simulation with volatility clustering it rejects 5.3% at
  the 5% level, so it is well calibrated. Jobs 25570 (stocks) and 25571 (crypto).
- Result, stocks: best / top-5 / top-20 / top-50 trail equal weight by −0.33 / −0.28 / −0.16 / −0.12.
  None of these is significant: best vs equal has CI [−0.70, +0.09], p = 0.10. Best vs buy-and-hold is
  p = 0.05.
- Result, crypto:
  - best, top-20 and top-50 trail buy-and-hold at p ≈ 0.03;
  - Hedge (η = 0.003) beats equal weight at p = 0.03;
  - none of these survives Holm over the 8 comparisons.
- Interpretation: 25 years of daily data cannot separate Sharpe ratios closer than about 0.4. The report
  now claims the consistent *direction* across agents and markets, not individual wins. This matches the
  literature: DeMiguel et al. also mostly could not reject equality with 1/N.

### 2026-10-29 — Survivorship bias measured instead of assumed            [type: analysis]
- Tried: `tools/survivorship_check.py`. It compares our panel's equal-weight buy-and-hold (close to close,
  no costs) with RSP (the investable equal-weight S&P 500, total return) and SPY, 2003-05 to 2026-10.
- Result: ours has CAGR 14.0% and Sharpe 0.75; RSP has 11.3% and 0.64; SPY has 11.5% and 0.68. The daily
  correlation with RSP is 0.992.
- Interpretation: the bias is at most +2.7% a year (+0.11 Sharpe); the gap also contains our
  liquidity-based selection and daily vs quarterly rebalancing. Corrected, buy-and-hold (~0.61) ties with
  equal weight and Hedge. EODHD would turn the bound into an exact number, but it can't change the
  conclusions.

### 2026-10-29 — Sensitivity: costs decide the agents, S moves the PBO, CSCV cost is linear            [type: experiment]
- Tried: `slurm/sensitivity.sbatch` (job 25613), on both real panels:
  - transaction costs 0/5/10/20 bp at S = 16, measuring asset/portfolio PBO, best variant and agents;
  - CSCV blocks S = 8/12/16/20 at 5 bp, i.e. 70 to 184,756 splits.
- Result:
  - Stocks asset-level PBO is flat in costs (0.80–0.81). Portfolio PBO falls from 0.14 to 0.06: costs
    remove the noisy high-turnover winners.
  - The best variant's DSR falls from 0.16 (0 bp) to 0.00 (20 bp).
  - PBO depends on S: stocks asset level is 0.70 / 0.61 / 0.80 / 0.74 for S = 8/12/16/20. The portfolio
    level is stable at 0.13–0.14.
  - CSCV time is exactly linear in the number of splits: 3.27 s for 12,870 and 47.6 s for 184,756, i.e.
    2.3·10⁹ strategy-splits/s on 32 cores. Communication is 6%.
  - Agents vs costs, stocks: at 0 bp, equal weight (0.82) and Hedge (0.79) beat buy-and-hold (0.72). At
    20 bp, equal weight drops to 0.18, while Hedge keeps 0.53.
  - Agents vs costs, crypto: equal weight collapses (−0.75 at 10 bp, −3.24 at 20 bp; hourly strategies
    turn over a lot), while Hedge keeps 0.70–0.88.
- Interpretation: Hedge is the cost-robust agent, because it concentrates on low-turnover variants. The
  PBO is a statistic with its own variance across S, so a single PBO should be quoted with its S.

### 2026-10-29 — Figures, appendix, slides with real charts            [type: communication]
- Done:
  - Seven new figures: GPU comparison, time breakdown, sensitivity, universe coverage, survivorship,
    CSCV diagnostics, bootstrap intervals.
  - A 3-page figure appendix (A1–A6) after the EuroHPC plan, with one-sentence pointers in the main
    text. The body stays at 7 pages.
  - Slides 2, 5 and 6 now carry native charts: λ histogram, CSCV as the next bottleneck, agents vs costs.
    Visually checked through LibreOffice; a PDF copy is committed.
- Lesson: data labels on a log-scale bar chart are placed differently by PowerPoint and LibreOffice.
  Putting the values into the category labels is renderer-proof.

### 2026-10-30 — Independent review, robustness checks, HPC-first report            [type: experiment]
- Context: four independent reviews (numbers vs result files, strict examiner, methodology against the
  papers, public-release audit) before submission.
- Findings that changed results:
  - The asset-level PBO of 0.80 is mostly a small-sample artefact. In 34% of the splits the in-sample
    winner's stock is not in the universe out of sample, and its in-sample Sharpe (median 5.5) rests on a
    few bars. Restricted to stocks that are members for at least 25 / 50 / 90% of every block, the PBO is
    0.21 / 0.31 / 0.29 (25694). New `python -m hpcta robustness`.
  - Portfolio-level PBO under a no-skill null (demeaned, block-bootstrapped returns): mean 0.39 (stocks)
    and 0.49 (crypto), 90% bands 0.00–0.88 and 0.11–0.85. The 918 variants behave like 3–4 independent
    bets (participation ratio of the correlation spectrum), so a single PBO is noisy. Crypto's 0.05 is
    below the band; stocks' 0.13 is not distinguishable from no skill.
  - The Deflated Sharpe Ratio depends on the trial count and variance: 0.11–0.99 for the best stock
    variant. White's Reality Check and Hansen's SPA (new; tested for size and power) settle it: the
    strategies beat cash (p ≤ 0.01), none beats buy-and-hold of the universe, in mean or volatility-matched.
  - Hedge's learning-rate scale used the median |return| of the whole sample: a small look-ahead. Fixed
    (first training window only) and tested. Stocks barely change; on crypto Hedge η = 0.003 now reaches
    0.97 and beats equal weight by +0.48 (p = 0.002, survives Holm), tying with buy-and-hold (0.91).
  - Sensitivity rerun (25707): same conclusions; the S = 20 CSCV took 51.7 s (47.6 s in 25613), a 9%
    difference between jobs.
- Failure → fix: cachegrind died with SIGILL twice. First our znver4 build (AVX-512), then EESSI's zen4
  HDF5, which initialises with AVX-512 stores. Valgrind cannot decode AVX-512; the job now switches EESSI
  to its zen2 (AVX2) stack and builds an x86-64-v3 copy of the sweep.
- Report: HPC-first. Methodology (timers, efficiency, Karp–Flatt: serial fraction 0.2–0.5%, Amdahl
  predicts the measured 29×), GPU problem sizes and the time breakdown in the body, "what failed and
  pivots", the science section shrunk to a table and two paragraphs, the EuroHPC plan derived from the
  measured rates (353 → 400 GPP and 72 → 80 ACC node-hours; scaling studies dominate). About 20 numbers
  corrected (e.g. GPU transfer share 25–27%, OpenACC ratio only for the float32 kernel, the GPU kernel is
  FP32-bound: the Ada/Blackwell time ratio 1.36 matches their FP32 peak ratio 1.32).
- Repo: MIT licence, HTTPS clone URL, cluster access details removed, helper scripts take `$HPCTA_SSH`.

### 2026-10-30 — Survivorship-free panels: EODHD stocks and point-in-time crypto            [type: experiment]
- Context: the Yahoo panel only had today's S&P 500 members (36% of historical tickers missing) and the
  crypto panel was 10 hand-picked coins. Both are survivorship-biased in the direction that flatters
  buy-and-hold. Bought one month of EODHD ("All World"; 50,976 US common stocks incl. delisted) and
  listed every USDT pair in Binance's public archive (757, delisted ones included).
- Build: NYSE+NASDAQ only (21,846 tickers, 21,316 with prices; OTC/pink excluded), QC excludes 3,429
  junk series (test tickers, warrants, series with 100+ wild jumps), point-in-time top 500 by trailing
  60-day dollar volume: 2,090 names over 2000–2026, 76% of them gone by 2026. Crypto: 587 risk assets
  after removing stablecoins, gold, leveraged and Binance's 2026 tokenized stocks (AAPLB, NVDAB, …);
  point-in-time top 10 by 30-day quote volume: 94 series incl. BCC, LUNA, FTT. The equity QC rule
  "> 2 moves of > 75% = reused ticker" had silently dropped LUNA; crypto now keeps real crashes.
- Results (25819 stocks, 25776 crypto; sensitivity 25820/25821):
  - Stocks: buy-and-hold Sharpe 0.72 → 0.65 (the year 2000: +34% → −18%); best backtest 0.33 → 0.20;
    every selecting agent now loses to equal weight *significantly* (best −0.51, p = 0.011); equal weight
    (0.72) and Hedge (0.70) are indistinguishable from buy-and-hold. Asset-level PBO 0.80 → 0.46 over
    1.9M candidates (0.12–0.17 well-sampled). Reality Check vs buy-and-hold still p = 1.0.
  - Crypto: buy-and-hold +3,142% → −47% (Sharpe 0.91 → 0.34, drawdown 95%). Best backtest −0.59 (−98%),
    equal weight 0.07; Hedge 0.60 is the only agent above buy-and-hold (+0.53 vs equal, p = 0.017).
  - The residual +2.3%/yr of the stock panel over RSP (2003–) is the volume tilt of a top-500 universe,
    not missing failures (it was +2.7% with survivors only; the 2000–02 bust is outside RSP's history).
- Conclusion: every qualitative claim survives; the comparisons with buy-and-hold become trustworthy;
  the "selection hurts" result becomes significant on stocks. The survivors-only runs are kept as the
  last row of Table 5: survivorship bias measured end to end with our own pipeline.
- Failures → fixes: the archive throttled 32 parallel downloads (503) → retry with backoff; the
  robustness step crashed when no crypto asset was a member in every block → filters with no
  qualifying asset are skipped.

## 2026-10-31 — Final tweaks: honest HPC need, the course's five questions
- Audited the whole package against the brief once more (three independent passes: report, repo,
  slides + experiments); 31 fixes, all numbers now traceable to the job that produced them.
- Honest framing of the HPC need: each production run fits one node or one GPU in minutes; the cost is
  in the combinatorial statistics (splits grow as C(S, S/2), bootstraps and configurations multiply
  them); the cluster's value was measurement (1–32 cores, two nodes, GPU) and the two-month optimisation
  loop; the EuroHPC request is dominated by the scaling questions SciTech cannot answer. Said so in the
  plan, the conclusions and the speaker notes.
- EuroHPC plan item (e): conditional rule selection (which rule families work on which assets or
  regimes) as the follow-up whose nested validation multiplies the CSCV cost; roadmap "after submission".
- Problem section rewritten in the course's own vocabulary (session M4S1: domain, computation and data,
  parallel pattern, bottleneck, metric): ensemble of backtests, task-parallel over variants and
  data-parallel over assets, feeding a reduction-heavy analysis; bottleneck moves from load balance to
  memory to communication to I/O; metrics are throughput, time-to-decision and quality, not FLOPS.
- Body stays 7 pages (14 total), submission PDF and slides rebuilt and validated; tag v1.0 on the final commit.
- Left for the team: make the repository public at submission, upload the PDF, rehearse the 5 minutes.
- Conditional selection, first pass (`tools/conditional_selection.py`, Fig. A7): the question behind
  item (e) tried the cheap way, one split instead of a CSCV. Rule families (5 x {LS, LO}) x asset types
  (tercile by trailing volatility, dollar volume or 1-year return among the month's members, point in
  time); map on the first half of the months, traded on the second. Stocks: the map never beats equal
  weight or buy-and-hold and trails the single best family (-0.22 / -0.43, p = 0.07 / 0.02); crypto: the
  map picks the same family in every bucket. What persists across halves is the asset effect (every
  family, including long-only, earns more on past winners: cross-sectional momentum), not a rule effect.
  Written into Sec. 9, Fig. A7 and item (e); the nested version stays in the plan as a null to reject.
- After the freeze, outside the report (dashboard sections 5 and 6, both marked exploratory):
  - `tools/momentum_asset_effect.py`: the asset effect of Fig. A7 traded directly, survivorship-free,
    with the engine's execution semantics. Stocks 2001-2026: winners 0.69, buy-and-hold 0.58, losers 0.32;
    losers lag buy-and-hold significantly (p < 0.001), winners minus losers +0.36 (p = 0.014), the winners
    leg alone +0.11 (p = 0.20). Crypto top-10: the sign flips (winners 0.37, losers 0.76; 3 coins per leg).
  - `tools/sector_explorer.py`: Yahoo sector labels for the 1,074 survivors (the delisted names have no
    free point-in-time label), rule family x sector Sharpe per half; a browser, labelled survivors-only.
  - The paper agent runs forward from 2026-10-31 via a Windows scheduled task (hourly `step`;
    `hpcta-paper-agent/run_step.cmd`); its replay ended at 82.6k vs 70.5k buy-and-hold, and the October
    catch-up (735 hours) left it at 82.6k vs 58.9k.
- Point-in-time sectors for the dead names (`tools/sector_edgar.py`): company names from the EODHD symbol
  lists, SEC EDGAR ticker and name indexes -> CIK -> SIC code -> Fama-French 12 industries. 1,888 of 2,090
  panel names labelled, 94% of membership months (76% for the delisted names). SEC returns 403 to any
  User-Agent containing a github.com URL; a plain "name email" string works. Dashboard section 6 now
  switches between the EDGAR labels (default) and the Yahoo survivors-only labels, and the bias is
  visible in the toggle itself: tech buy-and-hold 2000-2013 is 0.06 with the dead names and 0.24 without.
- Momentum study extended: vol-matched legs (no change: winners 0.69 -> 0.68) and costs 0/5/10/20 bp
  (winners 0.70 -> 0.65; losers lag buy-and-hold at every cost, p < 0.001).
- External review (a second model reading the repo and PDF, 94/100) checked: Table 1 did run off the
  page (software row cut at "CUD", from the audit edit) -> wrapping cells; Sec. 7 was a table plus one
  paragraph on bit-identity -> now opens with a walk-through of Table 3; Sec. 9 trimmed to make room;
  contributions and AI-use statement added to the conclusions (none before; the proposal had one);
  tag v1.0 moved to HEAD so the cited tag is the submitted state. Not acted on: two nodes = one node
  (QoS cap, already explained), standalone GPU engines (stated in the matrix).

### 2026-11-08 — Professor's answer on the QoS raise: no; wording fixed instead            [type: decision]
- Asked (hpca38) for a temporary raise to 128 CPUs so the two-node runs could compare 1 x 32 with
  2 x 32 cores. Answer: he cannot change the student QoS himself; use the results we have, the
  1 x 32 vs 2 x 16 comparison is useful for the cost of distributing fixed work across nodes but
  does not establish the speedup from a second set of 32 cores; state the restriction as a limitation
  and describe the experiment we would have run.
- Done: Sec. 5 MPI paragraph now says "16+16, the same 32-core budget ... splitting fixed work over
  Ethernet costs nothing, but this is not the speedup from a second set of 32 cores"; Limitations names
  the QoS (32 cores per user, could not be raised), the 16+16 split and the unrun 1 x 32 vs 2 x 32 sweep
  and CSCV; the P5 pivot line carries the QoS cap. Slide 4 MPI stat reads "split 16+16 over two nodes as
  fast as 32 on one". Body kept at 7 pages (MPI figures 0.70 -> 0.66 linewidth, three micro-trims in
  Sec. 9 / 10 / pivots). Report cites tag v1.3; submission PDF regenerated (14 pages).

### 2026-11-16 — 64 cores and 32+32 over two nodes, under a one-day 128-CPU limit            [type: experiment]
- The cluster admin (Francisco) raised hpca38 to 128 CPUs (64 physical cores) until 17 Nov 08:00 after
  the professor forwarded the request. Same binaries (Oct 29), inputs and settings as the earlier runs.
- Jobs: 30901 two nodes 32+32 (2x32, 4x16, 8x8, 64x1; dynamic and block); 30902 julia 64 cores
  (1x64, 2x32, 4x16, 64x1); 30922 haskell 64 cores (first attempt 30903 sat on "Priority": haskell had
  102 GB free and the script asks 1 GB per CPU = 128 GB, so resubmitted with --mem-per-cpu=384M);
  30904 OpenMP ladder on julia 1..64 cores + 128 SMT threads with the serial engine (37 min).
- Results (naive kernel, medians of 3): julia 29.0x at 32 cores (91%), 55.0x at 64 (86%), 74.9x at 128
  SMT threads (58%). Sweep / CSCV with one rank per node: 1x32 julia 8.83 / 6.48 s, haskell 7.86 / 5.35,
  2x16 two nodes 7.95 / 5.83; 1x64 julia 4.59 / 3.35, haskell 4.41 / 3.28, 2x32 two nodes 4.35 / 3.05
  (0.13 s in collectives). So the second node adds its cores at no network cost for this phase; the
  earlier "two nodes = one node" result was the cost of distribution at fixed work, this is the gain.
  Other rank layouts within 3%. Hash and PBO identical in every run.
- Written into Sec. 5 (one sentence each in the OpenMP and MPI paragraphs), Limitations (the cap was
  lifted for one day only, all other results stay within 32 cores), Fig. A8 (`tools/plot_node64.py`),
  REPRODUCE Sec. 3b, README, slide 4 stats and notes. Body still 7 pages. Tag v1.4.

### 2026-11-17 — Progress presentation for 24 Nov            [type: deliverable]
- The professor's announcement: 24 Nov is a 10-minute progress review with a fixed outline (problem,
  workload, why HPC; planned solution and technologies; what ran on SciTech incl. Slurm evidence;
  measurements and what is missing; problems, division of work, plan). Final deadline moved to 15 Dec,
  with a recorded ~10-minute group video that must state each member's contribution.
- `docs/slides/build_progress.js` -> `Group06_Progress_Presentation.pptx` (+ PDF): 13 slides in that order,
  speaker notes on every slide. The contribution table is a placeholder for the group to fill in.
  The 5-minute deck stays as it was.
- Fig. A8: wider gap between the panels (the 74.9x label touched the right panel's axis label); report
  and submission PDF rebuilt, still 14 pages.
- Same day, after feedback from Christoph: retitled "Is the Best Trading Strategy Just Luck?" with a subtitle that
  says what we do; a new slide 2 explains trading rules, backtests and the Sharpe ratio before the statistics
  (best US-stock backtest 1.43 -> 0.20); CSCV/PBO gets its own slide in plain words. Style simplified: all slides
  white, one accent colour, no badges, card headings or captions; tables and inline bold instead. 14 slides.
- Visual version: text moved into the speaker notes; every slide now carries a figure or diagram (16 slides).
  New figures from `tools/plot_slides.py`: a real trading rule on JPM 2018-2021 (50/200-day cross, Sharpe 0.34 vs
  0.54 for buy-and-hold) and 918 zero-edge random strategies (best in-sample Sharpe 1.73, afterwards -0.18). New
  native diagrams: CSCV block splits -> rank -> PBO; data timeline and workload products; the two decompositions
  (dynamic queue of rules to threads; equal CSCV shares -> Allreduce); the two nodes with ranks, threads, GPUs and
  the Ethernet link; symptom -> fix pairs; plan as a Gantt chart; SciTech vs MareNostrum 5 cores to scale. The
  correctness evidence is a table of the 16 Nov runs: 48 runs over 3 jobs and 2 nodes, one results hash
  (the October jobs share another hash: their regenerated input file has a different checksum).
- Slide 15: the contribution table is replaced by how the group worked: all six members worked on the whole
  project (ideas, design and results discussed together), with every build and Slurm job run from one SciTech
  account and one repository for organisation; speaker notes updated to match. Deck and PDF rebuilt.

### 2026-12-03 — Report proofread, first fixes            [type: deliverable]
- Sec. 9: conditional selection "never beats equal weight" was stronger than Fig. A7 shows (crypto +0.81 vs
  equal weight, p = 0.07); now "never significantly beats equal weight (p >= 0.07) or buy-and-hold".
- Abstract: Hedge "matches or beats buy-and-hold on both markets, though not significantly" (stocks: 0.54-0.70
  across configurations vs 0.65); 55x on 64 cores added next to 29x on 32.
- A third compute node, fortran (2 GPUs, 756 GB), is in Slurm now (`sinfo`, 24 Nov); it was not there when we
  characterised the cluster on 28 Oct, and none of our jobs ran on it. Hardware caption says so.
- Accounting rerun (`tools/slurm_accounting.sh`): 95 jobs, 594 allocated core-hours (was 80 / 422 before the
  16 Nov runs). Report cites tag v1.5, to be created at submission. Body 7 pages, 14 in total; submission PDF
  rebuilt.
- Professor's suggestion at the progress review: ask for more cores. Requested by email: a one-day raise to
  256 CPUs (128 cores) for 1-128-core scaling, STREAM at 32-128 cores and two/three-node runs.

### 2026-12-03 — Final presentation for the video            [type: deliverable]
- `docs/slides/build_final.js` -> `Group06_Final_Video_Presentation.pptx/.pdf`: 17 slides built from the progress
  deck (same style and figures; slide 7 "the two SciTech nodes we used"), plus "What we found" (walk-forward Sharpe
  ratios of best / equal weight / Hedge / buy-and-hold on stocks and crypto; PBO 0.46; no rule beats buy-and-hold
  in mean return; survivorship -47% -> +3,142%) and "Who did what" (placeholders until each member sends their lines).
- Speaker notes are the video script: about 1,200 words (~9.5 min), six parts of 1:30-1:50, each opening with the
  speaker's name and contribution, as the brief asks. The old 5-minute final deck (build_slides.js) is kept.
- PDF converted with an en-US LibreOffice profile: the system locale printed chart decimals as "0,72".
- Open: contribution lines, speaker assignment; if the 128-core raise is granted, slides 9, 10, 14 and their notes.

### 2026-12-11 — 128 cores and 64+64 over two nodes, under a one-day 256-CPU limit            [type: experiment]
- After the progress review the professor suggested more cores; the admin (Francisco) raised hpca38 to 256 Slurm
  CPUs (128 physical cores) for one day, GPU limit unchanged. Same binaries (Oct 29), scripts (e12fdbd on the
  cluster), inputs (same SHA-256) and settings as the 16 Nov runs.
- julia had only 184 CPUs free, so the one-node runs used haskell: 44903 MPI matrix at 128 cores (1x128, 2x64,
  4x32, 128x1) and 44904 OpenMP ladder 1..128 cores + 256 SMT threads (35 min). The first two-node job (44902,
  julia+haskell, 64+64) timed out after 1 h: srun could not launch the tasks on julia ("timeout waiting for task
  launch", PMIx fence timeouts) and julia went to DRAIN ("Kill task failed"). Rerun as 44928 on haskell+fortran:
  fortran has haskell's CPU (EPYC 9755) and sits on the fast subnet (vmbr0 10.205.20.32), so ob1/TCP works
  unchanged. 44928 took 2:47 with no failed step. The partial output of 44902 is kept in results/.
- Results (naive kernel, medians of 3). OpenMP on haskell: 29.1x at 32, 54.8x at 64, 97.4x at 128 cores (76%,
  imbalance 1.11), 127.5x with 256 SMT threads (50%). Karp-Flatt at 128 cores 0.25% (0.27% at 64): still a
  fixed ~0.3% serial fraction, the loss beyond 64 is that plus load imbalance (918 rules over 128 threads).
  MPI at 128 cores: one node 1x128 2.80 / 3.09 s (sweep / CSCV), 4x32 2.52 / 1.65 s; two nodes 2x64 2.22 / 1.99 s
  (0.13 s in collectives), 4x32 2.17 / 1.53 s, 8x16 2.24 / 1.35 s (99x the 134 s single-core CSCV). One
  process with 128 threads no longer scales the CSCV (3.1 s, as at 64 threads); ranks are needed there. Two
  nodes match or beat one node at every core count. Hash f6ce32ca6fe1f43e and PBO 0.2534 in every run.
- Fig. A8 is now `node128.pdf` (`tools/plot_node128.py`: both ladders; one node vs two at 32, 64 and 128 cores);
  `node64.pdf` is kept for the progress deck. Report: abstract (97x on 128), Sec. 5 OpenMP and MPI paragraphs,
  hardware caption (fortran used for one job), technology table, P5 pivot, Limitations; accounting rerun:
  99 jobs, 1,021 allocated core-hours (the timed-out 44902 alone is 257). Body still 7 pages, 14 in total;
  submission PDF rebuilt. README, REPRODUCE Sec. 3c.
- Final deck: slide 7 "Parallel technologies on the SciTech nodes", slide 8 99 jobs and the 128-core runs in the
  hash table, slide 9 "97x on 128", slide 10 the new figure, slide 14 "one-day raises to 64, 128"; notes of
  slides 7-10 and 14 updated. The progress deck stays as presented.

### 2026-12-15 — Final video and submission            [type: deliverable]
- The group recorded the video on the progress-review deck (16 slides), each member reading their own part.
  For the video that deck got a final-presentation title and slide 15 "Who did what" (each member's main focus)
  in place of the 24 Nov plan: `docs/slides/Group06_Final_Video_Deck.pptx/.pdf`, now the slides linked in the README.
- Slide changes cut at the spoken slide boundaries (word timestamps from a local Whisper transcription), loudness
  normalised to -16 LUFS, played at 1.1x (pitch kept): 11:10 at 1080p.
- Tag v1.5 on this commit, as cited in the report; repository made public for the instructor.
- The video itself is in the repository: `docs/video/Group06_Final_Video.mp4` (the 1.1x version, 11:10).

### 2026-12-19 — Follow-up: CSCV breakdown, scaling model, ISC poster plan            [type: analysis]
- Grade 92; feedback: explain why the CSCV is now the bottleneck. The professor suggested an ISC 2027 poster
  (deadline 20 Jan) and a EuroHPC Benchmark Access proposal (needs a PI at IE).
- `tools/plot_poster.py` -> `docs/poster/`: absolute time per phase (backtests, CSCV compute, CSCV communication)
  at 1-128 cores with the baselines named (44904 for the 97x, 25492 for the full pipeline), strong and weak scaling
  in separate figures, and a model (work inflation, imbalance tail, largest work item, CSCV collectives) that
  matches 64/128 cores within 3% and predicts a plateau near 200x at 512-1,024 cores; julia predictions for 128 cores.
- Why CSCV: untouched by the kernel optimizations (74% of the run on real data), cost set by splits not data length,
  about 260 GB of memory traffic per run (43x in one process, 145x over 128 ranks), then 404 collectives.
- `slurm/mpi_scaling.sbatch`: new KERNEL knob. Plan, January commands, resource estimate and abstract draft:
  `docs/poster/PLAN.md`.
