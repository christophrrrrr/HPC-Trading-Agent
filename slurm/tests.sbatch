#!/bin/bash -l
# Full test suite on a compute node: C++ RNG golden test + Python tests incl. the C++ oracle and the
# MPI engine (3 ranks x 2 threads, one full core per thread).
# Build first on a compute node:     sbatch slurm/build.sbatch
# Submit from the repository root:   sbatch --dependency=afterok:<build job> slurm/tests.sbatch
#SBATCH --job-name=tests
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=00:20:00
#SBATCH --nodes=1
#SBATCH --ntasks=3
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source env/scitech/modules.sh
source env/scitech/mpi.sh
source slurm/lib.sh
job_header
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 FLEXIBLAS_NUM_THREADS=1
export HPCTA_CPP_BIN="$HPCTA_ROOT/build/scitech/hpcta_sweep"
export HPCTA_MPI_BIN="$HPCTA_ROOT/build/scitech/hpcta_mpi"
export HPCTA_MPI_LAUNCH="srun --mpi=pmix -n 3 -c 4"
ctest --test-dir build/scitech --output-on-failure
python -m pytest -v -s -p no:cacheprovider tests/python/test_cpp_oracle.py tests/python/test_mpi.py
python -m pytest -q -p no:cacheprovider
