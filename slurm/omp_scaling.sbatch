#!/bin/bash -l
# E2/E3: OpenMP thread scaling and schedule sensitivity on one node.
# One allocation of 32 physical cores (64 HW threads, the QoS maximum). Every configuration runs
# inside it; repetitions are the outer loop, so slow drift in the shared node's load hits all
# configurations alike. Up to one thread per core: OMP_PLACES=cores; beyond: OMP_PLACES=threads (SMT).
# Submit from the repository root (after slurm/build.sbatch):
#   sbatch -w julia slurm/omp_scaling.sbatch                                     # strong scaling
#   TAG=schedules THREADS=32 SERIAL=0 SCHEDULES="static static,1 dynamic,1 ..." \
#     sbatch --export=ALL -w julia slurm/omp_scaling.sbatch                      # schedule sensitivity
#   TAG=weak WEAK=28 THREADS="1 2 4 8 16 32" SCHEDULES=dynamic,1 \
#     sbatch --export=ALL -w julia slurm/omp_scaling.sbatch                    # weak: WEAK*p variants (<= V)
#SBATCH --job-name=omp-scaling
#SBATCH --output=results/logs/%x_%j.out
#SBATCH --time=06:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=64
#SBATCH --mem=48G
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source env/scitech/modules.sh
source slurm/lib.sh
job_header
make_scratch

ASSETS=${ASSETS:-1000} BARS=${BARS:-5040} SEED=${SEED:-42} GRID=${GRID:-configs/grids/scaling.toml}
THREADS=${THREADS:-"1 2 4 8 16 32 64"} SCHEDULES=${SCHEDULES:-"static dynamic,1"} REPS=${REPS:-3}
SERIAL=${SERIAL:-1} WEAK=${WEAK:-0} TAG=${TAG:-strong}
BIN=build/scitech/hpcta_sweep
CORES=$((SLURM_CPUS_PER_TASK / 2))  # Slurm counts both SMT siblings of each core
OUT="results/scaling/omp_${TAG}/$(hostname -s)_${SLURM_JOB_ID}"
mkdir -p "$OUT"

# Placement record: which CPUs we got, and their core/socket/NUMA/L3 ids.
grep Cpus_allowed_list /proc/self/status | tee "$OUT/cpuset.txt"
lscpu -p=CPU,CORE,SOCKET,NODE,CACHE | grep -v '^#' |
  awk -F, -v set="$(taskset -cp $$ | sed 's/.*: //')" '
    BEGIN { n = split(set, r, ","); for (i = 1; i <= n; i++) { m = split(r[i], ab, "-");
            for (c = ab[1]; c <= (m > 1 ? ab[2] : ab[1]); c++) ok[c] = 1 } print "cpu,core,socket,node,cache" }
    ok[$1] { print }' > "$OUT/cpus.csv"
echo "allocated: $(($(wc -l < "$OUT/cpus.csv") - 1)) HW threads, sockets: $(cut -d, -f3 "$OUT/cpus.csv" | sed 1d | sort | uniq -c | tr '\n' ' ')"

python -m hpcta gen-synthetic --assets "$ASSETS" --bars "$BARS" --seed "$SEED" --out "$SCRATCH/data.h5"
python -m hpcta make-grid --grid "$GRID" --out "$SCRATCH/variants.h5"
sha256sum "$SCRATCH/data.h5" "$SCRATCH/variants.h5" | tee "$OUT/inputs.sha256"
COMMON=(--data "$SCRATCH/data.h5" --variants "$SCRATCH/variants.h5" --out none)

for rep in $(seq 1 "$REPS"); do
  if [ "$SERIAL" = 1 ]; then
    extra=(); [ "$rep" = 1 ] && extra=(--variant-times "$OUT/serial_variants.csv")
    "$BIN" "${COMMON[@]}" --engine serial --take "$WEAK" --timing-json "$OUT/serial_rep${rep}.json" "${extra[@]}"
  fi
  for p in $THREADS; do
    places=cores; [ "$p" -gt "$CORES" ] && places=threads
    take=$((WEAK * p))
    for s in $SCHEDULES; do
      name="p${p}_${s/,/-}"
      extra=(); [ "$rep" = 1 ] && extra=(--variant-times "$OUT/${name}_variants.csv")
      OMP_PLACES=$places OMP_PROC_BIND=close "$BIN" "${COMMON[@]}" --engine omp --threads "$p" --schedule "$s" \
        --take "$take" --timing-json "$OUT/${name}_rep${rep}.json" "${extra[@]}"
    done
  done
done

python -m hpcta scaling-summary "$OUT" | tee "$OUT/summary.txt"
echo "done: $OUT"
