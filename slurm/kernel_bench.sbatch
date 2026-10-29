#!/bin/bash -l
# Phase 4 (E4): before/after of the kernel optimizations on the scaling problem, plus the STREAM
# bandwidth ceiling for the roofline. One node, 32 cores.
#   1. STREAM triad at 1..32 threads (memory-bandwidth ceiling)
#   2. kernels naive -> transposed (layout) -> fast (O(1) windows), serial engine and 32 OpenMP threads,
#      repetitions interleaved; per-variant times (rep 1) for per-family speedups
#   3. agreement of the fast kernel with the naive reference (python -m hpcta compare)
# Submit from the repository root (after slurm/build.sbatch):  sbatch -w julia slurm/kernel_bench.sbatch
# Real panel:  DATASET=us_yahoo_sp500hist_top500 KERNELS="naive fast" REPS=1 STREAM=0 sbatch --export=ALL ...
#SBATCH --job-name=kernel-bench
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=03:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=64
#SBATCH --mem=48G
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source env/scitech/modules.sh
source slurm/lib.sh
job_header
make_scratch

ASSETS=${ASSETS:-1000} BARS=${BARS:-5040} SEED=${SEED:-42} GRID=${GRID:-configs/grids/scaling.toml}
KERNELS=${KERNELS:-"naive transposed fast"} REPS=${REPS:-3} THREADS=${THREADS:-32}
BIN=build/scitech/hpcta_sweep
OUT="results/optimization/kernels/$(hostname -s)_${SLURM_JOB_ID}"
mkdir -p "$OUT"
grep Cpus_allowed_list /proc/self/status | tee "$OUT/cpuset.txt"

export OMP_PLACES=cores OMP_PROC_BIND=close
[ "${STREAM:-1}" = 1 ] && for p in 1 2 4 8 16 32; do
  OMP_NUM_THREADS=$p build/scitech/hpcta_stream 100000000 10 | tee -a "$OUT/stream.jsonl"
done

if [ -n "${DATASET:-}" ]; then  # a real panel uploaded with tools/upload_dataset.sh (deleted after use)
  cp "$SLURM_SUBMIT_DIR/.scratch/data/$DATASET.h5" "$SCRATCH/data.h5"
  rm -f "$SLURM_SUBMIT_DIR/.scratch/data/$DATASET.h5"
  OUT="results/optimization/kernels_${DATASET}/$(hostname -s)_${SLURM_JOB_ID}"
  mkdir -p "$OUT"
else
  python -m hpcta gen-synthetic --assets "$ASSETS" --bars "$BARS" --seed "$SEED" --out "$SCRATCH/data.h5"
fi
python -m hpcta make-grid --grid "$GRID" --out "$SCRATCH/variants.h5"
sha256sum "$SCRATCH/data.h5" "$SCRATCH/variants.h5" | tee "$OUT/inputs.sha256"
COMMON=(--data "$SCRATCH/data.h5" --variants "$SCRATCH/variants.h5" --out none)

for rep in $(seq 1 "$REPS"); do
  for k in $KERNELS; do
    extra=(); [ "$rep" = 1 ] && extra=(--variant-times "$OUT/${k}_serial_variants.csv")
    "$BIN" "${COMMON[@]}" --kernel "$k" --engine serial --timing-json "$OUT/${k}_serial_rep${rep}.json" "${extra[@]}"
    "$BIN" "${COMMON[@]}" --kernel "$k" --engine omp --threads "$THREADS" --schedule dynamic,1 \
      --timing-json "$OUT/${k}_p${THREADS}_rep${rep}.json"
  done
done

# Agreement of the fast kernel with the reference (results written to node-local scratch).
"$BIN" --data "$SCRATCH/data.h5" --variants "$SCRATCH/variants.h5" --kernel naive --threads "$THREADS" --out "$SCRATCH/naive.h5"
"$BIN" --data "$SCRATCH/data.h5" --variants "$SCRATCH/variants.h5" --kernel fast --threads "$THREADS" --out "$SCRATCH/fast.h5"
python -m hpcta compare "$SCRATCH/naive.h5" "$SCRATCH/fast.h5" --json "$OUT/fast_vs_naive.json"

python -m hpcta scaling-summary "$OUT" | tee "$OUT/summary.txt"
echo "done: $OUT"
