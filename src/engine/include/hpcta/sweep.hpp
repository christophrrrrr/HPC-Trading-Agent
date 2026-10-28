#pragma once
// The backtest sweep (ENGINE.md §5–6).

#include "hpcta/types.hpp"

namespace hpcta {

struct SweepTimings {
  double setup_s = 0, compute_s = 0, finalize_s = 0;
};

// Serial reference loop order: for variant, for asset, scan time. Reads the time-major panel
// with stride A (deliberately unoptimised; this is the C++ baseline).
Results run_sweep_serial(const Panel& P, const VariantTable& vt, const RunConfig& cfg, SweepTimings& tm);

std::vector<int64_t> block_edges(int64_t T, int S);

}  // namespace hpcta
