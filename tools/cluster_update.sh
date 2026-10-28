#!/bin/bash
# Bring the cluster checkout to origin/main. The cluster copy is never edited by hand. It only holds
# generated results, which tools/sync_results.sh copies back and commits from the PC.
set -euo pipefail
~/.ssh/sci 'cd ~/hpcta && git fetch -q && git reset -q --hard origin/main && git log --oneline -1'
