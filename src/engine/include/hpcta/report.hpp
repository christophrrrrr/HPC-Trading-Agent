#pragma once
// Run-metadata fragments shared by the hpcta_sweep and hpcta_mpi apps.

#include <algorithm>
#include <stdexcept>
#include <string>

#include "hpcta/meta.hpp"
#include "hpcta/sweep.hpp"
#include "hpcta/types.hpp"

namespace hpcta {

inline const char* kernel_name(Kernel k) {
  return k == Kernel::Naive ? "naive" : (k == Kernel::Transposed ? "transposed" : "fast");
}

inline Kernel parse_kernel(const std::string& s) {
  if (s == "naive") return Kernel::Naive;
  if (s == "transposed") return Kernel::Transposed;
  if (s == "fast") return Kernel::Fast;
  throw std::invalid_argument("--kernel must be naive, transposed or fast");
}

inline Json params_json(const RunConfig& cfg) {
  Json p;
  p.str("exec", cfg.exec == Exec::NextOpen ? "next_open" : "next_close")
      .num("cost_bps", cfg.cost_bps)
      .num("borrow_bps_annual", cfg.borrow_bps_annual)
      .integer("n_blocks", cfg.n_blocks)
      .str("kernel", kernel_name(cfg.kernel));
  return p;
}

// OpenMP settings and per-thread load balance: imbalance = slowest thread's busy time / mean (1 = perfect).
inline Json threads_json(const std::vector<ThreadStat>& threads, bool omp) {
  double busy_max = 0, busy_sum = 0;
  std::vector<Json> per_thread;
  for (size_t i = 0; i < threads.size(); ++i) {
    const ThreadStat& s = threads[i];
    busy_max = std::max(busy_max, s.busy_s);
    busy_sum += s.busy_s;
    Json j;
    j.integer("thread", static_cast<long long>(i)).integer("cpu_start", s.cpu_start).integer("cpu_end", s.cpu_end)
        .integer("variants", s.variants).num("busy_s", s.busy_s);
    per_thread.push_back(j);
  }
  const double busy_mean = busy_sum / std::max<size_t>(threads.size(), 1);
  Json o;
  o.integer("threads", static_cast<long long>(threads.size()))
      .str("schedule", omp ? omp_schedule_string() : "serial")
      .str("proc_bind", omp ? omp_proc_bind_string() : "n/a")
      .num("busy_max_s", busy_max)
      .num("busy_mean_s", busy_mean)
      .num("imbalance", busy_mean > 0 ? busy_max / busy_mean : 1.0)
      .array("per_thread", per_thread);
  return o;
}

}  // namespace hpcta
