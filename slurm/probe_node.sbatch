#!/bin/bash
# Hardware discovery on a COMPUTE node (CPU partition).
# Usage:  sbatch slurm/probe_node.sbatch        -> writes probe_node_<jobid>.out
#         GPU node: sbatch --partition=gpu --gres=gpu:1 slurm/probe_node.sbatch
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
