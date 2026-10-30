#!/bin/bash -l
# Phase 4 (P1-P3 for the GPU): why the GPU sweep is as fast as it is, and when the GPU pays off.
#   1. Nsight Compute (ncu) on the CUDA kernel (float32, float64) and on the OpenACC kernels: speed of
#      light (compute vs memory), roofline, occupancy, warp stall reasons, cache hit rates
#   2. problem-size sweep: the O(1) CPU kernel on all CPUs of the job vs CUDA float32 (kernel + transfers)
#      for A = 10 ... 3000 assets at T = 5040, plus the crypto shape (A = 10, T = 76646)
# Submit from the repository root (after slurm/build.sbatch):
#   sbatch -p gpu --gres=gpu:1 -w julia slurm/gpu_profile.sbatch
#   PROFILE=0 / SIZES=0 skip a part
#SBATCH --job-name=gpu-profile
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=01:00:00
#SBATCH --nodes=1
#SBATCH --partition=gpu
#SBATCH --gres=gpu:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=64G
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source env/scitech/modules.sh
source slurm/lib.sh
job_header

GRID=${GRID:-configs/grids/scaling.toml} SEED=${SEED:-42} REPS=${REPS:-3}
SH="$SLURM_SUBMIT_DIR/.scratch/$SLURM_JOB_ID"
mkdir -p "$SH"
trap 'rm -rf "$SH"' EXIT
OUT="results/gpu/profile/$(hostname -s)_${SLURM_JOB_ID}"
mkdir -p "$OUT"
python -m hpcta make-grid --grid "$GRID" --out "$SH/variants.h5"

module load hpc-course-cuda/12.8.1
cuda-exec nvidia-smi --query-gpu=name,compute_cap,memory.total,clocks.max.sm,power.limit --format=csv | tee "$OUT/gpu.csv"
cuda-exec nvcc -O3 -std=c++17 --fmad=false -lineinfo -arch=native src/engine/cuda/hpcta_cuda.cu -o "$SH/hpcta_cuda"

bundle() {  # bundle <assets> <bars> -> $SH/b_<A>_<T>
  local A=$1 T=$2 d="$SH/b_$1_$2"
  [ -d "$d" ] && return
  python -m hpcta gen-synthetic --assets "$A" --bars "$T" --seed "$SEED" --out "$SH/data_${A}_${T}.h5" > /dev/null
  python -m hpcta export-bundle --data "$SH/data_${A}_${T}.h5" --variants "$SH/variants.h5" --out "$d" > /dev/null
}

if [ "${PROFILE:-1}" = 1 ]; then
  bundle 1000 5040
  B="$SH/b_1000_5040"
  for prec in float double; do
    mkdir -p "$SH/prof_$prec"
    # one launch, full metric set (the kernel is replayed once per counter pass)
    cuda-exec ncu --set full --launch-count 1 -k regex:sweep_kernel -f -o "$SH/cuda_$prec" \
      "$SH/hpcta_cuda" --bundle "$B" --out "$SH/prof_$prec" --precision "$prec" --block 128 --reps 1 \
      > "$OUT/ncu_cuda_${prec}_log.txt" 2>&1 || { echo "ncu cuda $prec failed"; tail -5 "$OUT/ncu_cuda_${prec}_log.txt"; }
    if [ -f "$SH/cuda_$prec.ncu-rep" ]; then
      cuda-exec ncu --import "$SH/cuda_$prec.ncu-rep" --page details --csv > "$OUT/ncu_cuda_${prec}_details.csv"
      cuda-exec ncu --import "$SH/cuda_$prec.ncu-rep" --page details --print-details all > "$OUT/ncu_cuda_${prec}_details.txt" || true
      cp "$SH/cuda_$prec.ncu-rep" "$OUT/"
    fi
  done
  # OpenACC: the compute kernel and the reduction kernel of the first chunk
  ( module purge; module load nvhpc/25.7
    nvc++ -O3 -std=c++17 -acc -gpu=ccnative -Mnofma src/engine/openacc/hpcta_acc.cpp -o "$SH/hpcta_acc"
    mkdir -p "$SH/prof_acc"
    ncu --set full --launch-count 2 -f -o "$SH/acc_float" \
      "$SH/hpcta_acc" --bundle "$B" --out "$SH/prof_acc" --precision float --chunk 256 --reps 1
    ncu --import "$SH/acc_float.ncu-rep" --page details --csv > "$OUT/ncu_acc_float_details.csv"
    cp "$SH/acc_float.ncu-rep" "$OUT/" ) > "$OUT/ncu_acc_log.txt" 2>&1 || { echo "ncu openacc failed"; tail -5 "$OUT/ncu_acc_log.txt"; }
fi

if [ "${SIZES:-1}" = 1 ]; then
  echo "assets,bars,variants,cpu_threads,cpu_s,gpu_kernel_s,gpu_transfer_s,gpu_total_s" > "$OUT/sizes.csv"
  for shape in ${SHAPES:-10x5040 30x5040 100x5040 300x5040 1000x5040 3000x5040 10x76646}; do
    A=${shape%x*} T=${shape#*x}
    bundle "$A" "$T"
    OMP_PLACES=cores OMP_PROC_BIND=close build/scitech/hpcta_sweep --data "$SH/data_${A}_${T}.h5" \
      --variants "$SH/variants.h5" --kernel fast --threads "$SLURM_CPUS_PER_TASK" --out none \
      --timing-json "$SH/cpu_${A}_${T}.json" > /dev/null
    mkdir -p "$SH/run_${A}_${T}"
    cuda-exec "$SH/hpcta_cuda" --bundle "$SH/b_${A}_${T}" --out "$SH/run_${A}_${T}" --precision float --block 128 \
      --reps "$REPS" > /dev/null
    cp "$SH/cpu_${A}_${T}.json" "$OUT/cpu_${A}_${T}.json"
    cp "$SH/run_${A}_${T}/run.json" "$OUT/cuda_${A}_${T}.json"
    python - "$SH/cpu_${A}_${T}.json" "$SH/run_${A}_${T}/run.json" "$A" "$T" "$SLURM_CPUS_PER_TASK" >> "$OUT/sizes.csv" <<'EOF'
import json, statistics, sys
cpu, gpu = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
reps = gpu["gpu"]["reps"]
k = statistics.median(r["kernel_s"] for r in reps)
x = statistics.median(r["h2d_s"] + r["d2h_s"] for r in reps)
print(f"{sys.argv[3]},{sys.argv[4]},{gpu['V']},{sys.argv[5]},{cpu['timings']['compute_s']:.6f},{k:.6f},{x:.6f},{k + x:.6f}")
EOF
    tail -1 "$OUT/sizes.csv"
  done
fi
echo "done: $OUT"
