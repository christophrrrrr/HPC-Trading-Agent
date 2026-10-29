#pragma once
// Core data structures (docs/design/ENGINE.md §2, §3, §6).

#include <cstdint>
#include <string>
#include <vector>

namespace hpcta {

enum Family : int32_t { TSMOM = 0, MA_CROSS = 1, DONCHIAN = 2, ZSCORE_MR = 3, RSI_MR = 4 };
enum Mode : int32_t { LONG_SHORT = 0, LONG_ONLY = 1 };
enum class Exec { NextOpen, NextClose };

// Strategy kernel (Phase 4 optimizations, ENGINE.md §9):
//   Naive      - reference: time-major panel (stride A), every window recomputed (O(L) per bar)
//   Transposed - same arithmetic on asset-major copies (contiguous scans): bit-identical to Naive
//   Fast       - asset-major + O(1) rolling windows (compensated running sums, exact refresh every
//                L bars, monotonic deques for max/min): not bit-identical; checked by agreement rate
enum class Kernel { Naive, Transposed, Fast };

// Time-major [T, A] panel: element (t, a) lives at index t * A + a.
struct Panel {
  int64_t T = 0, A = 0;
  std::vector<double> close, open;  // NaN outside [first, last]
  std::vector<uint8_t> mask;        // 1 = may hold a position after the decision at t
  std::vector<int64_t> first, last;
  double periods_per_year = 252.0;

  double c(int64_t t, int64_t a) const { return close[t * A + a]; }
};

struct VariantTable {
  std::vector<int32_t> family;
  std::vector<double> params;  // [V, 4]
  std::vector<int32_t> mode;
  int64_t size() const { return static_cast<int64_t>(family.size()); }
  const double* p(int64_t v) const { return &params[v * 4]; }
};

struct RunConfig {
  Exec exec = Exec::NextOpen;
  double cost_bps = 5.0;
  double borrow_bps_annual = 25.0;
  int n_blocks = 16;
  Kernel kernel = Kernel::Naive;
};

struct Results {
  int64_t V = 0, T = 0, A = 0, S = 0;
  std::vector<double> portfolio;  // [V, T]
  std::vector<double> bsum, bsq;  // [V, A, S]
  std::vector<int64_t> bcount;    // [A, S]
  std::vector<int64_t> edges;     // [S + 1]
};

}  // namespace hpcta
