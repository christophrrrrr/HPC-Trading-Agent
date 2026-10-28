# SciTech cluster — facts and implications

Source: manual exploration on 2026-10-28 (login MOTD, `sinfo`, `scontrol`, `srun` on julia, job 25412).
Items marked **TBC** are still to be confirmed by `slurm/probe_node.sbatch`.

## Access
```
ssh -J hpca38@ssh.iesci.tech hpca38@10.205.20.10      # or simply: ssh scitech  (see ~/.ssh/config)
```
- Jump host `ssh.iesci.tech` → login node **`rust`**: 4 vCPU KVM, 31 GB RAM, Debian 13, kernel 6.12.
  The login node is tiny, so builds are fine but nothing else is.
- Support tickets: https://support.iesci.tech:8085

## Compute nodes (2, shared by all course groups)
| Node | CPU | Cores | RAM to Slurm | GPUs |
|---|---|---|---|---|
| **julia** | 2× AMD EPYC 9745 (Zen 5c "Turin Dense", 128 cores/socket) | 256 physical / **512 HW threads** (SMT2) | 515,002 MB (~502 GiB) | 1× `rtx6000bb` (TBC: RTX PRO 6000 Blackwell, 96 GB?) |
| **haskell** | TBC (2 sockets × 128 cores/socket) | 256 / 512 | 471 GB (after Oct-7 repair) | 2× RTX 6000 Ada (48 GB each) |
| *fortran* | new GPU node "coming soon" | – | – | – |

- **Partitions** (all overlap on the same two nodes): `cpu*` (default, 7 days), `gpu` (3 days),
  `interactive` (8 h).
- **ConstrainCores is enforced** (since 2026-10-07). A job sees exactly `--cpus-per-task` CPUs, so
  OpenMP and PyTorch thread pools size themselves correctly.
- Multi-GPU peer-to-peer on haskell was fixed at the same time (26 GB/s). `NCCL_P2P_DISABLE=1` must **not** be set.
- At 16:20 on 2026-10-28, other users held 28 + 22 of 512 CPUs. The nodes are **shared**.
- Inter-node interconnect: **TBC** (InfiniBand or Ethernet? This decides the MPI communication story).
- Internet from login/compute nodes: **TBC**.

## Software
- **EESSI 2023.06** stack via `/cvmfs` (EasyBuild toolchains `foss-2022b/2023a/2023b` = GCC 12–13 +
  OpenMPI 4.1.x + OpenBLAS/FFTW/ScaLAPACK). Also includes LightGBM, LLVM, Armadillo, …
- **Course / local modules** (`/data/software/modules`): `hpc-course-cuda/12.8.1`, **`nvhpc/25.7`**
  (nvc/nvc++, **OpenACC**, stdpar), **`pytorch/2.8.0`**.
- System: Python 3.11.4, `/usr/bin/mpicc` (system MPI, version TBC). `nvcc` and `nvidia-smi` are not on
  the login node's PATH.
- Profilers available: TBC (`perf`, `perf_event_paranoid`, LIKWID, `nsys`/`ncu` inside nvhpc/CUDA modules).

## Implications for the project
1. **Scaling range is 1 → 256 cores per node (512 with SMT), 1,024 hardware threads on 2 nodes.** That is
   far beyond the "1 → 128 cores" in the proposal. Strong-scaling curves go up to 256, then SMT, then
   2 nodes.
2. **Memory bandwidth and NUMA will dominate.** Each socket has 128 cores sharing 12 DDR5 channels, so a
   bandwidth-bound kernel will plateau long before 256 cores. Zen 5c groups 16 cores per CCD around a
   shared 32 MB L3 (8 CCDs per socket). Natural experiments:
   - thread pinning (`OMP_PROC_BIND`, `OMP_PLACES`);
   - first-touch allocation;
   - cache blocking sized to one L3;
   - **one MPI rank per NUMA domain or CCD × OpenMP inside**. This makes hybrid MPI + OpenMP worthwhile
     even within one node.
3. **Shared nodes cause measurement noise**, especially for bandwidth. Repeat every configuration (≥3–5),
   report the median and spread, log node load at job start, and run full-node benchmarks at quiet times.
   Ask whether short exclusive windows (`--exclusive`) are acceptable.
4. **GPUs come in two generations (Ada + Blackwell) plus multi-GPU on haskell.** That gives a CPU vs GPU vs
   GPU-generation comparison, and MPI + CUDA with one rank per GPU. These are workstation-class GPUs with
   weak FP64, so the GPU kernel runs in **float32**, and precision becomes a sensitivity experiment.
5. **OpenACC is cheap to add** through `nvhpc/25.7`. It becomes a second "additional technology".
6. **Storage policy (professor):** keep large datasets on our own machine, not the cluster. On the
   cluster we stage only compact, processed arrays for a run (target ≤ 5 GB) and delete them afterwards.
   Synthetic data is generated *inside the job* and needs no storage.
