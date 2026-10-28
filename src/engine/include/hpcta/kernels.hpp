#pragma once
// Naive per-backtest strategy kernels (ENGINE.md §4–5).
//
// One call scans one (variant, asset) pair through time, recomputing every window from scratch
// (O(L) per bar). The summation order (sequential, oldest bar first) is the same as NumPy's
// axis-0 reductions, so the target states are bit-identical to the Python reference.

#include <algorithm>
#include <cmath>
#include <cstdint>

#include "hpcta/types.hpp"

namespace hpcta {

inline int64_t warmup(int32_t family, const double* p) {
  switch (family) {
    case TSMOM: return static_cast<int64_t>(p[0]);
    case MA_CROSS: return static_cast<int64_t>(p[1]) - 1;
    case DONCHIAN: return static_cast<int64_t>(p[0]);
    case ZSCORE_MR: return static_cast<int64_t>(p[0]) - 1;
    case RSI_MR: return static_cast<int64_t>(p[0]);
    default: return 0;
  }
}

inline int8_t sgn(double x) { return static_cast<int8_t>((x > 0.0) - (x < 0.0)); }

// Next target state for bar t, given the previous state. Only called on valid bars.
inline int8_t next_state(const Panel& P, int64_t a, int64_t t, int32_t family, const double* p,
                         int8_t state) {
  const double c = P.c(t, a);
  switch (family) {
    case TSMOM: {
      const int64_t L = static_cast<int64_t>(p[0]);
      return sgn(c - P.c(t - L, a));
    }
    case MA_CROSS: {
      const int64_t F = static_cast<int64_t>(p[0]), S = static_cast<int64_t>(p[1]);
      double sf = 0.0, ss = 0.0;
      for (int64_t k = t - F + 1; k <= t; ++k) sf += P.c(k, a);
      for (int64_t k = t - S + 1; k <= t; ++k) ss += P.c(k, a);
      return sgn(sf / static_cast<double>(F) - ss / static_cast<double>(S));
    }
    case DONCHIAN: {
      const int64_t N = static_cast<int64_t>(p[0]);
      double hi = P.c(t - N, a), lo = hi;
      for (int64_t k = t - N + 1; k < t; ++k) {
        hi = std::max(hi, P.c(k, a));
        lo = std::min(lo, P.c(k, a));
      }
      return c > hi ? 1 : (c < lo ? -1 : state);
    }
    case ZSCORE_MR: {
      const int64_t L = static_cast<int64_t>(p[0]);
      const double k_in = p[1], k_out = p[2];
      double s = 0.0;
      for (int64_t k = t - L + 1; k <= t; ++k) s += P.c(k, a);
      const double m = s / static_cast<double>(L);
      double ss = 0.0;
      for (int64_t k = t - L + 1; k <= t; ++k) {
        const double d = P.c(k, a) - m;
        ss += d * d;
      }
      const double sd = std::sqrt(ss / static_cast<double>(L));
      const double z = sd > 0.0 ? (c - m) / sd : 0.0;
      if (state == 0) return z > k_in ? -1 : (z < -k_in ? 1 : 0);
      if (state == 1) return z > k_in ? -1 : (z >= -k_out ? 0 : 1);
      return z < -k_in ? 1 : (z <= k_out ? 0 : -1);
    }
    case RSI_MR: {
      const int64_t N = static_cast<int64_t>(p[0]);
      const double lo = p[1], hi = p[2];
      double g = 0.0, l = 0.0;
      for (int64_t k = t - N + 1; k <= t; ++k) {
        const double d = P.c(k, a) - P.c(k - 1, a);
        g += std::max(d, 0.0);
        l += std::max(-d, 0.0);
      }
      g /= static_cast<double>(N);
      l /= static_cast<double>(N);
      const double den = g + l;
      const double rsi = den > 0.0 ? 100.0 * g / den : 50.0;
      if (state == 0) return rsi < lo ? 1 : (rsi > hi ? -1 : 0);
      if (state == 1) return rsi >= 50.0 ? 0 : 1;
      return rsi <= 50.0 ? 0 : -1;
    }
    default: return 0;
  }
}

}  // namespace hpcta
