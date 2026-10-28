#!/bin/bash -l
# Phase 3 prerequisites: does EESSI OpenMPI start under srun (PMIx) on both nodes, and what do the
# interconnect latency/bandwidth and collective costs look like? (OSU micro-benchmarks 7.2)
# Intra-node pairs run on each node separately; the inter-node pair spans julia <-> haskell (Ethernet).
# Submit from the repository root:  sbatch slurm/mpi_probe.sbatch
#SBATCH --job-name=mpi-probe
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=00:30:00
#SBATCH --nodes=2
#SBATCH --nodelist=julia,haskell
#SBATCH --ntasks-per-node=2
#SBATCH --cpus-per-task=1
#SBATCH --mem=4G
set -uo pipefail
cd "$SLURM_SUBMIT_DIR"
source env/scitech/modules.sh
module load OSU-Micro-Benchmarks/7.2-gompi-2023b
source slurm/lib.sh
job_header
OUT="results/probe/mpi_${SLURM_JOB_ID}"
mkdir -p "$OUT"
ompi_info --parsable 2>/dev/null | grep -E "^(ompi:version:full|mca:pmix:|mca:btl:|mca:pml:|mca:osc:)" | cut -d: -f1-3 | sort -u
ompi_info 2>/dev/null | grep -iE "Thread support|MPI_THREAD_MULTIPLE"
ip -br addr 2>/dev/null | grep -v "^lo"

echo "== srun --mpi=pmix hello (4 ranks, 2 nodes)"
srun --mpi=pmix -n 4 osu_hello 2>&1 | tail -3
srun --mpi=pmix -n 4 bash -c 'echo "rank $PMIX_RANK on $(hostname -s) cpus $(grep Cpus_allowed_list /proc/self/status | cut -f2)"' | sort

run() {  # name, srun args..., benchmark
  local name=$1; shift
  echo "== $name"
  srun --mpi=pmix "$@" 2>&1 | tee "$OUT/$name.txt" | grep -vE "^#" | awk 'NR<=3 || /^(8|1024|65536|1048576|4194304) /'
}
run latency_inter -N 2 -n 2 --ntasks-per-node=1 osu_latency
run bw_inter -N 2 -n 2 --ntasks-per-node=1 osu_bw
run latency_intra_julia -w julia -N 1 -n 2 osu_latency
run latency_intra_haskell -w haskell -N 1 -n 2 osu_latency
run bw_intra_julia -w julia -N 1 -n 2 osu_bw
run allreduce_inter4 -N 2 -n 4 osu_allreduce
echo "done: $OUT"
