#!/bin/bash -l
# E3 sensitivity on the real panels: how do the overfitting measures depend on
#   (a) transaction costs (COSTS, bp per unit of turnover), with S = 16 blocks: PBO at the asset and portfolio
#       level, best variant (Sharpe, DSR) and the walk-forward agents;
#   (b) the number of CSCV blocks S (BLOCKS) at 5 bp: PBO, and the cost of the CSCV itself, which grows with
#       the C(S, S/2) splits (S = 20: 184,756 splits over ~595k strategies).
# Datasets are uploaded per job (tools/upload_dataset.sh) and deleted afterwards, as in real_data.sbatch.
#   DATASETS="us_yahoo_sp500hist_top500 crypto10_binance_1h" sbatch --export=ALL -w julia --mem=64G slurm/sensitivity.sbatch
#SBATCH --job-name=sensitivity
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=02:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=4
#SBATCH --cpus-per-task=16
#SBATCH --mem=64G
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source env/scitech/modules.sh
source env/scitech/mpi.sh
source slurm/lib.sh
job_header
make_scratch

DATASETS=${DATASETS:?set DATASETS="<name> ..."} GRID=${GRID:-configs/grids/scaling.toml}
COSTS=${COSTS:-0 5 10 20} BLOCKS=${BLOCKS:-8 12 16 20} KERNEL=${KERNEL:-fast}
python -m hpcta make-grid --grid "$GRID" --out "$SCRATCH/variants.h5"
export OMP_PLACES=cores OMP_PROC_BIND=close
run() { srun --mpi=pmix -n 4 -c 16 --cpu-bind=cores build/scitech/hpcta_mpi --data "$SCRATCH/data.h5" \
  --variants "$SCRATCH/variants.h5" --threads 8 --dist dynamic --cscv-batch 32 --kernel "$KERNEL" "$@"; }

for ds in $DATASETS; do
  OUT="results/sensitivity/${ds}/$(hostname -s)_${SLURM_JOB_ID}"
  mkdir -p "$OUT"
  mv "$SLURM_SUBMIT_DIR/.scratch/data/$ds.h5" "$SCRATCH/data.h5"
  sha256sum "$SCRATCH/data.h5" "$SCRATCH/variants.h5" | tee "$OUT/inputs.sha256"
  for c in $COSTS; do
    run --cost-bps "$c" --blocks 16 --cscv asset --timing-json "$OUT/cost${c}_s16_asset.json" --out "$SCRATCH/r.h5"
    run --cost-bps "$c" --blocks 16 --cscv portfolio --timing-json "$OUT/cost${c}_s16_portfolio.json"
    python -m hpcta summary --results "$SCRATCH/r.h5" --top 5 > "$OUT/cost${c}_top5.txt"
    python -m hpcta agents --results "$SCRATCH/r.h5" --data "$SCRATCH/data.h5" --json "$OUT/cost${c}_agents.json" \
      > "$OUT/cost${c}_agents.txt"
  done
  for S in $BLOCKS; do
    [ "$S" = 16 ] && continue   # S = 16 is the cost-5 run above
    run --cost-bps 5 --blocks "$S" --cscv asset --timing-json "$OUT/cost5_s${S}_asset.json"
    run --cost-bps 5 --blocks "$S" --cscv portfolio --timing-json "$OUT/cost5_s${S}_portfolio.json"
  done
  rm -f "$SCRATCH/data.h5" "$SCRATCH/r.h5"
done
echo "done"
