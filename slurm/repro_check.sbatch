#!/bin/bash -l
# One-job reproduction check (ASSIGNMENT G13): regenerate the seeded scaling problem and verify that this
# checkout reproduces our results bit for bit.
#   - order-independent hash over all results (portfolio returns + block statistics) of the naive and
#     the O(1) CPU engines, against the value in our committed runs (results/gpu/synthetic/julia_25556)
#   - the portfolio-level PBO of that sweep (Python CSCV)
# Submit from the repository root after slurm/build.sbatch:
#   sbatch --dependency=afterok:<build job> slurm/repro_check.sbatch
# The job ends with "REPRODUCED" or "MISMATCH" and a non-zero exit code on mismatch.
#SBATCH --job-name=repro-check
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=00:30:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=32G
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source env/scitech/modules.sh
source slurm/lib.sh
job_header
make_scratch

EXPECT_HASH=f6ce32ca6fe1f43e   # results_hash in results/gpu/synthetic/julia_25556/cpu_{naive,fast}_p32.json
EXPECT_PBO=0.3480963480963481  # pbo_portfolio in results/gpu/synthetic/*/agreement_*.json
python -m hpcta gen-synthetic --assets 1000 --bars 5040 --seed 42 --out "$SCRATCH/data.h5"
python -m hpcta make-grid --grid configs/grids/scaling.toml --out "$SCRATCH/variants.h5"
sha256sum "$SCRATCH/data.h5" "$SCRATCH/variants.h5"

export OMP_PLACES=cores OMP_PROC_BIND=close
ok=1
for kernel in naive fast; do
  out=$([ "$kernel" = naive ] && echo "$SCRATCH/results.h5" || echo none)
  build/scitech/hpcta_sweep --data "$SCRATCH/data.h5" --variants "$SCRATCH/variants.h5" --kernel "$kernel" \
    --threads "$SLURM_CPUS_PER_TASK" --out "$out" --timing-json "$SCRATCH/$kernel.json"
  got=$(python -c "import json,sys; print(json.load(open(sys.argv[1]))['results_hash'])" "$SCRATCH/$kernel.json")
  if [ "$got" = "$EXPECT_HASH" ]; then echo "hash $kernel: $got OK"; else echo "hash $kernel: $got != $EXPECT_HASH"; ok=0; fi
done
pbo=$(python -m hpcta cscv --results "$SCRATCH/results.h5" --level portfolio | python -c "import json,sys; print(repr(json.load(sys.stdin)['pbo']))")
if [ "$pbo" = "$EXPECT_PBO" ]; then echo "PBO: $pbo OK"; else echo "PBO: $pbo != $EXPECT_PBO"; ok=0; fi
if [ "$ok" = 1 ]; then echo REPRODUCED; else echo MISMATCH; exit 1; fi
