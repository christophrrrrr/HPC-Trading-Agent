# SciTech cluster — facts and implications

Sources: probe jobs 25424 (julia) and 25426 (haskell), `probe_login.txt`, `sacctmgr`, and the login MOTD
(2026-10-28). Raw outputs are in this folder. GPU probes are still to come (jobs 25425/25427, queued
because the GPUs are busy).

## Access
- Gateway `colossus` (`ssh.iesci.tech` = 90.166.9.105): **gateway only**. No home directory, no shell, so
  key login is impossible there and it always needs a password. Login node **`rust`** (10.205.20.10)
  accepts our key.
- From Christoph's PC: `ssh scitech` (see `~/.ssh/config`). For non-interactive tooling there is a
  wrapper, `~/.ssh/sci` (gateway password via askpass).
- `rust`: 4 vCPU VM, 31 GB RAM, Debian 13. Build there, but run nothing heavy.
- `/home`: 30 TB NFS (ZFS), shared, 23 TB free. No per-user quota visible. **Professor's rule: keep
  large datasets on our own machine.**
- Internet works from both the login and compute nodes (pypi reachable).
- Support: https://support.iesci.tech:8085

## ⚠ Limits for our account (QoS `student`, association `hpcclass`)
| Limit | Value |
|---|---|
| CPUs per user (all running jobs together) | **64** |
| GPUs per user | **1** |
| Running jobs per user | **4** |
| Submitted jobs per user | 8 |
| Wall time | partition limit (cpu 7 d, gpu 3 d, interactive 8 h) |

**Slurm counts hardware threads and allocates whole cores** (`CR_CORE_MEMORY`, `ThreadsPerCore=2`).
Requesting `--cpus-per-task=1` gives (and bills) one full core = 2 CPUs (verified: jobs 25428/25429,
`AllocCPUS=2`). So **64 CPUs = 32 physical cores**. The scaling range is 1 → 32 cores, then 64 threads
with SMT, on one node or split across both (e.g. 2 × 16 cores).

## Compute nodes (shared with all course groups) — they are *not* identical
| | **julia** | **haskell** |
|---|---|---|
| CPU | 2× AMD EPYC **9745** (Zen 5c "dense") | 2× AMD EPYC **9755** (Zen 5 "classic") |
| Cores / threads | 256 / 512 (SMT2) | 256 / 512 (SMT2) |
| L3 | 512 MB = 16 × 32 MB (**16 cores share each L3**) | 1 GB = 32 × 32 MB (**8 cores share each L3**) |
| L2 / L1d per core | 1 MB / 48 KB | 1 MB / 48 KB |
| NUMA | 2 nodes (one per socket, NPS1). Node 0 = CPUs 0–127 + 256–383 | same |
| RAM | ~502 GiB | ~440 GiB (471 GB to Slurm) |
| GPU | 1× `rtx6000bb` (details TBC) | 2× RTX 6000 Ada 48 GB |
| ISA | AVX-512 (incl. VNNI, BF16), AVX2, FMA | same |
| Network | bonded Ethernet (`bond0`) | bonded Ethernet (4 NICs) |

- **No InfiniBand.** MPI between the nodes runs over TCP/Ethernet, so inter-node latency and bandwidth will
  be poor. That is worth measuring (OSU benchmarks) and contrasting with MN5's NDR200 InfiniBand.
- **ConstrainCores is enforced.** A job sees exactly the CPUs it requested.

## Software
- **Batch scripts must use `#!/bin/bash -l`**. Otherwise the `module` command is missing (verified).
- EESSI 2023.06 modules (relevant ones):
  - `foss/2023b` = GCC 13.2 + OpenMPI 4.1.6 + OpenBLAS/FFTW/ScaLAPACK (also 2022b, 2023a)
  - `HDF5/1.14.3-gompi-2023b` (MPI-enabled build), `CMake/3.27.6-GCCcore-13.2.0`
  - `OSU-Micro-Benchmarks/7.2-gompi-2023b`, `hwloc`, `numactl`
  - `PAPI/7.1.0` (probably blocked, see below), **`Valgrind/3.23.0`** (cachegrind/callgrind work without perf)
  - `Python/3.11.5`, `SciPy-bundle/2023.11-gfbf-2023b`
- Local modules: `hpc-course-cuda/12.8.1`, **`nvhpc/25.7`** (OpenACC), `pytorch/2.8.0`.
- System: `/usr/bin/gcc` (Debian 13), system OpenMPI 5.0.7 **on haskell only** (not julia). That is a trap,
  so we always use the EESSI toolchain. **Apptainer/Singularity is installed**, which gives MN5 parity.
- GCC 13.2 doesn't know `znver5`. Use `-march=znver4` (it covers the AVX-512 set) or `-march=native`.

## ⚠ Profiling restrictions
- `perf`, LIKWID, `nsys` and `ncu` are **not installed** on the compute nodes, and
  **`perf_event_paranoid = 4`**, which blocks hardware counters for normal users. PAPI is therefore
  probably unusable as well (to verify).
- Available: application timers (our own instrumentation), Valgrind cachegrind/callgrind (simulated
  caches, on small problems), gprof (`-pg`), OSU MPI benchmarks, a STREAM-style bandwidth benchmark we
  write ourselves (gives the roofline ceiling), `sacct`/`sstat`, and Nsight on the GPU (to verify inside
  the CUDA/NVHPC modules).
- Action: ask support whether `perf` can be enabled (paranoid ≤ 2) on the compute nodes.

## Implications for the project
1. **Scaling experiments use 1 → 2 → 4 → 8 → 16 → 32 cores, then 64 hardware threads (SMT)**, the
   assignment's example series. For more cores we would need to ask the professor for a temporary QoS raise.
2. **Placement experiments matter at 64 cores**:
   - all on one socket vs split across both NUMA nodes;
   - packed onto few L3s vs spread;
   - SMT on vs off.

   This is where bandwidth and cache limits will appear.
3. **The heterogeneous nodes give a free experiment.** Same code on Zen 5c (2 MB L3 per core) vs Zen 5
   (4 MB L3 per core). They also create a load-balance trap for 2-node runs: static splitting across a
   fast and a slow node, compared with dynamic balancing.
4. **2-node MPI runs over Ethernet.** The communication cost of distributed CSCV reductions will be
   visible, which is a good bottleneck candidate. We measure it with OSU before blaming it.
5. **Shared nodes cause measurement noise.** We run ≥ 3–5 repetitions per configuration, report the
   median ± spread, and log node load at job start.
6. **GPU: one at a time** (the QoS allows 1 GPU per user). Multi-GPU experiments would need a QoS
   exception. Compare RTX 6000 Ada vs Blackwell one GPU at a time. The kernels run in float32.
7. **Profiling without hardware counters.** The bottleneck evidence comes from timers, scaling shape,
   measured bandwidth vs a roofline ceiling, and cachegrind. If support enables perf, we add counters.
