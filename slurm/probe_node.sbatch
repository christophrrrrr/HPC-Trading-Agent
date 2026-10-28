#!/bin/bash -l
# Hardware discovery on a COMPUTE node (CPU partition).
# Usage (one per node, so we learn both):
#   sbatch -w julia   slurm/probe_node.sbatch
#   sbatch -w haskell slurm/probe_node.sbatch
#   sbatch -w julia   -p gpu --gres=gpu:1 slurm/probe_node.sbatch
#   sbatch -w haskell -p gpu --gres=gpu:1 slurm/probe_node.sbatch
#SBATCH --job-name=probe-node
#SBATCH --output=probe_node_%j.out
#SBATCH --time=00:05:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=2G
set -u
section() { printf '\n===== %s =====\n' "$1"; }

section "node";           hostname; scontrol show node "$(hostname -s)" 2>/dev/null
section "CPU";            lscpu
section "NUMA";           numactl -H 2>/dev/null || lscpu | grep -i numa
section "memory";         free -g
section "cache sizes";    lscpu -C 2>/dev/null
section "GPU";            nvidia-smi 2>/dev/null && nvidia-smi -q | grep -E "Product Name|Memory|Compute|CUDA Version|Driver" | head -20 || echo "no GPU visible"
section "interconnect";   ls /sys/class/infiniband 2>/dev/null && ibstat 2>/dev/null | head -20 || echo "no InfiniBand visible"; ip -br link 2>/dev/null
section "perf tools";     for t in perf likwid-perfctr likwid-topology nsys ncu valgrind; do printf '%-16s %s\n' "$t" "$(command -v $t || echo -)"; done
section "perf permission"; cat /proc/sys/kernel/perf_event_paranoid 2>/dev/null
section "internet from compute"; timeout 5 curl -sI https://pypi.org >/dev/null && echo "pypi reachable" || echo "pypi NOT reachable"
section "lstopo";         command -v lstopo >/dev/null && lstopo --of console --no-io 2>/dev/null | head -60 || echo "no lstopo"
section "MPI";            mpirun --version 2>&1 | head -2; ompi_info 2>/dev/null | grep -Ei "MCA (btl|mtl|pml)" | head -12
section "CUDA module";    (module load hpc-course-cuda/12.8.1 && nvcc --version | tail -2 && command -v nsys ncu) 2>&1
section "NVHPC module";   (module load nvhpc/25.7 && nvc++ --version | head -3) 2>&1
