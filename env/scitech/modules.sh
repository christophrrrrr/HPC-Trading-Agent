# Source me (bash -l): software environment on the SciTech cluster.
# EESSI 2023.06, foss/2023b toolchain = GCC 13.2.0 + OpenMPI 4.1.6 + FlexiBLAS/OpenBLAS.
# Modules are loaded one by one so a failure names the culprit.
HPCTA_MODULES=(
  foss/2023b
  HDF5/1.14.3-gompi-2023b
  CMake/3.27.6-GCCcore-13.2.0
  SciPy-bundle/2023.11-gfbf-2023b
  h5py/3.11.0-foss-2023b
  pytest/8.2.2-GCCcore-13.2.0
  matplotlib/3.8.2-gfbf-2023b
)
for _m in "${HPCTA_MODULES[@]}"; do
  module load "$_m" || { echo "modules.sh: failed to load $_m" >&2; return 1; }
done
unset _m
export HPCTA_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export PYTHONPATH="$HPCTA_ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
