#!/bin/bash -l
# GPU / toolchain discovery: which CUDA and NVHPC modules exist, which GPU we get, and whether the
# profilers (nsys, ncu) are available. Submit from the repository root:
#   sbatch -p gpu --gres=gpu:1 [-w julia|haskell] slurm/gpu_probe.sbatch
#SBATCH --job-name=gpu-probe
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=00:10:00
#SBATCH --nodes=1
#SBATCH --partition=gpu
#SBATCH --gres=gpu:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
set -u
cd "$SLURM_SUBMIT_DIR"
section() { printf '\n===== %s =====\n' "$1"; }
section "node"; hostname; echo "CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-}"
section "nvidia-smi"; nvidia-smi; nvidia-smi --query-gpu=name,compute_cap,memory.total,clocks.max.sm,power.limit --format=csv
section "modules"; module avail 2>&1 | grep -iE "cuda|nvhpc|nsight|pytorch" || true
section "CUDA"; (module load hpc-course-cuda/12.8.1 && which nvcc && nvcc --version | tail -2 && which nsys ncu; nvcc --list-gpu-arch | tail -5) 2>&1
section "NVHPC"; (module purge; module load nvhpc/25.7 && which nvc++ && nvc++ --version | head -3 && nvaccelinfo | head -25) 2>&1
section "EESSI GCC + CUDA"; (source env/scitech/modules.sh >/dev/null 2>&1; module load hpc-course-cuda/12.8.1 && gcc --version | head -1 && nvcc --version | tail -1) 2>&1
