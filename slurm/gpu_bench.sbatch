#!/bin/bash -l
# Phase 4 (R5): CUDA engine on one GPU vs the CPU reference, incl. host<->device transfer time.
#   1. export the problem bundle (python -m hpcta export-bundle) to the shared FS (bind-mounted in the container)
#   2. compile hpcta_cuda inside the course CUDA container for this node's GPU (cuda-exec nvcc -arch=native)
#   3. run float32 (block sizes 64/128/256) and float64, 3 repetitions each
#   4. import the outputs and compare with the naive CPU reference (decision agreement, PBO)
#   5. the same with the OpenACC port (NVHPC nvc++ -acc)
# Submit from the repository root (after slurm/build.sbatch, which builds the CPU reference):
#   sbatch -p gpu --gres=gpu:1 -w haskell slurm/gpu_bench.sbatch          # RTX 6000 Ada (sm_89)
#   sbatch -p gpu --gres=gpu:1 -w julia   slurm/gpu_bench.sbatch          # RTX PRO 6000 Blackwell (sm_120)
#   DATASET=us_yahoo_sp500hist_top500 sbatch ...                          # an uploaded real panel
#SBATCH --job-name=gpu-bench
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=01:00:00
#SBATCH --nodes=1
#SBATCH --partition=gpu
#SBATCH --gres=gpu:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=48G
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source env/scitech/modules.sh
source slurm/lib.sh
job_header

ASSETS=${ASSETS:-1000} BARS=${BARS:-5040} SEED=${SEED:-42} GRID=${GRID:-configs/grids/scaling.toml} REPS=${REPS:-3}
SH="$SLURM_SUBMIT_DIR/.scratch/$SLURM_JOB_ID"
mkdir -p "$SH"
trap 'rm -rf "$SH"' EXIT
TAG=${DATASET:-synthetic}
OUT="results/gpu/${TAG}/$(hostname -s)_${SLURM_JOB_ID}"
mkdir -p "$OUT"

if [ -n "${DATASET:-}" ]; then
  mv "$SLURM_SUBMIT_DIR/.scratch/data/$DATASET.h5" "$SH/data.h5"
else
  python -m hpcta gen-synthetic --assets "$ASSETS" --bars "$BARS" --seed "$SEED" --out "$SH/data.h5"
fi
python -m hpcta make-grid --grid "$GRID" --out "$SH/variants.h5"
sha256sum "$SH/data.h5" "$SH/variants.h5" | tee "$OUT/inputs.sha256"
python -m hpcta export-bundle --data "$SH/data.h5" --variants "$SH/variants.h5" --out "$SH/bundle"

# CPU reference (naive kernel, all CPUs of this job) for the agreement check.
OMP_PLACES=cores OMP_PROC_BIND=close build/scitech/hpcta_sweep --data "$SH/data.h5" --variants "$SH/variants.h5" \
  --kernel naive --threads "$SLURM_CPUS_PER_TASK" --out "$SH/cpu_naive.h5" --timing-json "$OUT/cpu_naive_p${SLURM_CPUS_PER_TASK}.json"
# The fastest CPU kernel on the same node: the fair CPU-vs-GPU comparison.
OMP_PLACES=cores OMP_PROC_BIND=close build/scitech/hpcta_sweep --data "$SH/data.h5" --variants "$SH/variants.h5" \
  --kernel fast --threads "$SLURM_CPUS_PER_TASK" --out none --timing-json "$OUT/cpu_fast_p${SLURM_CPUS_PER_TASK}.json"

module load hpc-course-cuda/12.8.1
cuda-exec nvidia-smi --query-gpu=name,compute_cap,memory.total,clocks.max.sm,power.limit --format=csv | tee "$OUT/gpu.csv"
cuda-exec nvcc --version | tail -1
cuda-exec nvcc -O3 -std=c++17 --fmad=false -lineinfo -arch=native -Xptxas -v \
  src/engine/cuda/hpcta_cuda.cu -o "$SH/hpcta_cuda" 2>&1 | grep -E "registers|spill|error" | head -8 | tee "$OUT/ptxas.txt"

for prec in float double; do
  for block in $([ "$prec" = float ] && echo "64 128 256" || echo 128); do
    run="$SH/run_${prec}_b${block}"
    mkdir -p "$run"
    cuda-exec "$SH/hpcta_cuda" --bundle "$SH/bundle" --out "$run" --precision "$prec" --block "$block" --reps "$REPS"
    cp "$run/run.json" "$OUT/cuda_${prec}_b${block}.json"
  done
  python -m hpcta import-bundle --bundle "$SH/bundle" --run "$SH/run_${prec}_b128" --variants "$SH/variants.h5" \
    --data "$SH/data.h5" --out "$SH/cuda_${prec}.h5"
  python -m hpcta compare "$SH/cpu_naive.h5" "$SH/cuda_${prec}.h5" --json "$OUT/agreement_${prec}.json"
done

# OpenACC port (NVHPC; in a subshell because the module puts /usr/bin ahead of the EESSI compat layer).
if [ "${OPENACC:-1}" = 1 ]; then
  ( module purge; module load nvhpc/25.7
    nvc++ -O3 -std=c++17 -acc -gpu=ccnative -Mnofma -Minfo=accel src/engine/openacc/hpcta_acc.cpp -o "$SH/hpcta_acc" ) \
    > "$OUT/acc_build.txt" 2>&1 || { echo "OpenACC build failed"; tail -20 "$OUT/acc_build.txt"; }
  if [ -x "$SH/hpcta_acc" ]; then
    for prec in float double; do
      # chunk = variants per launch (threads = chunk x A); the results do not depend on it
      for chunk in ${ACC_CHUNKS:-64 256}; do
        run="$SH/acc_${prec}_c${chunk}"
        mkdir -p "$run"
        ( module purge; module load nvhpc/25.7
          "$SH/hpcta_acc" --bundle "$SH/bundle" --out "$run" --precision "$prec" --chunk "$chunk" --reps "$REPS" ) \
          || echo "OpenACC $prec chunk $chunk failed"
        if [ -f "$run/run.json" ]; then cp "$run/run.json" "$OUT/openacc_${prec}_c${chunk}.json"; fi
      done
      run=$(ls -d "$SH"/acc_${prec}_c* | head -1)
      [ -f "$run/run.json" ] || continue
      python -m hpcta import-bundle --bundle "$SH/bundle" --run "$run" --variants "$SH/variants.h5" \
        --data "$SH/data.h5" --out "$SH/acc_${prec}.h5"
      python -m hpcta compare "$SH/cpu_naive.h5" "$SH/acc_${prec}.h5" --json "$OUT/agreement_openacc_${prec}.json"
    done
  fi
fi
echo "done: $OUT"
