# Shared helpers for job scripts. Source after env/scitech/modules.sh.

# Print provenance at the top of every job log (ASSIGNMENT G12).
job_header() {
  echo "=== job ${SLURM_JOB_ID:-local} (${SLURM_JOB_NAME:-}) on $(hostname -s) at $(date -u +%FT%TZ)"
  echo "git: $(git -C "$HPCTA_ROOT" rev-parse HEAD) dirty=$(git -C "$HPCTA_ROOT" status --porcelain --untracked-files=no | wc -l)"
  echo "slurm: nodes=${SLURM_JOB_NODELIST:-} ntasks=${SLURM_NTASKS:-} cpus/task=${SLURM_CPUS_PER_TASK:-} mem/node=${SLURM_MEM_PER_NODE:-}"
  echo "cpu: $(lscpu | sed -n 's/^Model name: *//p')  allowed=$(nproc)"
  scontrol show node "$(hostname -s)" 2>/dev/null | grep -oE '(CPUAlloc|CPULoad|AllocMem|FreeMem)=[^ ]+' | tr '\n' ' '; echo
  echo "modules: ${LOADEDMODULES:-}"
  echo "==="
}

# Node-local scratch directory, removed when the job exits.
make_scratch() {
  SCRATCH="${TMPDIR:-/tmp}/hpcta_${SLURM_JOB_ID:-$$}"
  mkdir -p "$SCRATCH"
  trap 'rm -rf "$SCRATCH"' EXIT
}
