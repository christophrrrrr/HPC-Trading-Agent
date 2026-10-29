#include "hpcta/sweep.hpp"

#include <omp.h>
#include <sched.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <stdexcept>

#include "hpcta/kernels.hpp"

namespace hpcta {
namespace {
using clk = std::chrono::steady_clock;
double secs(clk::time_point a, clk::time_point b) { return std::chrono::duration<double>(b - a).count(); }

void init_results(Results& R, const Panel& P, const Prepared& pp, int64_t V) {
  R.V = V; R.T = P.T; R.A = P.A; R.S = pp.S;
  R.edges = pp.edges;
  R.bcount = pp.bcount;
  R.portfolio.assign(V * P.T, 0.0);
  R.bsum.assign(V * P.A * pp.S, 0.0);
  R.bsq.assign(V * P.A * pp.S, 0.0);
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

int current_cpu() {
#ifdef __linux__
  return sched_getcpu();
#else
  return -1;
#endif
}

std::vector<int64_t> block_edges(int64_t T, int S) {
  if (S < 2 || S % 2) throw std::invalid_argument("n_blocks must be even and >= 2");
  const int64_t b = T / S;
  if (b < 1) throw std::invalid_argument("fewer bars than blocks");
  const int64_t offset = T - S * b;
  std::vector<int64_t> e(S + 1);
  for (int s = 0; s <= S; ++s) e[s] = offset + b * s;
  return e;
}

Prepared prepare(const Panel& P, const RunConfig& cfg) {
  const int64_t T = P.T, A = P.A, S = cfg.n_blocks;
  Prepared pp;
  pp.S = S;
  pp.cost = cfg.cost_bps * 1e-4;
  pp.borrow = cfg.borrow_bps_annual * 1e-4 / P.periods_per_year;
  pp.edges = block_edges(T, static_cast<int>(S));
  pp.offset = pp.edges[0];
  pp.blen = pp.edges[1] - pp.edges[0];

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
  pp.bcount.assign(A * S, 0);
  for (int64_t a = 0; a < A; ++a) {
    const int64_t lo = P.first[a] + 1, hi = std::min(P.last[a] + 2, T - 1);
    for (int64_t t = std::max(lo, pp.offset); t <= hi; ++t) pp.bcount[a * S + (t - pp.offset) / pp.blen] += 1;
  }
  pp.kernel = cfg.kernel;
  if (cfg.kernel != Kernel::Naive) {  // one transpose per process: every (variant, asset) scan is contiguous
    pp.closeT.resize(A * T);
    pp.xT.resize(A * T);
    pp.maskT.resize(A * T);
    for (int64_t t = 0; t < T; ++t)
      for (int64_t a = 0; a < A; ++a) {
        pp.closeT[a * T + t] = P.close[t * A + a];
        pp.xT[a * T + t] = pp.x[t * A + a];
        pp.maskT[a * T + t] = P.mask[t * A + a];
      }
  }
  return pp;
}

void backtest_variant(const Panel& P, const VariantTable& vt, const Prepared& pp, int64_t v, double* port,
                      double* bs_all, double* bq_all) {
  const int64_t T = P.T, A = P.A, S = pp.S;
  const int32_t fam = vt.family[v], mode = vt.mode[v];
  const double* prm = vt.p(v);
  const int64_t wu = warmup(fam, prm);
  const bool asset_major = pp.kernel != Kernel::Naive;
  thread_local std::vector<int8_t> st;
  st.resize(T);
  std::fill(port, port + T, 0.0);
  std::fill(bs_all, bs_all + A * S, 0.0);
  std::fill(bq_all, bq_all + A * S, 0.0);
  for (int64_t a = 0; a < A; ++a) {
    const int64_t first = P.first[a], last = P.last[a];
    // 1. target states
    if (pp.kernel == Kernel::Fast) {
      fast_states(&pp.closeT[a * T], T, first, last, fam, prm, st.data());
    } else {
      int8_t state = 0;
      if (asset_major) {
        const double* c = &pp.closeT[a * T];
        const auto acc = [c](int64_t k) { return c[k]; };
        for (int64_t t = 0; t < T; ++t) {
          const bool valid = (t - first >= wu) && (t <= last);
          st[t] = state = valid ? next_state_c(acc, t, fam, prm, state) : 0;
        }
      } else {
        for (int64_t t = 0; t < T; ++t) {
          const bool valid = (t - first >= wu) && (t <= last);
          st[t] = state = valid ? next_state(P, a, t, fam, prm, state) : 0;
        }
      }
    }
    // 2. positions, returns, block statistics
    double* bs = bs_all + a * S;
    double* bq = bq_all + a * S;
    const double* xa = asset_major ? &pp.xT[a * T] : &pp.x[a];
    const uint8_t* ma = asset_major ? &pp.maskT[a * T] : &P.mask[a];
    const int64_t step = asset_major ? 1 : A;
    double w1 = 0.0, w2 = 0.0, w3 = 0.0;  // w[t-1], w[t-2], w[t-3]
    for (int64_t t = 0; t < T; ++t) {
      double w = static_cast<double>(st[t]);
      if (mode == LONG_ONLY) w = std::max(w, 0.0);
      if (!ma[t * step] || t >= last) w = 0.0;

      const double r = w2 * xa[t * step] - pp.cost * std::fabs(w2 - w3) - pp.borrow * std::max(-w2, 0.0);
      port[t] += r;
      if (t >= pp.offset) {
        const int64_t s = (t - pp.offset) / pp.blen;
        bs[s] += r;
        bq[s] += r * r;
      }
      w3 = w2; w2 = w1; w1 = w;
    }
  }
  for (int64_t t = 0; t < T; ++t) port[t] /= pp.denom[t];
}

Results run_sweep_serial(const Panel& P, const VariantTable& vt, const RunConfig& cfg, SweepTimings& tm) {
  const auto t0 = clk::now();
  const int64_t V = vt.size(), T = P.T, AS = P.A * cfg.n_blocks;
  const Prepared pp = prepare(P, cfg);
  Results R;
  init_results(R, P, pp, V);
  tm.variant_s.assign(V, 0.0);
  tm.variant_thread.assign(V, 0);
  const auto t1 = clk::now();

  ThreadStat st;
  st.cpu_start = current_cpu();
  for (int64_t v = 0; v < V; ++v) {
    const auto a = clk::now();
    backtest_variant(P, vt, pp, v, &R.portfolio[v * T], &R.bsum[v * AS], &R.bsq[v * AS]);
    tm.variant_s[v] = secs(a, clk::now());
  }
  st.variants = V;
  st.cpu_end = current_cpu();
  const auto t2 = clk::now();
  st.busy_s = secs(t1, t2);
  tm.threads = {st};
  tm.setup_s = secs(t0, t1);
  tm.compute_s = secs(t1, t2);
  return R;
}

void apply_omp_config(const OmpConfig& oc) {
  if (oc.threads > 0) omp_set_num_threads(oc.threads);
  set_schedule(oc.schedule);
}

Results run_sweep_omp(const Panel& P, const VariantTable& vt, const RunConfig& cfg, const OmpConfig& oc,
                      SweepTimings& tm) {
  apply_omp_config(oc);
  const auto t0 = clk::now();
  const int64_t V = vt.size(), T = P.T, AS = P.A * cfg.n_blocks;
  const Prepared pp = prepare(P, cfg);
  Results R;
  init_results(R, P, pp, V);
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
      backtest_variant(P, vt, pp, v, &R.portfolio[v * T], &R.bsum[v * AS], &R.bsq[v * AS]);
      tm.variant_s[v] = secs(a, clk::now());
      tm.variant_thread[v] = tid;
      ++st.variants;
    }
    st.busy_s = secs(tb, clk::now());
    st.cpu_end = current_cpu();
    tm.threads[tid] = st;
  }
  const auto t2 = clk::now();
  tm.setup_s = secs(t0, t1);
  tm.compute_s = secs(t1, t2);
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

VariantTable take_variants(const VariantTable& vt, int64_t n) {
  const int64_t V = vt.size();
  if (n > V) throw std::invalid_argument("--take " + std::to_string(n) + " exceeds the " + std::to_string(V) + " variants");
  if (n <= 0 || n == V) return vt;
  VariantTable out;
  for (int64_t i = 0; i < n; ++i) {
    const int64_t v = i * V / n;
    out.family.push_back(vt.family[v]);
    out.mode.push_back(vt.mode[v]);
    out.params.insert(out.params.end(), vt.p(v), vt.p(v) + 4);
  }
  return out;
}

uint64_t variant_hash(int64_t v, const double* port, int64_t T, const double* bs, const double* bq, int64_t AS) {
  uint64_t h = 1469598103934665603ULL ^ static_cast<uint64_t>(v);
  auto mix = [&](const double* p, int64_t n) {
    for (int64_t i = 0; i < n; ++i) {
      uint64_t w;
      std::memcpy(&w, p + i, sizeof w);
      h = (h ^ w) * 1099511628211ULL;
    }
  };
  mix(port, T);
  mix(bs, AS);
  mix(bq, AS);
  return h;
}

uint64_t results_hash(const Results& R) {
  const int64_t AS = R.A * R.S;
  uint64_t h = 0;
  for (int64_t v = 0; v < R.V; ++v)
    h += variant_hash(v, &R.portfolio[v * R.T], R.T, &R.bsum[v * AS], &R.bsq[v * AS], AS);
  return h;
}

std::string hex64(uint64_t h) {
  char buf[17];
  std::snprintf(buf, sizeof buf, "%016llx", static_cast<unsigned long long>(h));
  return buf;
}

}  // namespace hpcta
