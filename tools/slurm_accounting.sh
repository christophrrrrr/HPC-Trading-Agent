#!/bin/bash
# Slurm accounting (sacct) for every job whose log is in results/logs: allocation, elapsed and CPU time,
# CPU efficiency and peak memory (MaxRSS per step), written to results/slurm/sacct.csv and summarised in
# results/slurm/summary.txt (ASSIGNMENT M5/M6).
# Usage (Git Bash on the PC):  tools/slurm_accounting.sh
set -euo pipefail
SSH=${HPCTA_SSH:-ssh scitech}  # cluster access command (an alias in your ~/.ssh/config)
cd "$(dirname "$0")/.."
ids=$(ls results/logs | sed -nE 's/.*_([0-9]+)\.out$/\1/p' | sort -un | paste -sd, -)
mkdir -p results/slurm
$SSH "sacct -j $ids -P --format=JobID,JobName%20,Partition,NodeList,AllocCPUS,AllocTRES%60,ReqMem,Elapsed,TotalCPU,MaxRSS,State" \
  > results/slurm/sacct.csv
python - <<'EOF'
import csv
from collections import defaultdict

def secs(s):
    if not s:
        return 0.0
    d, _, s = s.rpartition("-")
    parts = [float(x) for x in s.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0.0)
    return (float(d) if d else 0.0) * 86400 + parts[0] * 3600 + parts[1] * 60 + parts[2]

def mem_gb(s):
    if not s:
        return 0.0
    f = {"K": 1 / 1024**2, "M": 1 / 1024, "G": 1.0, "T": 1024.0}
    return float(s[:-1]) * f.get(s[-1], 1 / 1024**3) if s[-1] in f else float(s) / 1024**3

jobs = defaultdict(dict)
for r in csv.DictReader(open("results/slurm/sacct.csv"), delimiter="|"):
    jid = r["JobID"].split(".")[0]
    j = jobs[jid]
    if "." not in r["JobID"]:
        j.update(name=r["JobName"], node=r["NodeList"], cpus=int(r["AllocCPUS"] or 0), elapsed=secs(r["Elapsed"]),
                 cpu=secs(r["TotalCPU"]), state=r["State"], gpu="gpu" in r["AllocTRES"])
    j["rss"] = max(j.get("rss", 0.0), mem_gb(r["MaxRSS"]))
rows = [(k, v) for k, v in sorted(jobs.items()) if "name" in v]
with open("results/slurm/summary.txt", "w") as f:
    f.write(f"{'job':>6} {'name':<16} {'node':<14} {'cpus':>4} {'elapsed':>9} {'cpu-eff':>7} {'peak RSS':>9} state\n")
    for k, v in rows:
        eff = v["cpu"] / (v["elapsed"] * v["cpus"]) if v["elapsed"] and v["cpus"] else 0.0
        f.write(f"{k:>6} {v['name'][:16]:<16} {v['node'][:14]:<14} {v['cpus']:>4} {v['elapsed']:>8.0f}s {eff:>7.0%} "
                f"{v['rss']:>7.2f}GB {v['state']}\n")
    tot = sum(v["elapsed"] * v["cpus"] for _, v in rows) / 3600
    f.write(f"\n{len(rows)} jobs, {tot:.1f} allocated core-hours (hardware threads), "
            f"peak RSS {max(v['rss'] for _, v in rows):.1f} GB\n"
            "Caveats: MaxRSS is sampled every 30 s (JobAcctGatherFrequency=30), so steps shorter than that report\n"
            "their start-up size; cpu-eff = TotalCPU / (elapsed x allocated CPUs) counts hardware threads and the\n"
            "serial phases of benchmark jobs; GPU usage is not accounted on this cluster.\n")
print(open("results/slurm/summary.txt").read())
EOF
