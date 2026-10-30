# HPC Group Assignment — Requirements Reference

**Build, Parallelize, Measure and Optimize an HPC Application** · Group 06

This file contains the assignment brief. Part A is a checklist of every requirement in the brief, so we
can check the project against it at any time. Part B is the original text, lightly reformatted.
If a checklist item and the original text disagree, the original text is correct.

---

## Part A — Compliance checklist

Status: `[ ]` open · `[~]` in progress · `[x]` done. Each ticked item names its evidence (file or Slurm job).
Audited 2026-10-29.

### A1. Core requirements (§1, §2, §4B)
- [x] **R1** Realistic application: backtest sweep + CSCV/PBO + walk-forward agents on real US stocks and crypto (`src/`, report §1–2)
- [x] **R2** Serial baseline: NumPy reference (25428/25429) and serial C++ (25438–25440); `results/baseline/`
- [x] **R3** Everything heavy through Slurm: `slurm/*.sbatch`, 67 jobs in `results/slurm/sacct.csv`; builds run on compute nodes (`slurm/build.sbatch`)
- [x] **R4** Two+ HPC approaches: OpenMP + MPI (hybrid) in the final engine, CUDA on the GPU (report §3, tech matrix)
- [x] **R5** Additional technologies: OpenACC (works, 2.6× slower than CUDA), UCX (rejected: 50× slower path), Python/Numba (pivot P1) — report §8, journal
- [x] **R6** Parallel execution: OpenMP/MPI scaling (25449/25450, 25491/25492), GPU (25537, 25556)
- [x] **R7** More than one node: two-node MPI runs (25501, 25502), report Fig. 2
- [x] **R8** Reproducible execution: provenance in every JSON, `REPRODUCE.md`, order-independent results hashes, `slurm/repro_check.sbatch`
- [x] **R9** Runs correctly on SciTech: cluster test jobs (25522, 25577: 19 + 78 tests pass)

### A2. Experiments (§4C)
- [x] **E1 Baseline**: 1 core / unoptimised: naive serial 242.5 s (25517), Python reference (25428)
- [x] **E2 Scaling**: threads 1–64 (strong + weak), ranks × threads, 1 vs 2 nodes, CPU vs GPU, block sizes, GPU problem size 10–3,000 assets (25573, `docs/figures/gpu_sizes.pdf`)
- [x] **E3 Sensitivity**: OpenMP schedules (25448/25451), CSCV batch size, transport, rebalance; application: costs 0–20 bp and CSCV blocks S = 8–20 (25820/25821 on the survivorship-free panels; `docs/figures/sensitivity.pdf`); robustness of the overfitting statistics: PBO bootstrap + no-skill null, membership filter, DSR trial counts, Reality Check/SPA (25819/25776); survivorship bias measured by rerunning on survivors-only panels (25694/25695)
- [x] **E4 Optimization**: before/after table in report §7 (dynamic scheduling, layout, O(1) windows, CSCV sufficient statistics, rebalance, transport, OpenACC mapping)

### A3. Metrics (§5)
- [x] **M1** Wall-clock time: every run JSON (`timings`)
- [x] **M2** Speedup: `scaling.csv` files, Figs. 1–2, optimisation ladder
- [x] **M3** Parallel efficiency: strong/weak scaling (Fig. 1), rank imbalance
- [x] **M4** Resource configuration per run: Slurm variables, CPU set, modules in each JSON and log header
- [x] **M5** Extra metrics: bar-updates/s, strategy-splits/s, STREAM bandwidth, comm time, CPU↔GPU transfer, per-thread busy time, peak RSS (`results/slurm/summary.txt`)
- [x] **M6** Slurm tooling: `scontrol` in every job header, `sacct` accounting (`tools/slurm_accounting.sh`), `squeue`

### A4. Profiling & bottleneck (§6)
- [x] **P1** Tools: application/MPI timers, per-thread busy time, STREAM, `-Minfo=accel`, `ptxas -v`, nvidia-smi; Valgrind cachegrind (simulated caches, 25712–25716); run-to-run noise (25692/25696/25697). Nsight Systems timeline (`slurm/gpu_nsys.sbatch`, 25688). Blocked by the cluster: perf/LIKWID (`perf_event_paranoid=4`), Nsight Compute (`ERR_NVGPUCTRPERM`, GPU counters admin-only, 25573)
- [x] **P2** Bottlenecks: load imbalance, algorithmic window cost (compute-bound), network path, CSCV dominating after the kernel optimisation
- [x] **P3** Evidence: Figs. 3–4 (variant costs, roofline, thread busy time), `docs/figures/time_breakdown.pdf`, probe jobs

### A5. Repository (§4A, §8)
- [x] **G1** Structure: `src/ env/ slurm/ data/ results/ docs/ README.md` (+ `configs/ tools/ tests/`)
- [x] **G2** Source code: `src/engine` (C++/CUDA/OpenACC), `src/hpcta` (Python)
- [x] **G3** Build instructions: `README.md`, `REPRODUCE.md` §0, `CMakePresets.json`
- [x] **G4** Slurm scripts: `slurm/`
- [x] **G5** Module versions: `env/scitech/modules.sh`, `LOADEDMODULES` in every JSON
- [x] **G6** Compiler flags: `cxx_flags` in every JSON, `CMakeLists.txt`, GPU build lines in `slurm/gpu_bench.sbatch`
- [x] **G7** Dependencies: `pyproject.toml`, `env/`
- [x] **G8** Small reproducible input (seeded synthetic market, hashes in `inputs.sha256`) + scripts for large data (`python -m hpcta data-fetch/data-build`, manifests in `data/manifests/`)
- [x] **G9** Result-generating scripts: `tools/plot_*.py`, `python -m hpcta scaling-summary`
- [x] **G10** Job logs: `results/logs/`
- [x] **G11** `REPRODUCE.md` with commands and our job IDs
- [x] **G12** Provenance per result: C++ JSONs (git SHA, compiler, flags, HDF5, env, Slurm, command, results hash); Python JSONs (`meta`: git SHA, Python/NumPy/h5py, command, input hashes)
- [x] **G13** Another group can reproduce: verified from a fresh clone (25576–25578: REPRODUCED)
- [ ] **G14** Instructor access: make the repository public at submission
- [x] **G15** Slides committed (`docs/slides/`, .pptx + PDF), visually checked via LibreOffice

### A6. Technical report (§3, §9) — 5–7 pages incl. figures
- [x] 1–9 all sections present (`docs/report/main.tex`: 7-page body, 2-page EuroHPC plan, supplementary appendix, references)
- [x] Technology matrix table (§8)
- [x] Reproducibility section (§10)
- [x] Graphs interpreted in the text
- [x] GPU problem sizes (25573) and Ada OpenACC after the fix (25557) in Table 2 and appendix A1–A7; no TODOs left

### A7. EuroHPC scale-up plan (§10) — 1–2 pages
- [x] Why, target system (MN5 GPP + ACC), CPU/GPU requirements, nodes, memory, duration, number of experiments, software, scaling challenges, support
- [x] Compute request justified by measured throughput: 353 → 400 GPP + 72 → 80 ACC node-hours (brief's own example: 320)

### A8. Presentation (§11)
- [x] 1 title + 5 slides in the suggested order, results-focused, speaker notes (`docs/slides/`)
- [x] Visual QA and PDF copy (LibreOffice render)

### A9. Submissions
| Part | File | Answer-field text | Status |
|---|---|---|---|
| Part 1 Proposal (~200 words) | `Group06_Part1_Proposal.pdf` | "Part 1 PDF attached." | ✅ Submitted (updated version) |
| Part 2 Final | `Group06_Part2_Final_Report.pdf` (report + EuroHPC plan + appendices, one PDF) | "Part 2 PDF attached." | 🟨 built (`docs/submission/`, 14 pages: 7 body + 2 EuroHPC + 4 appendix + references), not yet uploaded |

### A9b. Professor's verbal guidance (not in the written brief)
- [x] **X1** Grade focus is the HPC part: report §3–8 carry the HPC work; the science is one section
- [x] **X2** What worked, what didn't, pivots: [`JOURNAL.md`](JOURNAL.md), summarised in report §8–10

### A10. Milestones (§16) — dates come from Blackboard
| # | Milestone | Date | Status |
|---|---|---|---|
| M1 | Project idea + ~200-word description | before Session 11 | ✅ |
| M2 | Working baseline, running through Slurm | — | ✅ |
| M3 | Parallel version (≥1 HPC technology) | — | ✅ |
| M4 | Second HPC approach + initial measurements | — | ✅ |
| M5 | Scaling, profiling and optimization | — | ✅ |
| Final | Repo + report + EuroHPC plan + slides | TBD | ⬜ final PDF, public repo |

---

## Part B — Original assignment text

### 1) Objective
The goal of this group assignment is to design, implement or adapt a computational application and run it
on the SciTech HPC cluster using Slurm.

The objective is not only to make the application work. Your group should explore how different
High-Performance Computing techniques affect its performance, scalability and resource use.

During the project, your group will:
- build or adapt a realistic computational application;
- establish a serial or single-resource baseline;
- run all significant workloads through Slurm;
- use at least two HPC programming approaches;
- experiment with at least one additional HPC technology;
- measure performance and scalability;
- profile the application and identify bottlenecks;
- implement at least one meaningful optimization;
- evaluate whether the optimization improved performance;
- explain how the application could scale to a larger EuroHPC system.

The emphasis is on experimentation and understanding, not simply on achieving the fastest execution time.

### 2) HPC technologies
Your project must make meaningful use of at least two of the following approaches:
- MPI
- OpenMP
- CUDA
- OpenACC
- distributed or accelerated HPC libraries/frameworks

Examples of libraries and frameworks include: PETSc; GROMACS; OpenFOAM; PyTorch / Distributed Data
Parallel; Dask / Ray; HDF5 / MPI-IO / ADIOS2; NumPy / SciPy libraries with optimized backends; other
suitable scientific or AI/HPC libraries.

In addition, your group must experiment with at least one additional HPC technology that is not part of
your main implementation. For example:
- Main implementation: MPI + OpenMP → Additional experiment: port one computational kernel to OpenACC
- Main implementation: PyTorch + CUDA → Additional experiment: compare against a CPU/OpenMP version

The additional technology does not need to remain in the final application if it does not improve the
solution. A negative result is perfectly acceptable if you explain what you tried, what happened and why.

### 3) Technology matrix
Include a small table in your final report summarizing what your group tested. Example:

| Technology | Tested | Used in final application | Main observation |
|---|---|---|---|
| Slurm | Yes | Yes | Used for all compute jobs |
| OpenMP | Yes | Yes | Improved CPU performance |
| MPI | Yes | Yes | Enabled multi-node execution |
| CUDA | Yes | No | GPU prototype tested |
| OpenACC | Yes | No | Kernel port evaluated |
| HPC library | Yes | Yes | PETSc solver used |

The objective is to demonstrate that your group has explored the HPC environment rather than simply
running one program once.

### 4) Deliverables

#### A. Code repository
Your repository must contain the application source code and everything required to reproduce your
experiments. Recommended structure:

```
src/             # source code
env/             # modules, dependencies, environment information
slurm/           # Slurm submission scripts
data/            # small input data or scripts to obtain data
results/         # CSV files, plots and logs
docs/            # final report, EuroHPC scale-up plan and slides
README.md
```

Include: source code; compilation/build instructions; Slurm scripts; software/module versions; compiler
flags; dependencies; small reproducible input data; scripts used to generate results; relevant job logs;
instructions for reproducing your main experiments.

Do not include very large datasets in the repository. Provide a script or instructions to obtain them.

#### B. Working HPC application
Your application must run correctly on the SciTech cluster. At minimum:
- establish a baseline;
- submit computational workloads using sbatch / srun;
- demonstrate parallel execution;
- use at least two HPC approaches;
- run on more than one compute node when appropriate for the selected technology;
- demonstrate reproducible execution.

Do not perform long or computationally intensive workloads directly on the login node.

#### C. Performance experiments
Your group must perform systematic experiments. At minimum include:

1. **Baseline** — Measure the initial implementation. Examples: 1 CPU core; 1 OpenMP thread; 1 MPI rank;
   CPU version before GPU acceleration; single GPU; unoptimized implementation.
2. **Scaling experiment** — Vary the resources used by the application. Examples:
   1 → 2 → 4 → 8 → 16 → 32 → 64 CPU cores; or varying OpenMP threads; MPI ranks; ranks × OpenMP threads;
   one node versus two nodes; CPU versus GPU; GPU count where resources permit; batch size; problem size.
   You do not need to use every possible configuration. Choose configurations that help explain how your
   application behaves.
3. **Sensitivity experiment** — Vary at least one important application or system parameter. Examples:
   matrix/problem size; MPI decomposition; OpenMP thread count; batch size; precision; block size; number
   of workers; data partitioning; solver parameters.
4. **Optimization** — Make at least one meaningful change to the application and measure its effect.
   Examples: improved domain decomposition; better memory access; reducing communication; OpenMP
   parallelization; GPU offloading; CUDA kernel optimization; OpenACC port; vectorization; better data
   loading; overlapping communication and computation; replacing a custom operation with an optimized HPC
   library. You must compare before and after.

### 5) What to measure
Your experiments should measure metrics appropriate for your application. At minimum include:
wall-clock execution time; speedup; parallel efficiency where appropriate; resource configuration used.

Other useful metrics include: throughput; latency; CPU utilization; GPU utilization; memory use; memory
bandwidth; communication time; I/O time; MPI communication overhead; time spent transferring CPU ↔ GPU
data; application-specific metrics such as iterations/s, images/s, simulations/s or time-to-solution.

Use Slurm information such as `squeue`, `sacct`, `scontrol`, `sstat` when useful.

### 6) Profiling and bottleneck analysis
Your group must investigate why the application performs as it does. Use at least one appropriate
profiling or performance-analysis tool if available. Possible examples:
- **CPU:** perf; LIKWID; PAPI; compiler profiling tools; application instrumentation
- **GPU:** NVIDIA Nsight Systems; NVIDIA Nsight Compute; nvidia-smi; framework profiling tools such as PyTorch Profiler
- **I/O / distributed applications:** application timers; MPI timers; HDF5 / ADIOS2 statistics; I/O monitoring tools

Identify at least one important bottleneck. Examples: computation; memory bandwidth; cache behavior;
communication; synchronization; load imbalance; GPU occupancy; CPU-GPU transfers; I/O; data loading.

Explain the evidence supporting your conclusion.

### 7) Slurm requirements
All significant computational runs must be submitted through Slurm. You do not need to specify an account
or QoS manually.

Example CPU job:
```bash
#!/bin/bash
#SBATCH --job-name=my-hpc-app
#SBATCH --output=results/job_%j.out
#SBATCH --time=00:10:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=4G

./my_application
```

For OpenMP:
```bash
export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK
./my_openmp_application
```

For MPI, use the MPI environment provided on the cluster and launch applications through Slurm, normally
using srun. Example conceptually:
```bash
#SBATCH --nodes=2
#SBATCH --ntasks-per-node=4

module load OpenMPI/4.1.5-GCC-12.3.0

srun ./my_mpi_application
```

For GPU workloads, request GPU resources explicitly. Example:
```bash
#!/bin/bash
#SBATCH --job-name=gpu-test
#SBATCH --partition=gpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=00:10:00
#SBATCH --output=results/gpu_%j.out

# load the required CUDA / application environment

./my_gpu_application
```

GPU resources are limited and shared. Keep experiments reasonably short and request only the resources you need.

### 8) Reproducibility
Another group should be able to reproduce your main result. Record: Git commit/tag; compiler; compiler
flags; libraries; module versions; Python/package versions when relevant; random seeds when relevant;
Slurm resource requests; dataset/input; exact command line; important environment variables.

Create `REPRODUCE.md` with the commands required to reproduce your main experiments.

### 9) Technical report
Submit a 5–7 page technical report, figures included. Suggested structure:
1. **Problem and motivation** — What are you computing and why is it computationally interesting?
2. **Application architecture** — Describe the algorithm and important components.
3. **HPC implementation** — Explain the HPC technologies used.
4. **Experimental methodology** — Explain the cluster resources, configurations and measurements.
5. **Results** — Present performance data and plots.
6. **Bottleneck analysis** — Explain what limits performance.
7. **Optimization** — Describe what you changed and the measured effect.
8. **Technology exploration** — Include your technology matrix and discuss additional technologies tested.
9. **Conclusions** — What worked? What did not? What would you do next?

Do not simply show graphs. Interpret them.

### 10) EuroHPC scale-up plan
Prepare a short 1–2 page scale-up plan. Assume that your application could now be moved from our teaching
cluster to a larger EuroHPC supercomputer. Explain: why a larger HPC system would help; the type of
EuroHPC system you would target; CPU and/or GPU requirements; approximate number of nodes; memory
requirements; expected run duration; number of experiments; software requirements; expected scaling
challenges; support you might need; estimated compute-resource request.

Example resource estimate:
```
8 nodes × 2 hours/run × 20 runs
= 320 node-hours
```
The purpose is not to predict the exact resource requirement but to justify it logically using evidence
from your experiments.

### 11) Final presentation
Each group will give a 5-minute presentation using approximately 5 slides. Suggested structure:
1. Problem and application
2. HPC architecture and technologies
3. Performance/scaling results
4. Bottleneck and optimization
5. Lessons learned + EuroHPC scale-up

Focus on results and interpretation rather than implementation details.

### 12) Suggested project workflow
- **Stage 1 – Select the project.** Choose the application and define: problem; expected computational
  challenge; success metric; planned HPC technologies. Submit a short project description before the
  indicated milestone.
- **Stage 2 – Build the baseline.** Get the application working correctly on a single resource
  configuration. Measure the baseline.
- **Stage 3 – Parallelize.** Add your first HPC approach (OpenMP; MPI; CUDA; OpenACC; distributed framework).
- **Stage 4 – Add a second HPC approach.** E.g. MPI + OpenMP; MPI + CUDA; MPI + OpenACC; OpenMP + CUDA;
  PyTorch + CUDA; PETSc + MPI.
- **Stage 5 – Explore another technology.** Try at least one additional technology and record the outcome.
- **Stage 6 – Measure and profile.** Run systematic experiments and identify bottlenecks.
- **Stage 7 – Optimize.** Implement one meaningful optimization.
- **Stage 8 – Analyse and communicate.** Prepare your report, repository, EuroHPC scale-up plan and presentation.

### 13–15) Project ideas (summary)
Scientific computing (CFD, heat diffusion/stencil, molecular dynamics, sparse solvers, **Monte Carlo incl.
financial simulation**, N-body); AI/data-intensive (image classification, distributed inference, matrix
multiplication, graph analytics, data processing pipelines); other ideas incl. **computational finance**,
optimization, numerical methods. Own topics should be discussed with the instructor early.

### 16) Indicative milestones
Exact dates will be communicated through Blackboard.
- **Milestone 1** — Project idea + approximately 200-word description (application; motivation; intended
  HPC approaches; expected experiments)
- **Milestone 2** — Working baseline. Application runs through Slurm.
- **Milestone 3** — Parallel version. At least one HPC technology implemented.
- **Milestone 4** — Second HPC approach + initial measurements
- **Milestone 5** — Scaling, profiling and optimization
- **Final** — Submit: repository; technical report; EuroHPC scale-up plan; final slides.

### Submission questions

**Question 1 — Part 1: HPC Group Project Proposal.** Short proposal (~200 words) explaining what the group
plans to develop. Must include: project title and group members; application or computational problem
selected; main objectives and expected computational challenges; HPC technologies (MPI, OpenMP, CUDA,
OpenACC or relevant HPC libraries); planned experiments, including baseline, parallel performance and
scalability measurements; expected results and how success will be evaluated. Upload one PDF named
`GroupXX_Part1_Proposal.pdf`. Answer field: "Part 1 PDF attached." Complete before Session 11.
*Our answer: "Part 1 PDF attached. (Updated Version)"*

**Question 2 — Part 2: Final HPC Group Project.** Submit the completed project, demonstrating how you
implemented, parallelized, measured and optimized your HPC application. The final PDF must include:
- **Problem and application:** objectives, architecture and computational approach.
- **HPC implementation:** technologies used, parallelization strategy and Slurm execution.
- **Experimental methodology:** hardware, configurations, datasets and measurement procedures.
- **Performance results:** execution times, speedup, parallel efficiency and scaling graphs.
- **Profiling and optimization:** identified bottlenecks, improvements and before/after comparisons.
- **Technology comparison:** at least two HPC approaches used and one additional technology explored,
  including unsuccessful experiments where relevant.
- **Reproducibility:** repository link, source code, configuration, Slurm scripts and instructions to
  reproduce the results.
- **EuroHPC scale-up plan:** 1–2 pages explaining how the application could run on a larger EuroHPC
  supercomputer, including estimated resources and scaling challenges.
- **Conclusions:** main findings, limitations and lessons learned.

The technical report should be approximately 5–7 pages, plus the EuroHPC scale-up plan and any necessary
appendices. Include the final presentation slides in your repository. Upload one PDF named
`GroupXX_Part2_Final_Report.pdf`. Answer field: "Part 2 PDF attached." Ensure your repository is
accessible to the instructor.
