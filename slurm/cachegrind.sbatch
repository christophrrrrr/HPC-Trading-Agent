#!/bin/bash -l
# P2 evidence without hardware counters: Valgrind cachegrind simulates the cache hierarchy, so it works
# under perf_event_paranoid=4. Compares the three kernels on the same reduced problem (serial engine):
# Binary and libraries: AVX2 builds (see below).
#   naive       time-major panel, strided reads (stride = A doubles)
#   transposed  asset-major copies, same arithmetic (bit-identical)
#   fast        asset-major + O(1) rolling windows
# Full asset count (the stride is what matters), TAKE variants evenly strided over the grid.
# Submit from the repository root (after slurm/build.sbatch):
#   sbatch -w julia slurm/cachegrind.sbatch
#SBATCH --job-name=cachegrind
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=02:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
# Valgrind cannot decode AVX-512. Both our znver4 build and EESSI's zen4 stack (HDF5 initialises with
# AVX-512 stores) use it, so this job switches EESSI to its AVX2 (zen2) stack and builds its own AVX2
# (x86-64-v3) copy of the sweep; the memory access pattern does not depend on the vector width.
module purge
export EESSI_SOFTWARE_SUBDIR_OVERRIDE=x86_64/amd/zen2
set +u  # the EESSI init scripts read unset variables
source /cvmfs/software.eessi.io/versions/2023.06/init/bash
set -u
module unuse /cvmfs/software.eessi.io/versions/2023.06/software/linux/x86_64/amd/zen4/modules/all 2>/dev/null || true
source env/scitech/modules.sh
source slurm/lib.sh
job_header
make_scratch
module load Valgrind/3.23.0-gompi-2023b
valgrind --version
echo "HDF5: ${EBROOTHDF5:-?}  Valgrind: ${EBROOTVALGRIND:-?}"

ASSETS=${ASSETS:-1000} BARS=${BARS:-5040} SEED=${SEED:-42} GRID=${GRID:-configs/grids/scaling.toml}
TAKE=${TAKE:-18} KERNELS=${KERNELS:-"naive transposed fast"}
# Last-level cache to simulate, as size,assoc,line (cachegrind misreads Zen 5 and picks 256 MB direct-mapped):
# 33554432,16,64 = one 32 MB L3 slice; 2097152,16,64 = one core's share when 16 cores use that slice
LL=${LL:-} TAG=${TAG:-}
cmake -S . -B "$SCRATCH/build" -DCMAKE_BUILD_TYPE=Release -DHPCTA_MARCH=x86-64-v3 > "$SCRATCH/cmake.log"
cmake --build "$SCRATCH/build" --target hpcta_sweep -j "$SLURM_CPUS_PER_TASK" > "$SCRATCH/build.log"
BIN="$SCRATCH/build/hpcta_sweep"
[ -x "$BIN" ] || BIN=$(find "$SCRATCH/build" -name hpcta_sweep -type f -perm -u+x | head -1)
OUT="results/profiling/cachegrind/$(hostname -s)_${SLURM_JOB_ID}${TAG:+_$TAG}"
mkdir -p "$OUT"
lscpu | grep -i -E "model name|cache" | tee "$OUT/lscpu_cache.txt"

python -m hpcta gen-synthetic --assets "$ASSETS" --bars "$BARS" --seed "$SEED" --out "$SCRATCH/data.h5"
python -m hpcta make-grid --grid "$GRID" --out "$SCRATCH/variants.h5"
sha256sum "$SCRATCH/data.h5" "$SCRATCH/variants.h5" | tee "$OUT/inputs.sha256"

for k in $KERNELS; do
  # native timing of the same reduced run, for the slowdown factor and a sanity check
  "$BIN" --data "$SCRATCH/data.h5" --variants "$SCRATCH/variants.h5" --out none --engine serial \
    --kernel "$k" --take "$TAKE" --timing-json "$OUT/native_${k}.json" > /dev/null
  valgrind --tool=cachegrind --cache-sim=yes ${LL:+--LL=$LL} --cachegrind-out-file="$OUT/cachegrind_${k}.out" \
    "$BIN" --data "$SCRATCH/data.h5" --variants "$SCRATCH/variants.h5" --out none --engine serial \
    --kernel "$k" --take "$TAKE" > /dev/null 2> "$OUT/cachegrind_${k}_log.txt"
  tail -25 "$OUT/cachegrind_${k}_log.txt"
done

# summary: instructions, data refs, D1/LL miss counts and rates per kernel
python - "$OUT" $KERNELS > "$OUT/summary.csv" <<'EOF'
import sys
from pathlib import Path
out = Path(sys.argv[1])
print("kernel,Ir,Dr,Dw,D1mr,D1mw,DLmr,DLmw,D1_miss_rate,LL_miss_rate,LL_misses_per_kIr")
for k in sys.argv[2:]:
    ev = tot = None
    for line in (out / f"cachegrind_{k}.out").read_text().splitlines():
        if line.startswith("events:"):
            ev = line.split()[1:]
        elif line.startswith("summary:") or line.startswith("totals:"):
            tot = [int(x) for x in line.split()[1:]]
    d = dict(zip(ev, tot))
    refs = d["Dr"] + d["Dw"]
    d1 = d["D1mr"] + d["D1mw"]
    ll = d["DLmr"] + d["DLmw"]
    print(f"{k},{d['Ir']},{d['Dr']},{d['Dw']},{d['D1mr']},{d['D1mw']},{d['DLmr']},{d['DLmw']},"
          f"{d1 / refs:.5f},{ll / refs:.6f},{1000 * ll / d['Ir']:.4f}")
EOF
cat "$OUT/summary.csv"
echo "done: $OUT"
