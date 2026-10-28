#include "hpcta/sweep.hpp"

#include <omp.h>
#include <sched.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <stdexcept>

#include "hpcta/kernels.hpp"

namespace hpcta {
namespace {
using clk = std::chrono::steady_clock;
double secs(clk::time_point a, clk::time_point b) { return std::chrono::duration<double>(b - a).count(); }

int current_cpu() {
#ifdef __linux__
  return sched_getcpu();
#else
  return -1;
#endif
}

// Inputs shared by every variant, computed once (as in the reference).
struct Prepared {
  std::vector<double> x;      // [T, A] execution returns
  std::vector<double> denom;  // [T] portfolio denominators max(1, U[t-2])
  double cost = 0, borrow = 0;
  int64_t offset = 0, blen = 0;
};

Prepared prepare(const Panel& P, const VariantTable& vt, const RunConfig& cfg, Results& R) {
  const int64_t T = P.T, A = P.A, V = vt.size(), S = cfg.n_blocks;
  Prepared pp;
  pp.cost = cfg.cost_bps * 1e-4;
  pp.borrow = cfg.borrow_bps_annual * 1e-4 / P.periods_per_year;

  R.V = V; R.T = T; R.A = A; R.S = S;
  R.edges = block_edges(T, static_cast<int>(S));
  pp.offset = R.edges[0];
  pp.blen = R.edges[1] - R.edges[0];
  R.portfolio.assign(V * T, 0.0);
  R.bsum.assign(V * A * S, 0.0);
  R.bsq.assign(V * A * S, 0.0);
  R.bcount.assign(A * S, 0);

  const std::vector<double>& px = cfg.exec == Exec::NextOpen ? P.open : P.close;
  pp.x.assign(T * A, 0.0);
  for (int64_t t = 1; t < T; ++t)
    for (int64_t a = 0; a < A; ++a)
      if (t > P.first[a] && t <= P.last[a]) pp.x[t * A + a] = px[t * A + a] / px[(t - 1) * A + a] - 1.0;
  pp.denom.assign(T, 1.0);
  for (int64_t t = 2; t < T; ++t) {
    int64_t u = 0;
    for (int64_t a = 0; a < A; ++a) u += P.mask[(t - 2) * A + a];
    pp.denom[t] = std::max<double>(1.0, static_cast<double>(u));
  }
  for (int64_t a = 0; a < A; ++a) {
    const int64_t lo = P.first[a] + 1, hi = std::min(P.last[a] + 2, T - 1);
    for (int64_t t = std::max(lo, pp.offset); t <= hi; ++t) R.bcount[a * S + (t - pp.offset) / pp.blen] += 1;
  }
  return pp;
}

// One variant over all assets: per-asset block statistics and the undivided portfolio row. Touches
// only rows owned by variant v, so variants can run concurrently.
void backtest_variant(const Panel& P, const VariantTable& vt, const Prepared& pp, int64_t v, Results& R) {
  const int64_t T = P.T, A = P.A, S = R.S;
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

      const double r = w2 * pp.x[t * A + a] - pp.cost * std::fabs(w2 - w3) - pp.borrow * std::max(-w2, 0.0);
      port[t] += r;
      if (t >= pp.offset) {
        const int64_t s = (t - pp.offset) / pp.blen;
        bs[s] += r;
        bq[s] += r * r;
      }
      w3 = w2; w2 = w1; w1 = w;
    }
  }
}

void set_schedule(const std::string& spec) {
  if (spec.empty()) return;
  const auto comma = spec.find(',');
  const std::string kind = spec.substr(0, comma);
  const int chunk = comma == std::string::npos ? 0 : std::stoi(spec.substr(comma + 1));
  omp_sched_t k;
  if (kind == "static") k = omp_sched_static;
  else if (kind == "dynamic") k = omp_sched_dynamic;
  else if (kind == "guided") k = omp_sched_guided;
  else if (kind == "auto") k = omp_sched_auto;
  else throw std::invalid_argument("--schedule must be static|dynamic|guided|auto[,chunk]");
  if (chunk < 0) throw std::invalid_argument("schedule chunk must be >= 0");
  omp_set_schedule(k, chunk);
}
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
  const int64_t V = vt.size(), T = P.T;
  Results R;
  const Prepared pp = prepare(P, vt, cfg, R);
  tm.variant_s.assign(V, 0.0);
  tm.variant_thread.assign(V, 0);
  const auto t1 = clk::now();

  ThreadStat st;
  st.cpu_start = current_cpu();
  for (int64_t v = 0; v < V; ++v) {
    const auto a = clk::now();
    backtest_variant(P, vt, pp, v, R);
    tm.variant_s[v] = secs(a, clk::now());
  }
  st.variants = V;
  st.cpu_end = current_cpu();
  const auto t2 = clk::now();
  st.busy_s = secs(t1, t2);
  tm.threads = {st};

  for (int64_t v = 0; v < V; ++v)
    for (int64_t t = 0; t < T; ++t) R.portfolio[v * T + t] /= pp.denom[t];
  const auto t3 = clk::now();
  tm.setup_s = secs(t0, t1);
  tm.compute_s = secs(t1, t2);
  tm.finalize_s = secs(t2, t3);
  return R;
}

Results run_sweep_omp(const Panel& P, const VariantTable& vt, const RunConfig& cfg, const OmpConfig& oc,
                      SweepTimings& tm) {
  if (oc.threads > 0) omp_set_num_threads(oc.threads);
  set_schedule(oc.schedule);

  const auto t0 = clk::now();
  const int64_t V = vt.size(), T = P.T;
  Results R;
  const Prepared pp = prepare(P, vt, cfg, R);
  tm.variant_s.assign(V, 0.0);
  tm.variant_thread.assign(V, -1);
  tm.threads.assign(omp_get_max_threads(), ThreadStat{});
  const auto t1 = clk::now();

#pragma omp parallel
  {
    const int tid = omp_get_thread_num();
    ThreadStat st;
    st.cpu_start = current_cpu();
    const auto tb = clk::now();
#pragma omp for schedule(runtime) nowait
    for (int64_t v = 0; v < V; ++v) {
      const auto a = clk::now();
      backtest_variant(P, vt, pp, v, R);
      tm.variant_s[v] = secs(a, clk::now());
      tm.variant_thread[v] = tid;
      ++st.variants;
    }
    st.busy_s = secs(tb, clk::now());
    st.cpu_end = current_cpu();
    tm.threads[tid] = st;
  }
  const auto t2 = clk::now();

#pragma omp parallel for schedule(static)
  for (int64_t v = 0; v < V; ++v)
    for (int64_t t = 0; t < T; ++t) R.portfolio[v * T + t] /= pp.denom[t];
  const auto t3 = clk::now();
  tm.setup_s = secs(t0, t1);
  tm.compute_s = secs(t1, t2);
  tm.finalize_s = secs(t2, t3);
  return R;
}

std::string omp_schedule_string() {
  omp_sched_t k;
  int chunk;
  omp_get_schedule(&k, &chunk);
  std::string s;
  switch (static_cast<int>(k) & 0x7fffffff) {  // strip the monotonic modifier bit
    case omp_sched_static: s = "static"; break;
    case omp_sched_dynamic: s = "dynamic"; break;
    case omp_sched_guided: s = "guided"; break;
    case omp_sched_auto: s = "auto"; break;
    default: s = "unknown";
  }
  return s + "," + std::to_string(chunk);
}

int omp_max_threads() { return omp_get_max_threads(); }

std::string omp_proc_bind_string() {
  switch (static_cast<int>(omp_get_proc_bind())) {  // numeric: "primary" was "master" before OpenMP 5.1
    case 0: return "false";
    case 1: return "true";
    case 2: return "primary";
    case 3: return "close";
    case 4: return "spread";
    default: return "unknown";
  }
}

}  // namespace hpcta
