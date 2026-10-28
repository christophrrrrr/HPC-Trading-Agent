# HPC Group Assignment — Requirements Reference

**Build, Parallelize, Measure and Optimize an HPC Application** · Group 06

This file contains the assignment brief. Part A is a checklist of every requirement in the brief, so we
can check the project against it at any time. Part B is the original text, lightly reformatted.
If a checklist item and the original text disagree, the original text is correct.

---

## Part A — Compliance checklist

Status: `[ ]` open · `[~]` in progress · `[x]` done. Add the evidence (a file path or job ID) next to each item when you tick it.

### A1. Core requirements (§1, §2, §4B)
- [ ] **R1** Build or adapt a realistic computational application
- [ ] **R2** Establish a serial / single-resource **baseline**
- [ ] **R3** Run **all significant workloads through Slurm** (`sbatch` / `srun`). Nothing heavy runs on the login node
- [ ] **R4** Make meaningful use of **at least two HPC approaches** (MPI, OpenMP, CUDA, OpenACC, HPC libraries/frameworks)
- [ ] **R5** Experiment with **at least one additional HPC technology** that is *not* part of the main implementation. A negative result is fine if we explain what we tried, what happened and why
- [ ] **R6** Demonstrate parallel execution
- [ ] **R7** Run on **more than one compute node** when appropriate for the technology
- [ ] **R8** Demonstrate reproducible execution
- [ ] **R9** Application runs correctly on the **SciTech cluster**

### A2. Experiments (§4C)
- [ ] **E1 Baseline**: measure the initial implementation (e.g. 1 core / 1 thread / 1 rank / unoptimized)
- [ ] **E2 Scaling**: vary resources (cores, threads, ranks, ranks × threads, 1 vs 2 nodes, CPU vs GPU, problem size…). Pick configurations that *explain* the behaviour
- [ ] **E3 Sensitivity**: vary **at least one** important application or system parameter
- [ ] **E4 Optimization**: at least one *meaningful* change, with a **before vs after** comparison

### A3. Metrics (§5)
- [ ] **M1** Wall-clock execution time
- [ ] **M2** Speedup
- [ ] **M3** Parallel efficiency (where appropriate)
- [ ] **M4** Resource configuration recorded for every run
- [ ] **M5** Extra metrics where useful (throughput, memory, bandwidth, comm time, I/O time, CPU↔GPU transfer, app-specific rates such as backtests/s)
- [ ] **M6** Use Slurm tooling (`squeue`, `sacct`, `scontrol`, `sstat`) where useful

### A4. Profiling & bottleneck (§6)
- [ ] **P1** Use at least one profiling / performance-analysis tool (perf, LIKWID, PAPI, Nsight, nvidia-smi, timers, MPI timers…)
- [ ] **P2** Identify **at least one important bottleneck**
- [ ] **P3** Present the **evidence** for the conclusion

### A5. Repository (§4A, §8)
- [ ] **G1** Structure: `src/ env/ slurm/ data/ results/ docs/ README.md`
- [ ] **G2** Source code
- [ ] **G3** Compilation / build instructions
- [ ] **G4** Slurm scripts
- [ ] **G5** Software / module versions
- [ ] **G6** Compiler flags
- [ ] **G7** Dependencies
- [ ] **G8** Small reproducible input data, plus scripts to obtain the large data (no large datasets in the repo)
- [ ] **G9** Scripts used to generate results (CSV, plots)
- [ ] **G10** Relevant job logs
- [ ] **G11** `REPRODUCE.md` with the exact commands to reproduce the main experiments
- [ ] **G12** For every reported result, record: Git commit/tag, compiler, flags, libraries, module versions, Python/package versions, random seeds, Slurm resource request, dataset/input, exact command line, important env vars
- [ ] **G13** Another group can reproduce our main result
- [ ] **G14** Repository is **accessible to the instructor** (repo is currently private, so add the instructor as a collaborator or make it public)
- [ ] **G15** Final presentation slides committed to the repo

### A6. Technical report (§3, §9) — 5–7 pages incl. figures
- [ ] 1. Problem and motivation
- [ ] 2. Application architecture
- [ ] 3. HPC implementation (technologies, parallelization strategy, Slurm execution)
- [ ] 4. Experimental methodology (hardware, configurations, datasets, measurement procedure)
- [ ] 5. Results (times, speedup, efficiency, scaling plots)
- [ ] 6. Bottleneck analysis
- [ ] 7. Optimization (before/after)
- [ ] 8. Technology exploration, **including the technology matrix table** (Technology · Tested · Used in final · Main observation)
- [ ] 9. Conclusions (findings, limitations, lessons learned, next steps)
- [ ] Reproducibility section (repo link, source, config, Slurm scripts, instructions). Required by the Q2 submission list
- [ ] **Interpret the graphs** instead of only showing them

### A7. EuroHPC scale-up plan (§10) — 1–2 pages
- [ ] Why a larger system helps
- [ ] Target EuroHPC system type
- [ ] CPU and/or GPU requirements
- [ ] Approximate number of nodes
- [ ] Memory requirements
- [ ] Expected run duration
- [ ] Number of experiments
- [ ] Software requirements
- [ ] Expected scaling challenges
- [ ] Support needed
- [ ] Estimated compute request (e.g. `8 nodes × 2 h × 20 runs = 320 node-hours`), **justified with evidence from our experiments**

### A8. Presentation (§11)
- [ ] ~5 slides, 5 minutes: problem & app · HPC architecture & tech · performance/scaling · bottleneck & optimization · lessons + EuroHPC
- [ ] Focus on results and interpretation, not implementation details

### A9. Submissions
| Part | File | Answer-field text | Status |
|---|---|---|---|
| Part 1 Proposal (~200 words) | `Group06_Part1_Proposal.pdf` | "Part 1 PDF attached." | ✅ Submitted (updated version) |
| Part 2 Final | `Group06_Part2_Final_Report.pdf` (report + EuroHPC plan + appendices, one PDF) | "Part 2 PDF attached." | ⬜ |

### A9b. Professor's verbal guidance (not in the written brief)
- [ ] **X1** The main focus of the grade is the **HPC part**, not the agent's trading results (feedback on the proposal)
- [ ] **X2** Document **what worked, what didn't, and how we changed and pivoted** → [`JOURNAL.md`](JOURNAL.md), summarised in report §8–9

### A10. Milestones (§16) — dates come from Blackboard
| # | Milestone | Date | Status |
|---|---|---|---|
| M1 | Project idea + ~200-word description | before Session 11 | ✅ |
| M2 | Working baseline, running through Slurm | TBD | ⬜ |
| M3 | Parallel version (≥1 HPC technology) | TBD | ⬜ |
| M4 | Second HPC approach + initial measurements | TBD | ⬜ |
| M5 | Scaling, profiling and optimization | TBD | ⬜ |
| Final | Repo + report + EuroHPC plan + slides | TBD | ⬜ |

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
