#!/bin/bash -l
# GPU timeline profile with Nsight Systems. Nsight Compute needs the GPU performance counters, which
# SciTech restricts to admins (ERR_NVGPUCTRPERM, job 25573); nsys traces CUDA/OpenACC API calls,
# kernels and copies without them.
#   1. CUDA kernel (float32, float64) and OpenACC (float32): kernel vs copy time, launch overhead
#   2. the driver setting that blocks Nsight Compute (RmProfilingAdminOnly)
# Submit from the repository root (after slurm/build.sbatch):
#   sbatch -p gpu --gres=gpu:1 -w haskell slurm/gpu_nsys.sbatch
#SBATCH --job-name=gpu-nsys
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=00:30:00
#SBATCH --nodes=1
#SBATCH --partition=gpu
#SBATCH --gres=gpu:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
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
grep -i profiling /proc/driver/nvidia/params > "$OUT/driver_profiling_params.txt" || true
cat "$OUT/driver_profiling_params.txt"

python -m hpcta make-grid --grid "$GRID" --out "$SH/variants.h5"
python -m hpcta gen-synthetic --assets 1000 --bars 5040 --seed "$SEED" --out "$SH/data.h5" > /dev/null
python -m hpcta export-bundle --data "$SH/data.h5" --variants "$SH/variants.h5" --out "$SH/b" > /dev/null

module load nvhpc/25.7
which nsys | tee "$OUT/nsys_version.txt"; nsys --version | tee -a "$OUT/nsys_version.txt"
nvidia-smi --query-gpu=name,compute_cap,memory.total,clocks.max.sm,power.limit --format=csv | tee "$OUT/gpu.csv"
nvcc -O3 -std=c++17 --fmad=false -lineinfo -arch=native src/engine/cuda/hpcta_cuda.cu -o "$SH/hpcta_cuda"
nvc++ -O3 -std=c++17 -acc -gpu=ccnative -Mnofma src/engine/openacc/hpcta_acc.cpp -o "$SH/hpcta_acc"

trace() {  # trace <name> <cmd...>: timeline + kernel/copy/API summaries as CSV
  local name=$1; shift
  mkdir -p "$SH/run_$name"
  nsys profile -t cuda,openacc,nvtx --sample=none --cpuctxsw=none -f true -o "$SH/$name" "$@" \
    > "$OUT/nsys_${name}_log.txt" 2>&1 || { echo "nsys $name failed"; tail -5 "$OUT/nsys_${name}_log.txt"; return 0; }
  nsys stats -r cuda_gpu_kern_sum,cuda_gpu_mem_time_sum,cuda_gpu_mem_size_sum,cuda_api_sum \
    -f csv -o "$OUT/nsys_${name}" "$SH/$name.nsys-rep" >> "$OUT/nsys_${name}_log.txt" 2>&1 || true
  cp "$SH/$name.nsys-rep" "$OUT/"
  tail -3 "$OUT/nsys_${name}_log.txt"
}
trace cuda_float  "$SH/hpcta_cuda" --bundle "$SH/b" --out "$SH/run_cuda_float"  --precision float  --block 128 --reps "$REPS"
trace cuda_double "$SH/hpcta_cuda" --bundle "$SH/b" --out "$SH/run_cuda_double" --precision double --block 128 --reps "$REPS"
trace acc_float   "$SH/hpcta_acc"  --bundle "$SH/b" --out "$SH/run_acc_float"   --precision float  --chunk 256 --reps "$REPS"
ls -la "$OUT"
echo "done: $OUT"
