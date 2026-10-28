#include "hpcta/sweep.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <stdexcept>

#include "hpcta/kernels.hpp"

namespace hpcta {
namespace {
using clk = std::chrono::steady_clock;
double secs(clk::time_point a, clk::time_point b) { return std::chrono::duration<double>(b - a).count(); }
}  // namespace

std::vector<int64_t> block_edges(int64_t T, int S) {
  if (S < 2 || S % 2) throw std::invalid_argument("n_blocks must be even and >= 2");
  const int64_t b = T / S;
  if (b < 1) throw std::invalid_argument("fewer bars than blocks");
  const int64_t offset = T - S * b;
  std::vector<int64_t> e(S + 1);
  for (int s = 0; s <= S; ++s) e[s] = offset + b * s;
  return e;
}

Results run_sweep_serial(const Panel& P, const VariantTable& vt, const RunConfig& cfg, SweepTimings& tm) {
  const auto t0 = clk::now();
  const int64_t T = P.T, A = P.A, V = vt.size(), S = cfg.n_blocks;
  const double cost = cfg.cost_bps * 1e-4;
  const double borrow = cfg.borrow_bps_annual * 1e-4 / P.periods_per_year;

  Results R;
  R.V = V; R.T = T; R.A = A; R.S = S;
  R.edges = block_edges(T, static_cast<int>(S));
  const int64_t offset = R.edges[0], blen = R.edges[1] - R.edges[0];
  R.portfolio.assign(V * T, 0.0);
  R.bsum.assign(V * A * S, 0.0);
  R.bsq.assign(V * A * S, 0.0);
  R.bcount.assign(A * S, 0);

  // Execution returns x[t, a] and portfolio denominators, computed once (as in the reference).
  const std::vector<double>& px = cfg.exec == Exec::NextOpen ? P.open : P.close;
  std::vector<double> x(T * A, 0.0);
  for (int64_t t = 1; t < T; ++t)
    for (int64_t a = 0; a < A; ++a)
      if (t > P.first[a] && t <= P.last[a]) x[t * A + a] = px[t * A + a] / px[(t - 1) * A + a] - 1.0;
  std::vector<double> denom(T, 1.0);
  for (int64_t t = 2; t < T; ++t) {
    int64_t u = 0;
    for (int64_t a = 0; a < A; ++a) u += P.mask[(t - 2) * A + a];
    denom[t] = std::max<double>(1.0, static_cast<double>(u));
  }
  for (int64_t a = 0; a < A; ++a) {
    const int64_t lo = P.first[a] + 1, hi = std::min(P.last[a] + 2, T - 1);
    for (int64_t t = std::max(lo, offset); t <= hi; ++t) R.bcount[a * S + (t - offset) / blen] += 1;
  }
  const auto t1 = clk::now();

  for (int64_t v = 0; v < V; ++v) {
    const int32_t fam = vt.family[v], mode = vt.mode[v];
    const double* prm = vt.p(v);
    const int64_t wu = warmup(fam, prm);
    double* port = &R.portfolio[v * T];
    for (int64_t a = 0; a < A; ++a) {
      const int64_t first = P.first[a], last = P.last[a];
      double* bs = &R.bsum[(v * A + a) * S];
      double* bq = &R.bsq[(v * A + a) * S];
      int8_t state = 0;
      double w1 = 0.0, w2 = 0.0, w3 = 0.0;  // w[t-1], w[t-2], w[t-3]
      for (int64_t t = 0; t < T; ++t) {
        const bool valid = (t - first >= wu) && (t <= last);
        state = valid ? next_state(P, a, t, fam, prm, state) : 0;
        double w = static_cast<double>(state);
        if (mode == LONG_ONLY) w = std::max(w, 0.0);
        if (!P.mask[t * A + a] || t >= last) w = 0.0;

        const double r = w2 * x[t * A + a] - cost * std::fabs(w2 - w3) - borrow * std::max(-w2, 0.0);
        port[t] += r;
        if (t >= offset) {
          const int64_t s = (t - offset) / blen;
          bs[s] += r;
          bq[s] += r * r;
        }
        w3 = w2; w2 = w1; w1 = w;
      }
    }
  }
  const auto t2 = clk::now();

  for (int64_t v = 0; v < V; ++v)
    for (int64_t t = 0; t < T; ++t) R.portfolio[v * T + t] /= denom[t];
  const auto t3 = clk::now();
  tm.setup_s = secs(t0, t1);
  tm.compute_s = secs(t1, t2);
  tm.finalize_s = secs(t2, t3);
  return R;
}

}  // namespace hpcta
