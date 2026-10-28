#!/bin/bash -l
# Build the C++ engine ON A COMPUTE NODE. EESSI serves a CPU-specific software stack (zen4 on
# julia/haskell, generic on the rust login VM), so binaries linked on the login node do not run on
# the compute nodes. Both compute nodes map to the same zen4 stack, so one build serves both.
# Submit from the repository root:  sbatch slurm/build.sbatch
#SBATCH --job-name=build
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=00:15:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=8G
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source env/scitech/modules.sh
source slurm/lib.sh
job_header
echo "EESSI stack: ${EESSI_SOFTWARE_SUBDIR:-?}"
rm -rf build/scitech
cmake --preset scitech
cmake --build build/scitech -j "$SLURM_CPUS_PER_TASK"
build/scitech/hpcta_sweep --help
ldd build/scitech/hpcta_sweep | grep -E "hdf5|mpi|stdc|gomp"
