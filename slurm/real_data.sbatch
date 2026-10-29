#!/bin/bash -l
# Sweep + CSCV/PBO on a real dataset, hybrid MPI x OpenMP on one node (32 cores).
# The dataset is built on the PC and uploaded only for the job (tools/upload_dataset.sh puts it in
# ~/hpcta/.scratch/data/); the job copies it to node-local /tmp and deletes the uploaded copy at the end
# (professor: no large datasets kept on the cluster). Results (JSON/CSV/TXT) go to results/real/.
#   DATASET=us_yahoo_top500 GRID=configs/grids/scaling.toml sbatch --export=ALL -w haskell slurm/real_data.sbatch
#SBATCH --job-name=real-data
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=02:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=4
#SBATCH --cpus-per-task=16
#SBATCH --mem=96G
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source env/scitech/modules.sh
source env/scitech/mpi.sh
source slurm/lib.sh
job_header
make_scratch

DATASET=${DATASET:?set DATASET=<name> (file .scratch/data/<name>.h5)} GRID=${GRID:-configs/grids/scaling.toml}
EXEC=${EXEC:-next_open} COST=${COST:-5} BORROW=${BORROW:-25} BLOCKS=${BLOCKS:-16} KEEP=${KEEP:-0}
KERNEL=${KERNEL:-naive}
UPLOADED="$SLURM_SUBMIT_DIR/.scratch/data/$DATASET.h5"
OUT="results/real/${DATASET}/$(hostname -s)_${SLURM_JOB_ID}"
mkdir -p "$OUT"
cp "$UPLOADED" "$SCRATCH/data.h5"
[ "$KEEP" = 1 ] || rm -f "$UPLOADED"
sha256sum "$SCRATCH/data.h5" | tee "$OUT/inputs.sha256"
python -m hpcta make-grid --grid "$GRID" --out "$SCRATCH/variants.h5"
sha256sum "$SCRATCH/variants.h5" >> "$OUT/inputs.sha256"

export OMP_PLACES=cores OMP_PROC_BIND=close
COMMON=(--data "$SCRATCH/data.h5" --variants "$SCRATCH/variants.h5" --threads 8 --dist dynamic
        --exec "$EXEC" --cost-bps "$COST" --borrow-bps "$BORROW" --blocks "$BLOCKS" --cscv-batch 32
        --kernel "$KERNEL")
run() { srun --mpi=pmix -n 4 -c 16 --cpu-bind=cores build/scitech/hpcta_mpi "${COMMON[@]}" "$@"; }

# Asset level (every variant x asset is a candidate strategy) with the results written for the
# Python summary; then portfolio level (every variant's equal-weight portfolio is a candidate).
run --cscv asset --cscv-csv "$OUT/cscv_asset_splits.csv" --timing-json "$OUT/run_asset.json" --out "$SCRATCH/results.h5"
run --cscv portfolio --cscv-csv "$OUT/cscv_portfolio_splits.csv" --timing-json "$OUT/run_portfolio.json"
python -m hpcta summary --results "$SCRATCH/results.h5" --top 20 | tee "$OUT/top20.txt"
python -m hpcta cscv --results "$SCRATCH/results.h5" --level portfolio --json "$OUT/cscv_portfolio_python.json" > /dev/null
python -m hpcta agents --results "$SCRATCH/results.h5" --data "$SCRATCH/data.h5" --json "$OUT/agents.json" | tee "$OUT/agents.txt"
# DSR sensitivity, Reality Check/SPA, PBO bootstrap + no-skill null, asset-level PBO of well-sampled strategies
python -m hpcta robustness --results "$SCRATCH/results.h5" --data "$SCRATCH/data.h5" --asset \
  --json "$OUT/robustness.json" | tee "$OUT/robustness.txt"
echo "done: $OUT"
