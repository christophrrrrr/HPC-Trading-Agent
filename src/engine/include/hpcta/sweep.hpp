#pragma once
// The backtest sweep (ENGINE.md §5–6) and its single-node engines.

#include <string>

#include "hpcta/types.hpp"

namespace hpcta {

// Inputs shared by every variant, computed once per process (as in the reference).
struct Prepared {
  std::vector<double> x;        // [T, A] execution returns
  std::vector<double> denom;    // [T] portfolio denominators max(1, U[t-2])
  std::vector<int64_t> edges;   // [S + 1] CSCV block edges
  std::vector<int64_t> bcount;  // [A, S] returns per (asset, block)
  double cost = 0, borrow = 0;
  int64_t offset = 0, blen = 0, S = 0;
  Kernel kernel = Kernel::Naive;
  // Asset-major copies [A, T] for the Transposed and Fast kernels (empty for Naive).
  std::vector<double> closeT, xT;
  std::vector<uint8_t> maskT;
};

Prepared prepare(const Panel& P, const RunConfig& cfg);

// One variant over all assets. Writes (overwrites) only its own outputs: the portfolio row
// port[T] (already divided by the denominators) and the block statistics bs/bq[A, S]. The kernel
// shared by the serial, OpenMP and MPI engines, so they all produce the same bits.
void backtest_variant(const Panel& P, const VariantTable& vt, const Prepared& pp, int64_t v, double* port,
                      double* bs, double* bq);

// What one OpenMP thread did during the compute phase (load-imbalance evidence).
struct ThreadStat {
  int cpu_start = -1, cpu_end = -1;  // sched_getcpu() before and after the loop
  int64_t variants = 0;
  double busy_s = 0;  // from the start of the loop to the end of this thread's share
};

struct SweepTimings {
  double setup_s = 0, compute_s = 0;
  std::vector<ThreadStat> threads;      // one entry per thread (1 for the serial engine)
  std::vector<double> variant_s;        // [V] wall time of each variant (all assets)
  std::vector<int32_t> variant_thread;  // [V] thread that ran it
};

struct OmpConfig {
  int threads = 0;        // 0 = OpenMP default (OMP_NUM_THREADS)
  std::string schedule;   // "static", "dynamic,4", ...; empty = keep OMP_SCHEDULE / runtime default
};

// Serial loop order: for variant, for asset, scan time. Reads the time-major panel with stride A
// (deliberately unoptimised; this is the C++ baseline).
Results run_sweep_serial(const Panel& P, const VariantTable& vt, const RunConfig& cfg, SweepTimings& tm);

// Same per-variant kernel, variants distributed over OpenMP threads with schedule(runtime).
// Each variant writes only its own rows, so the results are bit-identical to the serial engine for
// any thread count and schedule.
Results run_sweep_omp(const Panel& P, const VariantTable& vt, const RunConfig& cfg, const OmpConfig& oc,
                      SweepTimings& tm);

// Applies an OmpConfig (thread count, schedule) to the OpenMP runtime.
void apply_omp_config(const OmpConfig& oc);

// Effective OpenMP settings as text ("dynamic,1", proc_bind) for the run metadata.
std::string omp_schedule_string();
std::string omp_proc_bind_string();
int current_cpu();

std::vector<int64_t> block_edges(int64_t T, int S);

// N variants at indices floor(i * V / N): an evenly strided, representative subset (weak scaling).
// N = 0 keeps all; N > V is an error.
VariantTable take_variants(const VariantTable& vt, int64_t n);

// Results hash: FNV-1a over each variant's output rows (seeded with the variant id), summed over
// variants mod 2^64. Order-independent, so MPI ranks can add their partial hashes. Equal hashes =
// bit-identical runs.
uint64_t variant_hash(int64_t v, const double* port, int64_t T, const double* bs, const double* bq, int64_t AS);
uint64_t results_hash(const Results& R);
std::string hex64(uint64_t h);

}  // namespace hpcta
