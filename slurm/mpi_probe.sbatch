#!/bin/bash -l
# Phase 3 prerequisites: does EESSI OpenMPI start under srun (PMIx) on both nodes, and what do the
# interconnect latency/bandwidth and collective costs look like? (OSU micro-benchmarks 7.2)
# v1 (job 25483) showed ~295 us inter-node latency and ~39 MB/s with the default transport (UCX), so
# v2 compares transports: UCX default vs OpenMPI ob1/TCP pinned to each of the two node subnets
# (10.205.20.0/24 = julia bond0 / haskell vmbr1; 10.205.10.0/24 = VLAN 10). Message sizes and
# iteration counts are capped so a slow link cannot eat the whole job.
# Submit from the repository root:  sbatch slurm/mpi_probe.sbatch
#SBATCH --job-name=mpi-probe
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=00:40:00
#SBATCH --nodes=2
#SBATCH --nodelist=julia,haskell
#SBATCH --ntasks-per-node=2
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
set -uo pipefail
cd "$SLURM_SUBMIT_DIR"
source env/scitech/modules.sh
module load OSU-Micro-Benchmarks/7.2-gompi-2023b
source slurm/lib.sh
job_header
OUT="results/probe/mpi_${SLURM_JOB_ID}"
mkdir -p "$OUT"
ompi_info 2>/dev/null | grep -iE "Open MPI:|Thread support"
srun --mpi=pmix -n 4 bash -c 'echo "rank $PMIX_RANK on $(hostname -s) cpus $(grep Cpus_allowed_list /proc/self/status | cut -f2)"' | sort

LAT=(osu_latency -m 1:1048576 -i 200 -x 20)
BW=(osu_bw -m 1:4194304 -i 10 -x 2 -W 16)
AR=(osu_allreduce -m 8:1048576 -i 50 -x 5)
run() {  # name, env assignment string, srun args..., benchmark...
  local name=$1 envs=$2; shift 2
  echo "== $name ($envs)"
  env $envs timeout 300 srun --mpi=pmix "$@" > "$OUT/$name.txt" 2>&1 || echo "   (exit $?)"
  grep -vE "^#" "$OUT/$name.txt" | awk 'NF==2 && ($1==1 || $1==8 || $1==1024 || $1==65536 || $1==1048576 || $1==4194304)' | tr '\n' ';'
  echo
}
INTER=(-N 2 -n 2 --ntasks-per-node=1)
TCP="OMPI_MCA_pml=ob1 OMPI_MCA_btl=self,vader,tcp"
declare -A T=(
  [ucx]=""
  [tcp20]="$TCP OMPI_MCA_btl_tcp_if_include=10.205.20.0/24"
  [tcp10]="$TCP OMPI_MCA_btl_tcp_if_include=10.205.10.0/24"
)
for t in ucx tcp20 tcp10; do
  run "latency_inter_$t" "${T[$t]}" "${INTER[@]}" "${LAT[@]}"
  run "bw_inter_$t" "${T[$t]}" "${INTER[@]}" "${BW[@]}"
  run "allreduce4_$t" "${T[$t]}" -N 2 -n 4 "${AR[@]}"
done
run latency_intra_julia "" -w julia -N 1 -n 2 "${LAT[@]}"
run latency_intra_haskell "" -w haskell -N 1 -n 2 "${LAT[@]}"
run bw_intra_julia "" -w julia -N 1 -n 2 "${BW[@]}"
echo "done: $OUT"
