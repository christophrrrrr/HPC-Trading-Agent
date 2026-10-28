#!/bin/bash -l
# E1 baseline: NumPy reference engine on one core, fixed reference problem, 3 repetitions.
# Submit from the repository root:  sbatch -w julia slurm/ref_baseline.sbatch
#SBATCH --job-name=ref-baseline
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
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 FLEXIBLAS_NUM_THREADS=1

ASSETS=${ASSETS:-100} BARS=${BARS:-2520} SEED=${SEED:-42} GRID=${GRID:-configs/grids/baseline.toml}
OUT="results/baseline/python_ref/$(hostname -s)_${SLURM_JOB_ID}"
mkdir -p "$OUT"

python -m pytest -q -p no:cacheprovider
python -m hpcta gen-synthetic --assets "$ASSETS" --bars "$BARS" --seed "$SEED" --out "$SCRATCH/data.h5"
python -m hpcta make-grid --grid "$GRID" --out "$SCRATCH/variants.h5"
for rep in 1 2 3; do
  python -m hpcta sweep-ref --data "$SCRATCH/data.h5" --variants "$SCRATCH/variants.h5" \
    --out "$SCRATCH/results.h5" --quiet --timing-json "$OUT/sweep_rep${rep}.json"
done
python -m hpcta cscv --results "$SCRATCH/results.h5" --level portfolio --json "$OUT/cscv_portfolio.json" >/dev/null
python -m hpcta cscv --results "$SCRATCH/results.h5" --level asset --json "$OUT/cscv_asset.json" >/dev/null
python -m hpcta summary --results "$SCRATCH/results.h5" --top 10 | tee "$OUT/top10.txt"
echo "done: $OUT"
