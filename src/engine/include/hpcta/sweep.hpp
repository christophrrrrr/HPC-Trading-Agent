#pragma once
// The backtest sweep (ENGINE.md §5–6).

#include <string>

#include "hpcta/types.hpp"

namespace hpcta {

// What one OpenMP thread did during the compute phase (load-imbalance evidence).
struct ThreadStat {
  int cpu_start = -1, cpu_end = -1;  // sched_getcpu() before and after the loop
  int64_t variants = 0;
  double busy_s = 0;  // from the start of the loop to the end of this thread's share
};

struct SweepTimings {
  double setup_s = 0, compute_s = 0, finalize_s = 0;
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

// Effective OpenMP settings as text ("dynamic,1", thread count, proc_bind) for the run metadata.
std::string omp_schedule_string();
int omp_max_threads();
std::string omp_proc_bind_string();

std::vector<int64_t> block_edges(int64_t T, int S);

}  // namespace hpcta
