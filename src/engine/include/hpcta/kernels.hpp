#pragma once
// Per-backtest strategy kernels (ENGINE.md §4–5).
//
// next_state_c: the naive reference. One call recomputes the window of bar t from scratch (O(L) per
// bar). The summation order (sequential, oldest bar first) is the same as NumPy's axis-0 reductions,
// so the target states are bit-identical to the Python reference. It is templated on the price
// accessor, so the time-major (strided) and asset-major (contiguous) layouts run the same arithmetic.
//
// fast_states: Phase 4 "Opt 1", O(1) amortised per bar on an asset-major price row:
//   * rolling sums are updated incrementally with Neumaier compensation and recomputed exactly (in the
//     naive order) every L bars, so the drift is bounded and the refresh bars match the naive kernel
//     bit for bit;
//   * z-score sums are taken around a shift K (the mean at the last refresh) to avoid cancellation;
//   * Donchian max/min use monotonic deques (exact, so identical decisions).
// Not bit-identical in general: decisions can differ where an indicator sits within rounding error of
// a threshold (e.g. flat, forward-filled prices). The agreement rate is measured (ENGINE.md §9).

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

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

// Relative tie tolerance (ENGINE.md §5, strategies.TIE_EPS): an MA difference or a z-score standard
// deviation within kTieEps of the price level is rounding noise (flat / tick-quantised prices).
inline constexpr double kTieEps = 1e-10;

inline int8_t ma_signal(double fast, double slow) {
  const double d = fast - slow;
  return std::fabs(d) <= kTieEps * std::fabs(slow) ? 0 : sgn(d);
}

inline double zscore(double c, double m, double sd) { return sd > kTieEps * std::fabs(m) ? (c - m) / sd : 0.0; }

// State transitions shared by both kernels (given the indicator values).
inline int8_t zscore_step(double z, double k_in, double k_out, int8_t state) {
  if (state == 0) return z > k_in ? -1 : (z < -k_in ? 1 : 0);
  if (state == 1) return z > k_in ? -1 : (z >= -k_out ? 0 : 1);
  return z < -k_in ? 1 : (z <= k_out ? 0 : -1);
}

inline int8_t rsi_step(double rsi, double lo, double hi, int8_t state) {
  if (state == 0) return rsi < lo ? 1 : (rsi > hi ? -1 : 0);
  if (state == 1) return rsi >= 50.0 ? 0 : 1;
  return rsi <= 50.0 ? 0 : -1;
}

// Next target state for bar t, given the previous state. Only called on valid bars. C(k) = close at k.
template <class C>
inline int8_t next_state_c(const C& c, int64_t t, int32_t family, const double* p, int8_t state) {
  const double ct = c(t);
  switch (family) {
    case TSMOM: {
      const int64_t L = static_cast<int64_t>(p[0]);
      return sgn(ct - c(t - L));
    }
    case MA_CROSS: {
      const int64_t F = static_cast<int64_t>(p[0]), S = static_cast<int64_t>(p[1]);
      double sf = 0.0, ss = 0.0;
      for (int64_t k = t - F + 1; k <= t; ++k) sf += c(k);
      for (int64_t k = t - S + 1; k <= t; ++k) ss += c(k);
      return ma_signal(sf / static_cast<double>(F), ss / static_cast<double>(S));
    }
    case DONCHIAN: {
      const int64_t N = static_cast<int64_t>(p[0]);
      double hi = c(t - N), lo = hi;
      for (int64_t k = t - N + 1; k < t; ++k) {
        hi = std::max(hi, c(k));
        lo = std::min(lo, c(k));
      }
      return ct > hi ? 1 : (ct < lo ? -1 : state);
    }
    case ZSCORE_MR: {
      const int64_t L = static_cast<int64_t>(p[0]);
      double s = 0.0;
      for (int64_t k = t - L + 1; k <= t; ++k) s += c(k);
      const double m = s / static_cast<double>(L);
      double ss = 0.0;
      for (int64_t k = t - L + 1; k <= t; ++k) {
        const double d = c(k) - m;
        ss += d * d;
      }
      const double sd = std::sqrt(ss / static_cast<double>(L));
      return zscore_step(zscore(ct, m, sd), p[1], p[2], state);
    }
    case RSI_MR: {
      const int64_t N = static_cast<int64_t>(p[0]);
      double g = 0.0, l = 0.0;
      for (int64_t k = t - N + 1; k <= t; ++k) {
        const double d = c(k) - c(k - 1);
        g += std::max(d, 0.0);
        l += std::max(-d, 0.0);
      }
      g /= static_cast<double>(N);
      l /= static_cast<double>(N);
      const double den = g + l;
      return rsi_step(den > 0.0 ? 100.0 * g / den : 50.0, p[1], p[2], state);
    }
    default: return 0;
  }
}

inline int8_t next_state(const Panel& P, int64_t a, int64_t t, int32_t family, const double* p, int8_t state) {
  return next_state_c([&](int64_t k) { return P.c(k, a); }, t, family, p, state);
}

// --- fast kernel ------------------------------------------------------------------------------------

// Neumaier-compensated running sum.
struct CompSum {
  double s = 0.0, comp = 0.0;
  void reset(double v) { s = v; comp = 0.0; }
  void add(double x) {
    const double y = s + x;
    comp += std::fabs(s) >= std::fabs(x) ? (s - y) + x : (x - y) + s;
    s = y;
  }
  double value() const { return s + comp; }
};

// Monotonic deque over indices for a sliding max (Greater=true) or min.
template <bool Greater>
struct MonoDeque {
  std::vector<int64_t> q;
  size_t head = 0;
  void clear() { q.clear(); head = 0; }
  void push(const double* c, int64_t k) {
    while (q.size() > head && (Greater ? c[q.back()] <= c[k] : c[q.back()] >= c[k])) q.pop_back();
    q.push_back(k);
  }
  void expire(int64_t lo) {
    while (head < q.size() && q[head] < lo) ++head;
  }
  int64_t front() const { return q[head]; }
};

// Target states st[0..T) of one (variant, asset) on an asset-major close row c. Bars outside the valid
// range [first + warmup, last] get state 0 (as in the naive kernel).
inline void fast_states(const double* c, int64_t T, int64_t first, int64_t last, int32_t family, const double* p,
                        int8_t* st) {
  std::fill(st, st + T, int8_t{0});
  const int64_t t0 = std::max<int64_t>(first + warmup(family, p), 0);
  if (t0 > last) return;
  int8_t state = 0;
  switch (family) {
    case TSMOM: {
      const int64_t L = static_cast<int64_t>(p[0]);
      for (int64_t t = t0; t <= last; ++t) st[t] = sgn(c[t] - c[t - L]);
      return;
    }
    case MA_CROSS: {
      const int64_t F = static_cast<int64_t>(p[0]), S = static_cast<int64_t>(p[1]);
      CompSum sf, ss;
      int64_t rf = t0, rs = t0;  // next exact refresh
      for (int64_t t = t0; t <= last; ++t) {
        if (t == rf) {
          double v = 0.0;
          for (int64_t k = t - F + 1; k <= t; ++k) v += c[k];
          sf.reset(v);
          rf = t + F;
        } else {
          sf.add(c[t]);
          sf.add(-c[t - F]);
        }
        if (t == rs) {
          double v = 0.0;
          for (int64_t k = t - S + 1; k <= t; ++k) v += c[k];
          ss.reset(v);
          rs = t + S;
        } else {
          ss.add(c[t]);
          ss.add(-c[t - S]);
        }
        st[t] = ma_signal(sf.value() / static_cast<double>(F), ss.value() / static_cast<double>(S));
      }
      return;
    }
    case DONCHIAN: {
      const int64_t N = static_cast<int64_t>(p[0]);
      thread_local MonoDeque<true> hq;
      thread_local MonoDeque<false> lq;
      hq.clear();
      lq.clear();
      for (int64_t k = t0 - N; k < t0; ++k) {
        hq.push(c, k);
        lq.push(c, k);
      }
      for (int64_t t = t0; t <= last; ++t) {
        if (t > t0) {
          hq.push(c, t - 1);
          lq.push(c, t - 1);
        }
        hq.expire(t - N);
        lq.expire(t - N);
        const double hi = c[hq.front()], lo = c[lq.front()];
        state = c[t] > hi ? 1 : (c[t] < lo ? -1 : state);
        st[t] = state;
      }
      return;
    }
    case ZSCORE_MR: {
      const int64_t L = static_cast<int64_t>(p[0]);
      const double dL = static_cast<double>(L);
      CompSum s1, s2;
      double K = 0.0;
      int64_t r = t0;
      for (int64_t t = t0; t <= last; ++t) {
        double m, sd;
        if (t == r) {  // exact, in the naive order
          double s = 0.0;
          for (int64_t k = t - L + 1; k <= t; ++k) s += c[k];
          m = s / dL;
          double ss = 0.0, a1 = 0.0;
          for (int64_t k = t - L + 1; k <= t; ++k) {
            const double d = c[k] - m;
            ss += d * d;
            a1 += d;
          }
          sd = std::sqrt(ss / dL);
          K = m;
          s1.reset(a1);
          s2.reset(ss);
          r = t + L;
        } else {
          const double din = c[t] - K, dout = c[t - L] - K;
          s1.add(din);
          s1.add(-dout);
          s2.add(din * din);
          s2.add(-(dout * dout));
          const double mu = s1.value() / dL;
          m = K + mu;
          sd = std::sqrt(std::max(s2.value() / dL - mu * mu, 0.0));
        }
        state = zscore_step(zscore(c[t], m, sd), p[1], p[2], state);
        st[t] = state;
      }
      return;
    }
    case RSI_MR: {
      const int64_t N = static_cast<int64_t>(p[0]);
      const double dN = static_cast<double>(N);
      CompSum g, l;
      int64_t r = t0;
      for (int64_t t = t0; t <= last; ++t) {
        if (t == r) {
          double gs = 0.0, ls = 0.0;
          for (int64_t k = t - N + 1; k <= t; ++k) {
            const double d = c[k] - c[k - 1];
            gs += std::max(d, 0.0);
            ls += std::max(-d, 0.0);
          }
          g.reset(gs);
          l.reset(ls);
          r = t + N;
        } else {
          const double din = c[t] - c[t - 1], dout = c[t - N] - c[t - N - 1];
          g.add(std::max(din, 0.0));
          g.add(-std::max(dout, 0.0));
          l.add(std::max(-din, 0.0));
          l.add(-std::max(-dout, 0.0));
        }
        const double gm = g.value() / dN, lm = l.value() / dN, den = gm + lm;
        state = rsi_step(den > 0.0 ? 100.0 * gm / den : 50.0, p[1], p[2], state);
        st[t] = state;
      }
      return;
    }
    default: return;
  }
}

}  // namespace hpcta
