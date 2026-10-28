#!/bin/bash -l
# E1 baseline: serial C++ engine (naive O(L) kernels) on one core, same reference problem as
# ref_baseline.sbatch, so the NumPy -> C++ step is a like-for-like comparison.
# Submit from the repository root (after slurm/build.sbatch):
#   sbatch -w julia slurm/cpp_baseline.sbatch
#   ASSETS=500 BARS=5040 sbatch --export=ALL -w julia slurm/cpp_baseline.sbatch   # other sizes
#SBATCH --job-name=cpp-baseline
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=01:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source env/scitech/modules.sh
source slurm/lib.sh
job_header
make_scratch
export OMP_NUM_THREADS=1

ASSETS=${ASSETS:-100} BARS=${BARS:-2520} SEED=${SEED:-42} GRID=${GRID:-configs/grids/baseline.toml} REPS=${REPS:-3}
BIN=build/scitech/hpcta_sweep
OUT="results/baseline/cpp_serial/$(hostname -s)_${SLURM_JOB_ID}_A${ASSETS}_T${BARS}"
mkdir -p "$OUT"

python -m hpcta gen-synthetic --assets "$ASSETS" --bars "$BARS" --seed "$SEED" --out "$SCRATCH/data.h5"
python -m hpcta make-grid --grid "$GRID" --out "$SCRATCH/variants.h5"
sha256sum "$SCRATCH/data.h5" "$SCRATCH/variants.h5" | tee "$OUT/inputs.sha256"
for rep in $(seq 1 "$REPS"); do
  "$BIN" --data "$SCRATCH/data.h5" --variants "$SCRATCH/variants.h5" --out "$SCRATCH/results.h5" \
    --engine serial --timing-json "$OUT/sweep_rep${rep}.json"
done
python -m hpcta cscv --results "$SCRATCH/results.h5" --level portfolio --json "$OUT/cscv_portfolio.json" >/dev/null
python -m hpcta summary --results "$SCRATCH/results.h5" --top 10 | tee "$OUT/top10.txt"
echo "done: $OUT"
