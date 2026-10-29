#!/bin/bash
# Copy small result files (JSON/CSV/TXT/logs) from the cluster checkout into this repo.
# Usage (Git Bash on the PC):  tools/sync_results.sh
set -euo pipefail
SSH=${HPCTA_SSH:-ssh scitech}  # cluster access command (an alias in your ~/.ssh/config)
cd "$(dirname "$0")/.."
$SSH 'cd ~/hpcta && find results -type f \( -name "*.json" -o -name "*.csv" -o -name "*.txt" -o -name "*.out" -o -name "*.sha256" -o -name "*.jsonl" \) -print0 | tar --null -T - -czf -' \
  | tar -xzf -
git status --short results | head -50
