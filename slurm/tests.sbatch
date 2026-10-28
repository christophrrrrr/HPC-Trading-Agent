#!/bin/bash -l
# Full test suite on a compute node: C++ RNG golden test + Python tests incl. the C++ oracle.
# Build first (login node is fine):  source env/scitech/modules.sh && cmake --preset scitech && cmake --build build/scitech -j4
# Submit from the repository root:   sbatch slurm/tests.sbatch
#SBATCH --job-name=tests
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=00:15:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source env/scitech/modules.sh
source slurm/lib.sh
job_header
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 FLEXIBLAS_NUM_THREADS=1
export HPCTA_CPP_BIN="$HPCTA_ROOT/build/scitech/hpcta_sweep"
ctest --test-dir build/scitech --output-on-failure
python -m pytest -v -s -p no:cacheprovider tests/python/test_cpp_oracle.py
python -m pytest -q -p no:cacheprovider
