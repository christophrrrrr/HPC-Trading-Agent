#!/bin/bash
# Lightweight cluster discovery. Safe to run on the LOGIN node (no compute).
# Usage:  bash env/probe_login.sh > env/probe_login.txt 2>&1
set -u
section() { printf '\n===== %s =====\n' "$1"; }

section "host / OS";        hostname; cat /etc/os-release 2>/dev/null | head -3; uname -r
section "partitions";       sinfo -o "%P %a %l %D %c %m %G %f %N" 2>/dev/null
section "nodes (detail)";   sinfo -N -o "%N %P %c %m %G %f %T" 2>/dev/null
section "QoS / limits";     sacctmgr -nP show qos format=Name,MaxWall,MaxTRESPU,MaxJobsPU 2>/dev/null | head -20
section "my associations";  sacctmgr -nP show assoc user="$USER" format=Account,Partition,QOS,MaxJobs,MaxWall 2>/dev/null
section "slurm version";    sinfo --version 2>/dev/null
section "storage / quota";  df -h "$HOME" 2>/dev/null; quota -s 2>/dev/null; ls -d /scratch* /lustre* /gpfs* 2>/dev/null
section "module system";    module --version 2>&1 | head -2
section "modules (all)";    module -t avail 2>&1
section "compilers on PATH"; for c in gcc g++ icx nvc nvcc mpicc python3 conda mamba apptainer singularity; do printf '%-12s %s\n' "$c" "$(command -v $c || echo -)"; done
section "python";           python3 --version 2>&1; python3 -c "import numpy, sys; print('numpy', numpy.__version__)" 2>&1
section "internet from login"; timeout 5 curl -sI https://pypi.org >/dev/null && echo "pypi reachable" || echo "pypi NOT reachable"
