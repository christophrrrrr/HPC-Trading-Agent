# ISC 2027 poster and EuroHPC Benchmark Access: plan and first results

Follow-up to the professor's email of 19 Dec 2026 (optional, no effect on the grade). Christoph presents.
Figures and numbers: `PYTHONPATH=src python tools/plot_poster.py --out docs/poster` (data already in `results/`).

## Deadlines

| Date | What |
|---|---|
| early Jan 2027 | one day with 128 (ideally 256) cores on SciTech: the tests below |
| 20 Jan 2027 | ISC research poster: 250-word abstract, 1,000-word extended abstract, 1-page draft poster PDF (≤10 MB) |
| 1 Feb / 1 Mar 2027 | EuroHPC Benchmark Access cut-offs (needs a PI employed at IE; access 2–3 weeks later, ≤3 months) |
| 2 Mar 2027 | ISC notification |
| 14 May 2027 | final poster (A0 portrait max) |
| 8–10 Jun 2027 | ISC Hamburg; 1-minute pitch and poster reception on 9 Jun |

## 1. What we already know (no new runs)

**Baselines.** Backtests only: job 44904, serial engine, haskell, 232.6 s → the 97× at 128 cores.
Full pipeline: job 25492, `hpcta_mpi` 1 rank × 1 thread, haskell, 366.9 s = 233.3 s backtests + 133.9 s CSCV.

**Where the time goes** (`fig_breakdown`, haskell, best layout, median of 3):

| Cores | Layout | Backtests | CSCV compute | CSCV comm. | Total | CSCV share |
|---|---|---|---|---|---|---|
| 1 | 1×1 (25492) | 233.3 | 133.9 | – | 366.9 s | 36% |
| 32 | 2×16 | 7.63 | 5.65 | 0.07 | 13.3 s | 43% |
| 64 | 64×1 | 4.24 | 2.10 | 0.70 | 7.04 s | 40% |
| 128 | 1×128, one process | 2.80 | 3.09 | 0 | 5.89 s | 52% |
| 128 | 128×1 | 2.55 | 0.92 | 0.53 | 4.00 s | 36% |
| 128, 2 nodes | 8×16 | 2.24 | 1.17 | 0.17 | 3.58 s | 38% |

- One process with 128 threads does not scale the CSCV (3.09 s, 43× one core); 128 ranks do (0.92 s + 0.53 s
  communication). Full pipeline: 92× on one node, 102× on two.
- **Why 97× and not 128× (backtests).** Total work grows from 236.1 s on one core to 277.6 s summed over
  128 cores (each core 15% slower with the whole socket busy: shared memory bandwidth and clock), and the
  slowest thread finishes 0.25 s after the mean (imbalance 1.11). 0.85 × 0.90 = 0.76 = the measured efficiency.
- **Granularity floor.** The work unit is one rule on all 1,000 assets. The largest takes 0.66 s on one core
  (0.82 s with 128 busy cores), so the backtests can never take less than that, however many workers.

**Model** (`tools/plot_poster.py`, one rank per core):
T(p) = W₁·w(c)/p + τ (never below the largest item m·w(c)) + C₁/p + N·α·log₂p,
with W₁ = 236.1 s, w(128) = 1.176, τ = 0.25 s, m = 0.662 s, C₁ = 133.9 s, N = 404 CSCV collectives
(12,870 splits in batches of 64), α = 0.23 ms per tree stage (0.19–0.29, fitted on the 64/128-rank runs).
It reproduces the measured totals within 3% at 64 and 128 cores (11% at 32, from an older build).

**Prediction** (`fig_strong`, `model_predictions.csv`):

| Cores (128/node) | Backtests | CSCV | Comm. | Total | Speedup | CSCV share |
|---|---|---|---|---|---|---|
| 256 | 1.33 | 0.52 | 0.76 | 2.62 s | 140× | 49% |
| 512 | 0.79 | 0.26 | 0.85 | 1.91 s | 192× | 59% |
| 1024 | 0.78 | 0.13 | 0.95 | 1.86 s | **197× (peak)** | 58% |
| 4096 | 0.78 | 0.03 | 1.14 | 1.95 s | 188× | 60% |

**The speedup of this problem levels off at about 200× near 512–1024 cores (4–8 nodes)**, for two reasons
that can be fixed: the largest work item (one rule on all assets) and the latency of 404 CSCV collectives.
Beyond the plateau the CSCV (mostly its communication) takes about 60% of the time.
Fixes to test: split each rule into asset chunks (removes the 0.78 s floor); fewer, larger CSCV collectives
(batch 64 → 1024 cuts 404 collectives to 28).

**Why the CSCV is now the bottleneck** (the grading feedback: "I would spend more time explaining why CSCV is
now the bottleneck"; this is the centre of the poster):
1. *It is the part the optimizations did not touch.* The O(1)-window kernel made the backtests 130× cheaper; the
   CSCV only got parallelism. On real US stocks (595k strategies, julia, 4×8, job 25570) the backtests take
   1.16 s and the CSCV 3.31 s: **74% of the run**. With the naive kernel it is 36–52% (table above).
2. *Its cost does not depend on the data length.* CSCV work = strategies × splits × S/2 blocks; the splits grow
   as C(S, S/2): 12,870 at S = 16, 184,756 at S = 20 (14×), 2.7M at S = 24 (210×). Backtests grow only with
   strategies × days.
3. *It moves a lot of memory per unit of work.* For every batch of 64 splits, each strategy's 48 block
   statistics are re-read (352 MB for 918k strategies) and a 64 × N matrix of out-of-sample Sharpe ratios is
   written and read back (2 × 470 MB): about 1.3 GB per batch, **≈260 GB per run** for little arithmetic.
   In one process this streams through DRAM: 3.09 s at 128 threads (≈84 GB/s), **43× one core**. Split over 128
   ranks, each rank's share is about 6 MB and stays largely in cache: 0.92 s, **145× one core (superlinear)**.
   The batch-size runs point the same way (32 cores, job 25494): B = 16 / 64 / 256 / 1024 take 5.6 / 6.1 / 6.3 /
   6.6 s, larger batches mean a larger matrix; B = 1 takes 31.6 s (12,870 × 2 collectives).
4. *Then it is synchronisation.* With the memory problem solved by ranks, what remains are 404 global
   reductions (0.5–0.7 s at 64–128 ranks), which grow with log₂ p and no longer shrink with more workers.
   That is why the model puts the CSCV at about 60% of the time beyond 512 cores.
Points 3–4 are inferred from timings (SciTech blocks hardware counters); the January runs test them directly,
and two code changes should cut the traffic: recompute the out-of-sample Sharpe in the counting pass instead
of storing the 64 × N matrix (removes ≈190 of the 260 GB; results stay bit-identical, same summation order), and
count all 64 splits in one parallel region instead of 64.

**Weak scaling** (`fig_weak`, separate from strong): 92.8% (haskell) and 86.5% (julia) at 32 threads; the
64-thread points (138% / 116%) came from the variant-cap bug and are shown crossed out (the cap is now an error).
This covers the backtests only; weak scaling of the full pipeline (with the CSCV) is a January run (Sec. 2).

**What SciTech cannot test.** The predicted plateau (512–1,024 cores) is beyond SciTech's three nodes
(384 cores); that is the case for EuroHPC Benchmark Access (Sec. 3).

## 2. Test on a second machine (January, SciTech, one day)

Falsifiable predictions for **julia** (2× EPYC 9745, Zen 5c; different CPU from haskell), made before the run:
- backtests only, OpenMP, 128 cores: **2.56 s = 96×** its own serial run
- full pipeline, 128 ranks × 1 thread: **4.3 s** (2.56 backtests + 1.09 CSCV + 0.66 communication)
- (if 256 cores are granted) haskell+fortran, 256 ranks: **2.6 s, 140×**

Assumptions: julia's per-core slowdown from 64 to 128 busy cores rises as on haskell (w(128) = 1.21); its CSCV
per-core speed scales like its backtests. Check already in hand: the model gives 7.20 s at 64 cores on julia,
measured 7.37 s.

```bash
# full-pipeline ladders, one rank per core, plus the one-process ladder (about 1 h each incl. the 1-core run)
TAG=ladder128 CONFIGS="1x1 2x1 4x1 8x1 16x1 32x1 64x1 128x1 1x32 1x64 1x128" \
  sbatch --export=ALL -N 1 -w haskell --ntasks=128 --ntasks-per-node=128 --mem-per-cpu=256M --time=02:00:00 \
  slurm/mpi_scaling.sbatch
TAG=ladder128 CONFIGS="1x1 2x1 4x1 8x1 16x1 32x1 64x1 128x1 1x32 1x64 1x128" \
  sbatch --export=ALL -N 1 -w julia --ntasks=128 --ntasks-per-node=128 --mem-per-cpu=256M --time=02:00:00 \
  slurm/mpi_scaling.sbatch
# backtests-only OpenMP ladder on julia (the 96x prediction)
TAG=strong128 THREADS="1 2 4 8 16 32 64 128" SCHEDULES="dynamic,1" SERIAL=1 \
  sbatch --export=ALL -w julia --cpus-per-task=256 --time=02:00:00 slurm/omp_scaling.sbatch
# why the CSCV is the bottleneck: the O(1) kernel (CSCV share), and batch size at 128 cores (memory vs latency)
TAG=ladder128fast KERNEL=fast CONFIGS="1x1 32x1 64x1 128x1 1x128" \
  sbatch --export=ALL -N 1 -w haskell --ntasks=128 --ntasks-per-node=128 --mem-per-cpu=256M --time=01:00:00 \
  slurm/mpi_scaling.sbatch
TAG=batch128 CONFIGS="1x128 128x1" BATCHES="4 16 64 256 1024" \
  sbatch --export=ALL -N 1 -w haskell --ntasks=128 --ntasks-per-node=128 --mem-per-cpu=256M --time=01:00:00 \
  slurm/mpi_scaling.sbatch
# weak scaling of the full pipeline (backtests + CSCV): 8 assets (7,344 strategies) per rank, 1 -> 128 ranks
for p in 1 2 4 8 16 32 64 128; do
  TAG=weak128 ASSETS=$((8 * p)) CONFIGS="${p}x1" \
    sbatch --export=ALL -N 1 -w haskell --ntasks=128 --ntasks-per-node=128 --mem-per-cpu=256M --time=00:20:00 \
    slurm/mpi_scaling.sbatch
done
# CSCV collective latency: Open MPI progresses TCP on a 10 ms event tick by default (found by the Bean Talk group);
# our collectives take ~0.4 ms across nodes, so probably unaffected, but the model's plateau rests on them:
# rerun the 128-rank and 8x16 two-node layouts with a 1 us tick and compare cscv_comm_s with 44928
OMPI_MCA_mpi_event_tick_rate=1 TAG=tick2node64 CONFIGS="128x1 8x16" \
  sbatch --export=ALL -N 2 -w haskell,fortran --ntasks=128 --ntasks-per-node=64 --mem-per-cpu=256M --time=00:30:00 \
  slurm/mpi_scaling.sbatch
OMPI_MCA_mpi_event_tick_rate=1 TAG=tick1node128 CONFIGS="128x1" \
  sbatch --export=ALL -N 1 -w haskell --ntasks=128 --ntasks-per-node=128 --mem-per-cpu=256M --time=00:20:00 \
  slurm/mpi_scaling.sbatch
# only with a 512-CPU limit: 256 ranks over haskell+fortran
TAG=2node128 CONFIGS="256x1 16x16" \
  sbatch --export=ALL -N 2 -w haskell,fortran --ntasks=256 --ntasks-per-node=128 --mem-per-cpu=256M --time=00:30:00 \
  slurm/mpi_scaling.sbatch
```
About 3 node-hours in total (`KERNEL` is a new knob in `slurm/mpi_scaling.sbatch`; the Oct 29 binaries
already accept `--kernel`, as job 25570 used it). Before submitting: `git pull` on the cluster checkout (still at e12fdbd) for
the new `KERNEL` knob; no rebuild (same binaries); check `sinfo` that julia is no longer drained.

## 3. EuroHPC Benchmark Access: resource estimate (MareNostrum 5 GPP, 112 cores/node)

Costs from our measured single-core rates: backtests 2.0·10⁷ bar updates/s (naive kernel), CSCV 8.8·10⁷
strategy-ranks/s. Problems:
- **P0** the current problem (918k strategies, S = 16): tests the predicted plateau at 4–8 nodes.
- **P1** every US stock × every rule on real data: 2,090 × 918 = 1.92M strategies, 6,550 days, S = 24
  (2.7M splits): 5.2·10¹² ranks ≈ 16 core-hours serial, about 11 min on one node.
- **P2** weak scaling: the rule grid grows with the node count (about 10 min per run).
- **P3** the trading question: nested CSCV, which kind of stock (sector, size) a rule works on.

| Experiment | Runs | Node-hours |
|---|---|---|
| E0 port and validate (same results hash as SciTech; 1–112 cores on 1 node) | 10 | 2 |
| E1 P0 strong scaling, 1–16 nodes, 2 layouts, 3 repeats | 30 | 6 |
| E2 P1 strong scaling, 1–64 nodes, 3 repeats | 21 | 18 |
| E3 P2 weak scaling, 1–64 nodes, 3 repeats | 21 | 76 |
| E4 P3 nested CSCV at 4 and 16 nodes | 4 | 2 |
| E5 hardware-counter profiles (not available on SciTech), 1 and 16 nodes | 4 | 9 |
| Contingency (+25%) | | 28 |
| **Total** | **≈90** | **≈140 GPP node-hours** (+ optional 10 ACC node-hours for multi-GPU backtests) |

Scaling challenges to describe in the proposal (required): the work-item floor, CSCV collective latency
(log₂ p per collective × 404), per-core slowdown when a socket is full, and node-to-node variance.

## 4. Draft poster abstract (≤250 words)

**When does cross-validation become the bottleneck? Scaling backtest-overfitting estimation to 128 cores**

Selecting the best of many trading strategies by its backtest is a multiple-testing problem: the winner is
often lucky. Combinatorially symmetric cross-validation (CSCV) estimates the probability of backtest
overfitting (PBO) by re-ranking every strategy on thousands of train/test splits of the history, and its cost
grows combinatorially with the number of splits. We parallelise both phases of the pipeline (backtesting 918
rules on 1,000 assets over 5,040 days, then CSCV over 12,870 splits) with OpenMP, hybrid MPI and CUDA, and
measure them on AMD EPYC 9755/9745 nodes with identical results in every configuration. Backtests reach 97× on
128 cores (76% efficiency); we attribute the loss to a 15% per-core slowdown under a full socket and a 10% load
imbalance. A single process does not scale the CSCV beyond 43×; distributing it over MPI ranks brings the full
pipeline to 92× on one node and 102× on two, where the network adds no measurable cost. A simple model fitted on
these runs reproduces them within 3% and predicts that this problem levels off near 200× at 512–1,024 cores,
limited by the largest work item and by the latency of the CSCV collectives, with CSCV then taking about 60% of
the run time. We test the prediction on a second CPU generation and outline a EuroHPC benchmark of the
larger questions practitioners ask: which rule works on which kind of stock, after correcting for overfitting.

(About 230 words. To update after the January runs: the julia result and whether the prediction held.)
