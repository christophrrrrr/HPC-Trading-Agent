#!/bin/bash
# Upload a processed dataset for one cluster job (deleted by the job afterwards, see slurm/real_data.sbatch).
# Usage (Git Bash on the PC):  tools/upload_dataset.sh data/processed/us_yahoo_top500.h5
set -euo pipefail
SSH=${HPCTA_SSH:-ssh scitech}  # cluster access command (an alias in your ~/.ssh/config)
SCP=${HPCTA_SCP:-scp}
src=$1
name=$(basename "$src")
$SSH 'mkdir -p ~/hpcta/.scratch/data'
$SCP "$src" "scitech:hpcta/.scratch/data/$name"
$SSH "sha256sum ~/hpcta/.scratch/data/$name"
sha256sum "$src"
