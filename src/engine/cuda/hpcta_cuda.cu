// hpcta_cuda: the backtest sweep on one GPU (Phase 4, R5 "additional technology").
//
//   hpcta_cuda --data D.h5 --variants V.h5 [--out R.h5|none] [--precision float|double] [--block 128]
//              [--reps 1] [--timing-json T.json] [--exec ...] [--cost-bps 5] [--borrow-bps 25] [--blocks 16]
//
// Mapping: one thread per (variant, asset); grid = (ceil(A / block), V), so a thread block shares one
// variant (no divergence between strategy families inside a warp) and the 32 lanes of a warp hold 32
// neighbouring assets. The panel stays **time-major** [T, A] on the GPU: at each bar the warp reads 32
// consecutive prices, i.e. one coalesced transaction (the CPU prefers asset-major for the opposite reason).
// Windows are O(1) (running sums, refreshed exactly every L bars); Donchian max/min recompute their
// window (no per-thread deque on the GPU). Portfolio returns: warp-shuffle reduction per bar, then one
// double atomicAdd per warp and bar. Block statistics are accumulated per thread and written once.
// Precision: float32 (default, D14: workstation GPUs have weak FP64) or float64. Results are compared
// with the CPU reference by agreement (python -m hpcta compare), not bit for bit (atomics reorder sums).

#include <cuda_runtime.h>

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <stdexcept>
#include <string>
#include <vector>

#include "hpcta/h5io.hpp"
#include "hpcta/meta.hpp"
#include "hpcta/report.hpp"
#include "hpcta/sweep.hpp"

using namespace hpcta;

#define CUDA_CHECK(x)                                                                              \
  do {                                                                                             \
    cudaError_t e_ = (x);                                                                          \
    if (e_ != cudaSuccess) throw std::runtime_error(std::string(#x) + ": " + cudaGetErrorString(e_)); \
  } while (0)

namespace {
constexpr int kMaxBlocks = 32;  // CSCV blocks held per thread
constexpr double kTieEps = 1e-10;

template <class R>
__device__ __forceinline__ int sgn_d(R x) { return (x > R(0)) - (x < R(0)); }

template <class R>
__device__ __forceinline__ R warp_sum(R v) {
  for (int o = 16; o > 0; o >>= 1) v += __shfl_down_sync(0xffffffffu, v, o);
  return v;
}

struct Params {
  int T, A, V, S, offset, blen;
  double cost, borrow;
};

template <class R>
__global__ void sweep_kernel(Params P, const R* __restrict__ close, const R* __restrict__ x,
                             const uint8_t* __restrict__ mask, const long long* __restrict__ first,
                             const long long* __restrict__ last, const int* __restrict__ family,
                             const int* __restrict__ mode, const double* __restrict__ params,
                             double* __restrict__ port, double* __restrict__ bsum, double* __restrict__ bsq) {
  const int a = blockIdx.x * blockDim.x + threadIdx.x;
  const int v = blockIdx.y;
  const int lane = threadIdx.x & 31;
  const bool active = a < P.A;
  const int A = P.A;
  const int fam = family[v], md = mode[v];
  const double* p = params + 4 * v;
  const int L0 = static_cast<int>(p[0]), L1 = static_cast<int>(p[1]);
  const R k1 = static_cast<R>(p[1]), k2 = static_cast<R>(p[2]);
  int wu = 0;
  switch (fam) {
    case TSMOM: case DONCHIAN: case RSI_MR: wu = L0; break;
    case MA_CROSS: wu = L1 - 1; break;
    case ZSCORE_MR: wu = L0 - 1; break;
  }
  const long long f = active ? first[a] : 0, l = active ? last[a] : -1;
  const long long t0 = f + wu;
  const R cost = static_cast<R>(P.cost), borrow = static_cast<R>(P.borrow);

  R bs[kMaxBlocks], bq[kMaxBlocks];
  for (int s = 0; s < P.S; ++s) bs[s] = bq[s] = R(0);
  R s1 = 0, s2 = 0, g = 0, lo_ = 0, K = 0;  // running window sums (meaning depends on the family)
  long long r1 = t0, r2 = t0;               // next exact refresh
  int state = 0;
  R w1 = 0, w2 = 0, w3 = 0;
  auto c = [&](long long k) { return close[k * A + a]; };

  for (int t = 0; t < P.T; ++t) {
    R r = 0;
    if (active) {
      if (t >= t0 && t <= l) {
        switch (fam) {
          case TSMOM: state = sgn_d(c(t) - c(t - L0)); break;
          case MA_CROSS: {
            if (t == r1) { s1 = 0; for (long long k = t - L0 + 1; k <= t; ++k) s1 += c(k); r1 = t + L0; }
            else s1 += c(t) - c(t - L0);
            if (t == r2) { s2 = 0; for (long long k = t - L1 + 1; k <= t; ++k) s2 += c(k); r2 = t + L1; }
            else s2 += c(t) - c(t - L1);
            const R fast = s1 / R(L0), slow = s2 / R(L1), d = fast - slow;
            state = fabs(static_cast<double>(d)) <= kTieEps * fabs(static_cast<double>(slow)) ? 0 : sgn_d(d);
            break;
          }
          case DONCHIAN: {
            R hi = c(t - L0), lo = hi;
            for (long long k = t - L0 + 1; k < t; ++k) { hi = max(hi, c(k)); lo = min(lo, c(k)); }
            state = c(t) > hi ? 1 : (c(t) < lo ? -1 : state);
            break;
          }
          case ZSCORE_MR: {
            const R dL = R(L0);
            if (t == r1) {  // exact two-pass refresh, then shifted running sums around K
              R s = 0;
              for (long long k = t - L0 + 1; k <= t; ++k) s += c(k);
              K = s / dL;
              s1 = 0; s2 = 0;
              for (long long k = t - L0 + 1; k <= t; ++k) { const R d = c(k) - K; s1 += d; s2 += d * d; }
              r1 = t + L0;
            } else {
              const R din = c(t) - K, dout = c(t - L0) - K;
              s1 += din - dout;
              s2 += din * din - dout * dout;
            }
            const R mu = s1 / dL, m = K + mu;
            const R var = s2 / dL - mu * mu;
            const R sd = sqrt(var > R(0) ? var : R(0));
            const R z = static_cast<double>(sd) > kTieEps * fabs(static_cast<double>(m)) ? (c(t) - m) / sd : R(0);
            if (state == 0) state = z > k1 ? -1 : (z < -k1 ? 1 : 0);
            else if (state == 1) state = z > k1 ? -1 : (z >= -k2 ? 0 : 1);
            else state = z < -k1 ? 1 : (z <= k2 ? 0 : -1);
            break;
          }
          case RSI_MR: {
            if (t == r1) {
              g = 0; lo_ = 0;
              for (long long k = t - L0 + 1; k <= t; ++k) {
                const R d = c(k) - c(k - 1);
                g += max(d, R(0));
                lo_ += max(-d, R(0));
              }
              r1 = t + L0;
            } else {
              const R din = c(t) - c(t - 1), dout = c(t - L0) - c(t - L0 - 1);
              g += max(din, R(0)) - max(dout, R(0));
              lo_ += max(-din, R(0)) - max(-dout, R(0));
            }
            const R gm = g / R(L0), lm = lo_ / R(L0), den = gm + lm;
            const R rsi = den > R(0) ? R(100) * gm / den : R(50);
            if (state == 0) state = rsi < k1 ? 1 : (rsi > k2 ? -1 : 0);
            else if (state == 1) state = rsi >= R(50) ? 0 : 1;
            else state = rsi <= R(50) ? 0 : -1;
            break;
          }
        }
      } else {
        state = 0;
      }
      R w = static_cast<R>(state);
      if (md == LONG_ONLY) w = max(w, R(0));
      if (!mask[static_cast<long long>(t) * A + a] || t >= l) w = 0;
      r = w2 * x[static_cast<long long>(t) * A + a] - cost * fabs(w2 - w3) - borrow * max(-w2, R(0));
      if (t >= P.offset) {
        const int s = (t - P.offset) / P.blen;
        bs[s] += r;
        bq[s] += r * r;
      }
      w3 = w2; w2 = w1; w1 = w;
    }
    const R sum = warp_sum(r);
    if (lane == 0 && sum != R(0)) atomicAdd(&port[static_cast<long long>(v) * P.T + t], static_cast<double>(sum));
  }
  if (active) {
    const long long base = (static_cast<long long>(v) * A + a) * P.S;
    for (int s = 0; s < P.S; ++s) {
      bsum[base + s] = static_cast<double>(bs[s]);
      bsq[base + s] = static_cast<double>(bq[s]);
    }
  }
}

struct Args {
  std::string data, variants, out = "none", timing_json, precision = "float";
  int block = 128, reps = 1;
  RunConfig cfg;
};

Args parse(int argc, char** argv) {
  Args a;
  for (int i = 1; i < argc; ++i) {
    std::string k = argv[i];
    auto val = [&]() -> std::string {
      if (i + 1 >= argc) throw std::invalid_argument("missing value for " + k);
      return argv[++i];
    };
    if (k == "--data") a.data = val();
    else if (k == "--variants") a.variants = val();
    else if (k == "--out") a.out = val();
    else if (k == "--timing-json") a.timing_json = val();
    else if (k == "--precision") a.precision = val();
    else if (k == "--block") a.block = std::stoi(val());
    else if (k == "--reps") a.reps = std::stoi(val());
    else if (k == "--cost-bps") a.cfg.cost_bps = std::stod(val());
    else if (k == "--borrow-bps") a.cfg.borrow_bps_annual = std::stod(val());
    else if (k == "--blocks") a.cfg.n_blocks = std::stoi(val());
    else if (k == "--exec") {
      std::string e = val();
      if (e == "next_open") a.cfg.exec = Exec::NextOpen;
      else if (e == "next_close") a.cfg.exec = Exec::NextClose;
      else throw std::invalid_argument("--exec must be next_open or next_close");
    } else if (k == "-h" || k == "--help") {
      std::puts("usage: hpcta_cuda --data D.h5 --variants V.h5 [--out R.h5|none] [--precision float|double] "
                "[--block 128] [--reps 1] [--timing-json T.json] [--exec ...] [--cost-bps 5] [--borrow-bps 25] "
                "[--blocks 16]");
      std::exit(0);
    } else throw std::invalid_argument("unknown argument " + k);
  }
  if (a.data.empty() || a.variants.empty()) throw std::invalid_argument("--data and --variants are required");
  if (a.precision != "float" && a.precision != "double") throw std::invalid_argument("--precision float|double");
  if (a.cfg.n_blocks > kMaxBlocks) throw std::invalid_argument("--blocks must be <= 32 on the GPU");
  return a;
}

template <class T>
T* to_device(const std::vector<T>& h) {
  T* d = nullptr;
  CUDA_CHECK(cudaMalloc(&d, sizeof(T) * std::max<size_t>(h.size(), 1)));
  CUDA_CHECK(cudaMemcpy(d, h.data(), sizeof(T) * h.size(), cudaMemcpyHostToDevice));
  return d;
}

struct GpuTimes {
  double h2d_s = 0, kernel_s = 0, d2h_s = 0;
};

template <class R>
GpuTimes run(const Panel& P, const VariantTable& vt, const Prepared& pp, int block, Results& Rz) {
  using clk = std::chrono::steady_clock;
  auto secs = [](clk::time_point a, clk::time_point b) { return std::chrono::duration<double>(b - a).count(); };
  const int64_t T = P.T, A = P.A, V = vt.size(), S = pp.S;
  GpuTimes gt;
  const auto h0 = clk::now();
  std::vector<R> close(P.close.begin(), P.close.end()), x(pp.x.begin(), pp.x.end());
  std::vector<long long> first(P.first.begin(), P.first.end()), last(P.last.begin(), P.last.end());
  R* d_close = to_device(close);
  R* d_x = to_device(x);
  uint8_t* d_mask = to_device(P.mask);
  long long* d_first = to_device(first);
  long long* d_last = to_device(last);
  int* d_fam = to_device(vt.family);
  int* d_mode = to_device(vt.mode);
  double* d_par = to_device(vt.params);
  double *d_port, *d_bs, *d_bq;
  CUDA_CHECK(cudaMalloc(&d_port, sizeof(double) * V * T));
  CUDA_CHECK(cudaMalloc(&d_bs, sizeof(double) * V * A * S));
  CUDA_CHECK(cudaMalloc(&d_bq, sizeof(double) * V * A * S));
  CUDA_CHECK(cudaMemset(d_port, 0, sizeof(double) * V * T));
  CUDA_CHECK(cudaDeviceSynchronize());
  const auto h1 = clk::now();

  Params prm{static_cast<int>(T), static_cast<int>(A), static_cast<int>(V), static_cast<int>(S),
             static_cast<int>(pp.offset), static_cast<int>(pp.blen), pp.cost, pp.borrow};
  dim3 grid(static_cast<unsigned>((A + block - 1) / block), static_cast<unsigned>(V));
  cudaEvent_t e0, e1;
  CUDA_CHECK(cudaEventCreate(&e0));
  CUDA_CHECK(cudaEventCreate(&e1));
  CUDA_CHECK(cudaEventRecord(e0));
  sweep_kernel<R><<<grid, block>>>(prm, d_close, d_x, d_mask, d_first, d_last, d_fam, d_mode, d_par, d_port, d_bs, d_bq);
  CUDA_CHECK(cudaGetLastError());
  CUDA_CHECK(cudaEventRecord(e1));
  CUDA_CHECK(cudaEventSynchronize(e1));
  float ms = 0;
  CUDA_CHECK(cudaEventElapsedTime(&ms, e0, e1));
  gt.kernel_s = ms / 1e3;

  const auto d0 = clk::now();
  Rz.V = V; Rz.T = T; Rz.A = A; Rz.S = S;
  Rz.edges = pp.edges;
  Rz.bcount = pp.bcount;
  Rz.portfolio.resize(V * T);
  Rz.bsum.resize(V * A * S);
  Rz.bsq.resize(V * A * S);
  CUDA_CHECK(cudaMemcpy(Rz.portfolio.data(), d_port, sizeof(double) * V * T, cudaMemcpyDeviceToHost));
  CUDA_CHECK(cudaMemcpy(Rz.bsum.data(), d_bs, sizeof(double) * V * A * S, cudaMemcpyDeviceToHost));
  CUDA_CHECK(cudaMemcpy(Rz.bsq.data(), d_bq, sizeof(double) * V * A * S, cudaMemcpyDeviceToHost));
  gt.d2h_s = secs(d0, clk::now());
  for (int64_t v = 0; v < V; ++v)
    for (int64_t t = 0; t < T; ++t) Rz.portfolio[v * T + t] /= pp.denom[t];
  gt.h2d_s = secs(h0, h1);
  for (void* ptr : {static_cast<void*>(d_close), static_cast<void*>(d_x), static_cast<void*>(d_mask),
                    static_cast<void*>(d_first), static_cast<void*>(d_last), static_cast<void*>(d_fam),
                    static_cast<void*>(d_mode), static_cast<void*>(d_par), static_cast<void*>(d_port),
                    static_cast<void*>(d_bs), static_cast<void*>(d_bq)})
    cudaFree(ptr);
  cudaEventDestroy(e0);
  cudaEventDestroy(e1);
  return gt;
}
}  // namespace

int main(int argc, char** argv) try {
  const Args a = parse(argc, argv);
  Json meta = common_metadata("cuda-" + a.precision, argc, argv);
  cudaDeviceProp prop{};
  CUDA_CHECK(cudaGetDeviceProperties(&prop, 0));
  CUDA_CHECK(cudaFree(nullptr));  // create the context outside the timed region

  const Panel P = load_panel(a.data);
  const VariantTable vt = load_variants(a.variants);
  const Prepared pp = prepare(P, a.cfg);
  Results R;
  std::vector<Json> reps;
  GpuTimes best{1e30, 1e30, 1e30};
  for (int rep = 0; rep < a.reps; ++rep) {
    const GpuTimes g = a.precision == "float" ? run<float>(P, vt, pp, a.block, R) : run<double>(P, vt, pp, a.block, R);
    Json j;
    j.num("h2d_s", g.h2d_s).num("kernel_s", g.kernel_s).num("d2h_s", g.d2h_s);
    reps.push_back(j);
    if (g.kernel_s < best.kernel_s) best = g;
  }
  const double backtests = static_cast<double>(vt.size()) * P.A;
  Json gpu, timings;
  gpu.str("name", prop.name).integer("sm", prop.major * 10 + prop.minor).integer("sms", prop.multiProcessorCount)
      .num("mem_gb", prop.totalGlobalMem / 1e9).integer("block", a.block).str("precision", a.precision)
      .array("reps", reps);
  timings.num("h2d_s", best.h2d_s).num("compute_s", best.kernel_s).num("d2h_s", best.d2h_s)
      .num("total_s", best.h2d_s + best.kernel_s + best.d2h_s);
  meta.str("engine", "cuda").object("params", params_json(a.cfg)).str("data", a.data).str("variants", a.variants)
      .integer("T", P.T).integer("A", P.A).integer("V", vt.size()).num("periods_per_year", P.periods_per_year)
      .num("backtests", backtests).object("timings", timings).object("gpu", gpu)
      .num("bar_updates_per_s", backtests * static_cast<double>(P.T) / best.kernel_s)
      .str("results_hash", hex64(results_hash(R))).boolean("results_written", a.out != "none")
      .str("finished", now_utc());
  const std::string js = meta.dump();
  if (a.out != "none") save_results(a.out, R, vt, js);
  if (!a.timing_json.empty()) std::ofstream(a.timing_json) << js << "\n";
  std::printf("cuda %s on %s: V=%lld A=%lld T=%lld kernel=%.3fs h2d=%.3fs d2h=%.3fs bar-updates/s=%.3e\n",
              a.precision.c_str(), prop.name, (long long)vt.size(), (long long)P.A, (long long)P.T, best.kernel_s,
              best.h2d_s, best.d2h_s, backtests * static_cast<double>(P.T) / best.kernel_s);
  return 0;
} catch (const std::exception& e) {
  std::fprintf(stderr, "hpcta_cuda: %s\n", e.what());
  return 1;
}
