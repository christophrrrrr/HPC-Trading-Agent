# Reproducing the results

Every number in the report comes from a Slurm job in `slurm/` whose log (`results/logs/`) and timing JSONs
(`results/...`) are committed. Each JSON records the git SHA, compiler and flags, modules, Slurm variables,
the CPU set and a hash of all results. This file lists the commands. Job IDs are those of our runs.

## 0. Setup

On the SciTech login node (`rust`):

```bash
git clone https://github.com/christophrrrrr/HPC-Trading-Agent.git ~/hpcta && cd ~/hpcta
sbatch slurm/build.sbatch                          # builds on a compute node (EESSI serves per-CPU stacks)
sbatch --dependency=afterok:<build> slurm/tests.sbatch   # C++ golden test + full pytest incl. C++/MPI oracles
sbatch --dependency=afterok:<build> slurm/repro_check.sbatch   # prints REPRODUCED: results hash + PBO bit for bit
# our fresh-clone run: build 25576 (log stayed in the throw-away clone), tests 25577, repro-check 25578 (logs in results/logs/)
```

Verified from a fresh clone on 2026-10-29 (jobs 25576 build, 25577 tests: 19 + 78 passed, 25578
REPRODUCED in 20 s).

`env/scitech/modules.sh` loads the toolchain (EESSI 2023.06: foss/2023b = GCC 13.2 + OpenMPI 4.1.6,
HDF5 1.14.3, CMake, SciPy-bundle, h5py). `env/scitech/mpi.sh` pins OpenMPI to ob1/TCP on the fast subnet
(see the journal, 2026-10-28). Locally (Linux/WSL): `pip install -e ".[dev,plot,data]"`,
`cmake --preset release && cmake --build build/release`, `pytest`. GitHub Actions runs the same on every
push (`.github/workflows/ci.yml`).

Results are copied back to the PC with `tools/sync_results.sh`. Figures are made locally with the scripts
in `tools/`.

## 1. Baselines (E1)

| Result | Command | Our job |
|---|---|---|
| NumPy reference, 1 core | `sbatch -w julia slurm/ref_baseline.sbatch` | 25428 (julia), 25429 (haskell) |
| Serial C++ | `sbatch -w julia slurm/cpp_baseline.sbatch` | 25438, 25439, 25440 |

## 2. OpenMP (E2/E3, Figs. 1 and 5)

The problem is synthetic: `configs/grids/scaling.toml` (918 variants) × 1,000 assets × 5,040 bars, seed 42.
It is generated inside each job; the SHA-256 is in `inputs.sha256`.

```bash
sbatch -w julia   slurm/omp_scaling.sbatch          # strong scaling, static vs dynamic,1: 25449
sbatch -w haskell slurm/omp_scaling.sbatch          # 25450
TAG=schedules THREADS=32 SERIAL=0 SCHEDULES="static static,1 static,4 static,16 dynamic,1 dynamic,4 dynamic,16 dynamic,64 guided,1 guided,4" \
  sbatch --export=ALL -w julia slurm/omp_scaling.sbatch        # 25448 (haskell: 25451)
TAG=weak WEAK=28 THREADS="1 2 4 8 16 32" SCHEDULES=dynamic,1 \
  sbatch --export=ALL -w julia slurm/omp_scaling.sbatch        # 25452 (haskell: 25453)
# figures
python tools/plot_scaling.py --strong results/scaling/omp_strong/julia_25449 results/scaling/omp_strong/haskell_25450 \
  --schedules results/scaling/omp_schedules/julia_25448 results/scaling/omp_schedules/haskell_25451 \
  --weak results/scaling/omp_weak/julia_25452 results/scaling/omp_weak/haskell_25453 --out docs/figures
```

Note: the 64-thread point of the weak-scaling jobs is invalid (the grid has only 918 variants). It is
excluded by `scaling-summary`; see the journal.

## 3. MPI and distributed CSCV (Fig. 2)

```bash
sbatch -w julia slurm/mpi_scaling.sbatch                                    # 1-node matrix: 25491 (haskell 25492)
TAG=1node_rb CONFIGS="32x1 16x2 8x4 4x8 2x16 1x32" REBALANCES="0 1" \
  sbatch --export=ALL -w haskell slurm/mpi_scaling.sbatch                   # rebalance on/off: 25499 (julia 25500)
TAG=2node CONFIGS="2x16 4x8 8x4 32x1" DISTS="dynamic block cyclic" \
  sbatch --export=ALL -N 2 -w julia,haskell --ntasks-per-node=16 slurm/mpi_scaling.sbatch   # 25501
TAG=2node_ucx CONFIGS="2x16 4x8 8x4" DISTS="dynamic block cyclic" TRANSPORTS=ucx \
  sbatch --export=ALL -N 2 -w julia,haskell --ntasks-per-node=16 slurm/mpi_scaling.sbatch   # 25502
TAG=cscv_batch CONFIGS="4x8" BATCHES="1 4 16 64 256 1024" TRANSPORTS="tcp20 ucx" \
  sbatch --export=ALL -N 2 -w julia,haskell --ntasks-per-node=16 slurm/mpi_scaling.sbatch   # 25494 (1 node: 25495)
sbatch slurm/mpi_probe.sbatch                                               # OSU latency/bandwidth: 25485
python tools/plot_mpi.py --hybrid results/scaling/mpi_1node_rb/julia_25500 results/scaling/mpi_1node_rb/haskell_25499 \
  --twonode results/scaling/mpi_2node/haskell_25501 results/scaling/mpi_2node_ucx/haskell_25502 \
  --batch results/scaling/mpi_cscv_batch/haskell_25494 results/scaling/mpi_cscv_batch/julia_25495 --out docs/figures
```

## 3b. 64 cores and two nodes with 32+32 (Fig. A8)

Run on 16 Nov 2026 under a temporary 128-CPU limit for hpca38 (64 physical cores; granted for one day by
the cluster admin). Same binaries, inputs and settings as Secs. 2 and 3.

```bash
TAG=2node32 CONFIGS="2x32 4x16 8x8 64x1" DISTS="dynamic block" \
  sbatch --export=ALL -N 2 -w julia,haskell --ntasks=64 --ntasks-per-node=32 --time=01:00:00 slurm/mpi_scaling.sbatch   # 30901
TAG=1node64 CONFIGS="1x64 2x32 4x16 64x1" \
  sbatch --export=ALL -N 1 -w julia --ntasks=64 --ntasks-per-node=64 --time=01:00:00 slurm/mpi_scaling.sbatch           # 30902
TAG=1node64 CONFIGS="1x64 2x32 4x16 64x1" \
  sbatch --export=ALL -N 1 -w haskell --ntasks=64 --ntasks-per-node=64 --mem-per-cpu=384M --time=01:00:00 \
  slurm/mpi_scaling.sbatch                                                  # 30922 (384M: haskell had 102 GB free)
TAG=strong64 THREADS="1 2 4 8 16 32 64 128" SCHEDULES="dynamic,1" SERIAL=1 \
  sbatch --export=ALL -w julia --cpus-per-task=128 --time=02:00:00 slurm/omp_scaling.sbatch                             # 30904
python tools/plot_node64.py --strong64 results/scaling/omp_strong64/julia_30904 \
  --one32 results/scaling/mpi_1node_rb/julia_25500 results/scaling/mpi_1node_rb/haskell_25499 \
  --two16 results/scaling/mpi_2node/haskell_25501 \
  --one64 results/scaling/mpi_1node64/julia_30902 results/scaling/mpi_1node64/haskell_30922 \
  --two32 results/scaling/mpi_2node32/haskell_30901 --out docs/figures
```

## 3c. 128 cores and two nodes with 64+64 (Fig. A8)

Run on 11 Dec 2026 under a temporary 256-CPU limit for hpca38 (128 physical cores; granted for one day by
the cluster admin). Same binaries (Oct 29), inputs and settings as Secs. 2, 3 and 3b. julia was busy, so the
one-node runs used haskell. The first two-node job (44902, julia+haskell) timed out because julia's tasks
never launched (julia was drained); it was rerun on haskell+fortran (same CPU as haskell, fast subnet).

```bash
TAG=1node128 CONFIGS="1x128 2x64 4x32 128x1" \
  sbatch --export=ALL -N 1 -w haskell --ntasks=128 --ntasks-per-node=128 --mem-per-cpu=256M --time=01:00:00 \
  slurm/mpi_scaling.sbatch                                                  # 44903
TAG=strong128 THREADS="1 2 4 8 16 32 64 128 256" SCHEDULES="dynamic,1" SERIAL=1 \
  sbatch --export=ALL -w haskell --cpus-per-task=256 --time=02:00:00 slurm/omp_scaling.sbatch                           # 44904
TAG=2node64 CONFIGS="2x64 4x32 8x16 128x1" DISTS="dynamic block" \
  sbatch --export=ALL -N 2 -w haskell,fortran --ntasks=128 --ntasks-per-node=64 --mem-per-cpu=256M --time=00:30:00 \
  slurm/mpi_scaling.sbatch                                                  # 44928
python tools/plot_node128.py \
  --strong results/scaling/omp_strong64/julia_30904 results/scaling/omp_strong128/haskell_44904 \
  --one32 results/scaling/mpi_1node_rb/julia_25500 results/scaling/mpi_1node_rb/haskell_25499 \
  --two16 results/scaling/mpi_2node/haskell_25501 \
  --one64 results/scaling/mpi_1node64/julia_30902 results/scaling/mpi_1node64/haskell_30922 \
  --two32 results/scaling/mpi_2node32/haskell_30901 \
  --one128 results/scaling/mpi_1node128/haskell_44903 \
  --two64 results/scaling/mpi_2node64/fortran_44928 --out docs/figures
```

Fig. A8 in the report is `node128.pdf`; `node64.pdf` (Sec. 3b) is kept for the progress presentation.

## 4. Optimizations and bottleneck (Figs. 4 and 5, Table 3)

```bash
sbatch -w julia slurm/kernel_bench.sbatch           # STREAM + naive/transposed/fast kernels: 25517
python tools/plot_optimizations.py --kernels results/optimization/kernels/julia_25517 --out docs/figures
sbatch -w julia slurm/cachegrind.sbatch             # simulated caches per kernel (AVX2 stack): 25712; LL=33554432,16,64 / 2097152,16,64: 25715, 25716
TAG=noise THREADS=32 SCHEDULES=dynamic,1 SERIAL=1 REPS=3 \
  sbatch --export=ALL --array=1-5%1 -w julia --time=01:00:00 slurm/omp_scaling.sbatch   # run-to-run noise: 25692, 25696, 25697 (tasks 4-5 cancelled)
python tools/plot_extra.py --only time_breakdown    # time breakdown (Fig. 4 bottom; uses 25500 and 25570)
```

CSCV sufficient statistics vs brute force (Python): the snippet in the journal entry of 2026-10-29.
Its output is in `results/optimization/cscv_stats/`.

## 5. Real data (Sec. 9)

Raw and processed market data stay on the PC (`data/`, git-ignored). Only manifests are committed
(`data/manifests/`, with SHA-256 of each panel). The report uses the **survivorship-free** panels
(`us_eodhd_pit_top500`, `crypto_top10_pit_binance_1h`: point-in-time top-N by trailing dollar volume
over all listed *and* delisted names); the earlier survivors-only panels (`us_yahoo_sp500hist_top500`,
`crypto10_binance_1h`) are kept for the survivorship comparison (last row of Table 5).

```bash
# on the PC: survivorship-free panels
export EODHD_API_TOKEN=...   # paid "EOD Historical Data - All World" plan (delisted US stocks); ~25 min, 21,846 calls
python -m hpcta data-fetch --source eodhd --raw data/raw/eodhd_us --candidates eodhd-us --exchanges NYSE,NASDAQ --start 1999-06-01
python -m hpcta data-build --raw data/raw/eodhd_us --kind equity --top 500 --start 2000-01-01 --end 2026-10-01 \
  --name us_eodhd_pit_top500 --out data/processed/us_eodhd_pit_top500.h5 --report data/manifests/us_eodhd_pit_top500.json
python tools/binance_symbols.py --out data/manifests/binance_usdt_spot_symbols.txt        # all 757 USDT pairs incl. delisted
python -m hpcta data-fetch --source binance --raw data/raw/binance_1d_all --interval 1d --start 2017-08 \
  --symbols @data/manifests/binance_usdt_spot_symbols.txt
python -m hpcta crypto-candidates --raw data/raw/binance_1d_all --top 10 --since 2018-01-01 --out data/manifests/crypto_top10_candidates.txt
python -m hpcta crypto-candidates --raw data/raw/binance_1d_all --top 20 --since 2023-01-01 --out data/manifests/crypto_top20_since2023_candidates.txt
sort -u data/manifests/crypto_top10_candidates.txt data/manifests/crypto_top20_since2023_candidates.txt > data/manifests/crypto_hourly_candidates.txt
python -m hpcta data-fetch --source binance --raw data/raw/binance_1h_pit --interval 1h --start 2018-01 \
  --symbols @data/manifests/crypto_hourly_candidates.txt
python -m hpcta data-build --raw data/raw/binance_1h_pit --kind crypto --top 10 --lookback 720 --min-obs 360 --start 2018-01-01 \
  --end 2026-10-01 --name crypto_top10_pit_binance_1h --out data/processed/crypto_top10_pit_binance_1h.h5 \
  --report data/manifests/crypto_top10_pit_binance_1h.json
# the survivors-only panels (comparison row)
python -m hpcta data-fetch --source yahoo --raw data/raw/yahoo --candidates sp500-history --start 2000-01-01
python -m hpcta data-build --raw data/raw/yahoo --kind equity --top 500 --clip-to-sp500 --survivorship-biased \
  --name us_yahoo_sp500hist_top500 --out data/processed/us_yahoo_sp500hist_top500.h5 \
  --report data/manifests/us_yahoo_sp500hist_top500.json
python -m hpcta data-fetch --source binance --raw data/raw/binance_1h --interval 1h --start 2018-01 \
  --symbols BTCUSDT,ETHUSDT,BNBUSDT,SOLUSDT,XRPUSDT,ADAUSDT,DOGEUSDT,LTCUSDT,LINKUSDT,AVAXUSDT
python -m hpcta data-build --raw data/raw/binance_1h --kind crypto --top 0 --start 2018-01-01 \
  --name crypto10_binance_1h --out data/processed/crypto10_binance_1h.h5 --report data/manifests/crypto10_binance_1h.json
for d in us_eodhd_pit_top500 crypto_top10_pit_binance_1h us_yahoo_sp500hist_top500 crypto10_binance_1h; do
  tools/upload_dataset.sh data/processed/$d.h5; done       # KEEP=1 jobs leave the upload in place, others delete it
# on the cluster
# sweep, CSCV (asset + portfolio), agents with bootstrap tests, robustness (Table 5): 25819 (stocks) / 25776 (crypto)
DATASET=us_eodhd_pit_top500 KERNEL=fast KEEP=1 sbatch --export=ALL -w julia --mem=96G slurm/real_data.sbatch
DATASET=crypto_top10_pit_binance_1h KERNEL=fast KEEP=1 sbatch --export=ALL -w julia --mem=64G slurm/real_data.sbatch
# survivors-only panels (Table 5, last row): 25694 / 25695 (earlier runs: 25523/25524, 25558/25559, 25570/25571)
DATASET=us_yahoo_sp500hist_top500 KERNEL=fast KEEP=1 sbatch --export=ALL -w julia --mem=64G slurm/real_data.sbatch
DATASET=crypto10_binance_1h KERNEL=fast KEEP=1 sbatch --export=ALL -w julia --mem=64G slurm/real_data.sbatch
# costs 0-20 bp and CSCV blocks S = 8-20 (Fig. A2); deletes the uploaded datasets: 25820 (stocks), 25821 (crypto); survivors-only: 25707
DATASETS="us_eodhd_pit_top500" sbatch --export=ALL -w julia --mem=96G slurm/sensitivity.sbatch
DATASETS="crypto_top10_pit_binance_1h" sbatch --export=ALL -w julia --mem=64G slurm/sensitivity.sbatch
DATASET=... KERNELS="naive fast" REPS=1 STREAM=0 sbatch --export=ALL -w julia slurm/kernel_bench.sbatch       # agreement: 25525, 25526
# figures and the survivorship check (on the PC)
python tools/plot_agents.py --stocks results/real/us_eodhd_pit_top500/julia_25819/agents.json \
  --crypto results/real/crypto_top10_pit_binance_1h/julia_25776/agents.json --out docs/figures     # Fig. A3
python tools/plot_extra.py --only agents_significance cscv_diagnostics universe_coverage          # Figs. A4, A5, A6
python tools/plot_sensitivity.py --job 25820 25821 --out docs/figures                              # Fig. A2
python tools/survivorship_check.py --data data/processed/us_eodhd_pit_top500.h5 \
  --json results/real/us_eodhd_pit_top500/survivorship.json --fig docs/figures/survivorship       # Fig. A6 right
python tools/build_dashboard.py                                                                    # docs/dashboard/index.html
```

The robustness command can also run on its own on a results file:
`python -m hpcta robustness --results results.h5 --data data.h5 --asset --json robustness.json`.

Yahoo data changes over time (late corrections, delistings), so a re-download can differ slightly. The
committed manifest records what we used.

### Conditional selection, first pass (Fig. A7, EuroHPC plan item (e))

Runs on a PC from the processed panels (NumPy reference engine, about 10 minutes for the stock panel on
8 cores); the per-family monthly returns are cached in `data/processed/<name>_group_monthly_scaling.npz`.

```bash
python tools/conditional_selection.py --dataset us_eodhd_pit_top500 --threads 8
python tools/conditional_selection.py --dataset crypto_top10_pit_binance_1h --threads 8 --min-assets 3
# -> results/conditional/<dataset>/conditional.{json,txt}, docs/figures/conditional_<dataset>.{pdf,png}
```

## 6. GPU (CUDA, OpenACC)

```bash
sbatch -p gpu --gres=gpu:1 -w julia slurm/gpu_bench.sbatch     # RTX PRO 6000 Blackwell: 25556 (Table 2)
sbatch -p gpu --gres=gpu:1 -w haskell slurm/gpu_bench.sbatch   # RTX 6000 Ada: 25537 (OpenACC before the mapping fix), 25557
# both build the CUDA and OpenACC engines inside their toolchains and compare with the CPU reference
sbatch -p gpu --gres=gpu:1 -w julia slurm/gpu_profile.sbatch   # problem sizes (Fig. 3) + Nsight Compute attempt: 25573
sbatch -p gpu --gres=gpu:1 -w haskell slurm/gpu_nsys.sbatch    # Nsight Systems timeline: 25688
python tools/plot_extra.py --only gpu_comparison gpu_sizes     # Figs. A1 and 3
```

Nsight Compute stops with `ERR_NVGPUCTRPERM` on SciTech (GPU counters are restricted to administrators).
