#!/bin/bash
# Upload a processed dataset for one cluster job (deleted by the job afterwards, see slurm/real_data.sbatch).
# Usage (Git Bash on the PC):  tools/upload_dataset.sh data/processed/us_yahoo_top500.h5
set -euo pipefail
src=$1
name=$(basename "$src")
~/.ssh/sci 'mkdir -p ~/hpcta/.scratch/data'
~/.ssh/sci scp "$src" "scitech:hpcta/.scratch/data/$name"
~/.ssh/sci "sha256sum ~/hpcta/.scratch/data/$name"
sha256sum "$src"
