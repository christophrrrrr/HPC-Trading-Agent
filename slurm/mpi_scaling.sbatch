#!/bin/bash -l
# E2/E3 Phase 3: hybrid MPI x OpenMP sweep + distributed CSCV, on 1 node or across julia + haskell.
# The allocation is always 64 CPUs = 32 cores (QoS cap), as 32 tasks x 2 CPUs; each configuration
# "RxT" runs as one srun step with R ranks of T threads (one core per thread, OMP_PLACES=cores).
# Inputs are generated once on the shared FS and copied to every node's local /tmp.
# Submit from the repository root (after slurm/build.sbatch):
#   sbatch -w julia slurm/mpi_scaling.sbatch                                         # 1-node matrix
#   TAG=2node sbatch -N 2 -w julia,haskell --ntasks-per-node=16 slurm/mpi_scaling.sbatch
# Knobs (env): CONFIGS="1x32 2x16 ..." DISTS="dynamic block cyclic" BATCHES="64" TRANSPORTS="tcp20 ucx"
#              REBALANCES="1 0" (CSCV strategy rebalance on/off) KERNEL=naive|transposed|fast
#              CSCV=asset|portfolio|none REPS=3 ASSETS BARS GRID SEED TAG
#SBATCH --job-name=mpi-scaling
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=04:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=32
#SBATCH --cpus-per-task=2
#SBATCH --mem-per-cpu=1G
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source env/scitech/modules.sh
source slurm/lib.sh
job_header

ASSETS=${ASSETS:-1000} BARS=${BARS:-5040} SEED=${SEED:-42} GRID=${GRID:-configs/grids/scaling.toml}
CONFIGS=${CONFIGS:-"1x1 1x32 2x16 4x8 8x4 16x2 32x1"} DISTS=${DISTS:-dynamic} BATCHES=${BATCHES:-64}
TRANSPORTS=${TRANSPORTS:-tcp20} CSCV=${CSCV:-asset} REPS=${REPS:-3} TAG=${TAG:-1node} REBALANCES=${REBALANCES:-1}
KERNEL=${KERNEL:-naive}  # naive | transposed | fast (O(1) windows); file names get a suffix unless naive
NNODES=${SLURM_JOB_NUM_NODES:-1}
BIN="$HPCTA_ROOT/build/scitech/hpcta_mpi"
OUT="results/scaling/mpi_${TAG}/$(hostname -s)_${SLURM_JOB_ID}"
mkdir -p "$OUT"

# Inputs: generate on the shared FS, copy to node-local /tmp on every node, remove both at exit.
SHARED="$SLURM_SUBMIT_DIR/.scratch/$SLURM_JOB_ID"
LOCAL="/tmp/hpcta_$SLURM_JOB_ID"
mkdir -p "$SHARED"
cleanup() { srun -N "$NNODES" --ntasks-per-node=1 -c 1 rm -rf "$LOCAL" 2>/dev/null || true; rm -rf "$SHARED"; }
trap cleanup EXIT
python -m hpcta gen-synthetic --assets "$ASSETS" --bars "$BARS" --seed "$SEED" --out "$SHARED/data.h5"
python -m hpcta make-grid --grid "$GRID" --out "$SHARED/variants.h5"
sha256sum "$SHARED/data.h5" "$SHARED/variants.h5" | tee "$OUT/inputs.sha256"
srun -N "$NNODES" --ntasks-per-node=1 -c 1 bash -c "mkdir -p $LOCAL && cp $SHARED/*.h5 $LOCAL/ && echo \"\$(hostname -s): \$(grep Cpus_allowed_list /proc/self/status)\""

transport() {  # sets the OpenMPI transport for one step
  unset OMPI_MCA_pml OMPI_MCA_btl OMPI_MCA_btl_tcp_if_include OMPI_MCA_oob_tcp_if_include
  case $1 in
    tcp20) source env/scitech/mpi.sh ;;
    ucx) ;;  # OpenMPI default (pml ucx), for comparison
    *) echo "unknown transport $1"; exit 1 ;;
  esac
}

export OMP_PLACES=cores OMP_PROC_BIND=close
for rep in $(seq 1 "$REPS"); do
  for cfg in $CONFIGS; do
    R=${cfg%x*} T=${cfg#*x}
    [ $((R % NNODES)) -eq 0 ] || { echo "skip $cfg: $R ranks do not split over $NNODES nodes"; continue; }
    for dist in $DISTS; do
      for batch in $BATCHES; do
        for tr in $TRANSPORTS; do
          for rb in $REBALANCES; do
            transport "$tr"
            name="r${R}t${T}_${dist}_b${batch}_${tr}_rb${rb}"
            [ "$KERNEL" = naive ] || name="${name}_${KERNEL}"
            # A failed step (e.g. a transport crash) is logged and skipped, not fatal for the job.
            srun --mpi=pmix -N "$NNODES" -n "$R" --ntasks-per-node=$((R / NNODES)) -c $((2 * T)) --cpu-bind=cores \
              "$BIN" --data "$LOCAL/data.h5" --variants "$LOCAL/variants.h5" --threads "$T" --dist "$dist" \
              --cscv "$CSCV" --cscv-batch "$batch" --cscv-rebalance "$rb" --kernel "$KERNEL" --timing-json "$OUT/${name}_rep${rep}.json" \
              || echo "STEP FAILED: $name rep $rep (exit $?)"
          done
        done
      done
    done
  done
done
transport tcp20
python -m hpcta scaling-summary "$OUT" | tee "$OUT/summary.txt"
echo "done: $OUT"
