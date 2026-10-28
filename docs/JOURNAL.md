# Project journal: what worked, what didn't, and how we pivoted

The professor asked us explicitly to document what worked, what didn't, and how we changed direction. This
log feeds the report directly (§8 Technology exploration, §9 Conclusions) and the "lessons learned" slide.

**Rules**
- Add an entry whenever an experiment finishes, something fails, or a decision changes. Write it the same
  day, while the details are fresh.
- Negative results go in too, together with *why* they failed. Those entries are worth marks.
- Link the evidence: commit SHA, Slurm job ID, results file, plot.
- Never rewrite old entries. If one was wrong, add a new entry that corrects it.

**Entry template**
```
### YYYY-MM-DD — <short title>            [type: decision | experiment | failure | pivot]
- Context:   what we were trying to do
- Tried:     what we did (config, commit, job ID)
- Result:    what happened (numbers + evidence link)
- Decision:  what we keep / change / drop, and why
```

---

## Pivots from the Part 1 proposal

| # | Proposal said | Now | Why | Date |
|---|---|---|---|---|
| P1 | Python + Numba (OpenMP layer) + mpi4py | C++20 core with OpenMP + MPI; Python for data, analysis and the NumPy baseline | Numba gives little control over OpenMP scheduling, which weakens the promised static-vs-dynamic experiment. Profiling just-in-time-compiled code with perf/LIKWID is unclear. The C++ engine ports directly to MareNostrum 5 | 2026-10-28 |
| P2 | S&P 500 daily data (implicitly yfinance) | Tiered data: synthetic + Binance 1m + survivorship-free equities (yfinance for development only) | Free sources only cover stocks that exist today (survivorship bias). One small dataset can't show I/O or memory scaling | 2026-10-28 |
| P3 | One adaptive agent (walk-forward best selection) | Agent ladder L0 best-in-sample → L1 top-k → L2 Hedge/EG → L3 ML (stretch), each scored by PBO/DSR | Compares selection methods instead of reporting a single result. Ensembles are the realistic route to live trading | 2026-10-28 |
| P4 | Optimizations: O(1) rolling + dynamic load balancing | Same two, plus CSCV per-block sufficient statistics, memory layout/SIMD and GPU offload | The research showed that CSCV costs O(N·T) per split when done naively. Sufficient statistics cut this to O(N·S) | 2026-10-28 |

---

## Entries

### 2026-10-28 — Project kickoff and stack decisions            [type: decision]
- Context: the proposal was approved. The professor said the grade depends mainly on the HPC part, not
  the agent's returns.
- Tried: researched data vendors, the overfitting literature, open-source backtesters and the MareNostrum 5
  environment (see `research/`).
- Result: decisions D1–D10 in `VISION.md`, and pivots P1–P4 above.
- Decision: prioritise the HPC work in the roadmap. Results from the trading science are reported
  honestly, even if they are negative.

### 2026-10-28 — Local development environment blocked            [type: failure]
- Context: we want local C++/MPI/CUDA development under WSL2 (Ubuntu is installed) on an i7-9700F with an
  RTX 2060.
- Tried: `wsl -d Ubuntu`.
- Result: `HCS_E_HYPERV_NOT_INSTALLED`. CPU virtualisation is disabled in the firmware.
- Decision: enable VT-x in the BIOS and run `wsl --install --no-distribution`. Until then, compile on the
  cluster.
