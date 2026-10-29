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

## 2. OpenMP (E2/E3, Figs. 1 and 4)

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

## 4. Optimizations and bottleneck (Figs. 3 and 4, Table 2)

```bash
sbatch -w julia slurm/kernel_bench.sbatch           # STREAM + naive/transposed/fast kernels: 25517
python tools/plot_optimizations.py --kernels results/optimization/kernels/julia_25517 --out docs/figures
```

CSCV sufficient statistics vs brute force (Python): the snippet in the journal entry of 2026-10-29.
Its output is in `results/optimization/cscv_stats/`.

## 5. Real data (Sec. 9)

Raw and processed market data stay on the PC (`data/`, git-ignored). Only manifests are committed
(`data/manifests/`, with SHA-256 of each panel).

```bash
# on the PC
python -m hpcta data-fetch --source yahoo --raw data/raw/yahoo --candidates sp500-history --start 2000-01-01
python -m hpcta data-build --raw data/raw/yahoo --kind equity --top 500 --clip-to-sp500 --survivorship-biased \
  --name us_yahoo_sp500hist_top500 --out data/processed/us_yahoo_sp500hist_top500.h5 \
  --report data/manifests/us_yahoo_sp500hist_top500.json
python -m hpcta data-fetch --source binance --raw data/raw/binance_1h --interval 1h --start 2018-01 \
  --symbols BTCUSDT,ETHUSDT,BNBUSDT,SOLUSDT,XRPUSDT,ADAUSDT,DOGEUSDT,LTCUSDT,LINKUSDT,AVAXUSDT
python -m hpcta data-build --raw data/raw/binance_1h --kind crypto --top 0 --start 2018-01-01 \
  --name crypto10_binance_1h --out data/processed/crypto10_binance_1h.h5 --report data/manifests/crypto10_binance_1h.json
tools/upload_dataset.sh data/processed/us_yahoo_sp500hist_top500.h5      # the job deletes it afterwards
# on the cluster
DATASET=us_yahoo_sp500hist_top500 KERNEL=fast sbatch --export=ALL -w julia --mem=64G slurm/real_data.sbatch   # 25523; agents + buy-and-hold: 25558
DATASET=crypto10_binance_1h KERNEL=fast sbatch --export=ALL -w julia --mem=64G slurm/real_data.sbatch         # 25524; agents + buy-and-hold: 25559
DATASET=... KERNELS="naive fast" REPS=1 STREAM=0 sbatch --export=ALL -w julia slurm/kernel_bench.sbatch       # agreement: 25525, 25526
```

Yahoo data changes over time (late corrections, delistings), so a re-download can differ slightly. The
committed manifest records what we used.

## 6. GPU (CUDA, OpenACC)

```bash
sbatch -p gpu --gres=gpu:1 -w julia slurm/gpu_bench.sbatch     # RTX PRO 6000 Blackwell: 25556 (Table 2)
sbatch -p gpu --gres=gpu:1 -w haskell slurm/gpu_bench.sbatch   # RTX 6000 Ada: 25537 (OpenACC before the mapping fix), 25557
# both build the CUDA and OpenACC engines inside their toolchains and compare with the CPU reference
```
