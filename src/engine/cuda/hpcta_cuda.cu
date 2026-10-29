// hpcta_cuda: the backtest sweep on one GPU (Phase 4, R5 "additional technology").
//
//   cuda-exec ./hpcta_cuda --bundle DIR --out DIR [--precision float|double] [--block 128] [--reps 3]
//
// Standalone: reads the raw problem bundle written by `python -m hpcta export-bundle` (src/hpcta/bundle.py)
// and writes raw outputs that `python -m hpcta import-bundle` turns into a standard results file. The GPU
// toolchains on SciTech (nvcc in an Apptainer image, NVHPC) live outside the EESSI stack, so this binary
// needs nothing but the CUDA runtime. Build: cuda-exec nvcc -O3 -std=c++17 --fmad=false -arch=native.
//
// Mapping: one thread per (variant, asset); grid = (ceil(A / block), V), so a thread block shares one
// variant (no divergence between strategy families inside a warp) and the 32 lanes of a warp hold 32
// neighbouring assets. The panel stays **time-major** [T, A] on the GPU: at each bar the warp reads 32
// consecutive prices, i.e. one coalesced transaction (the CPU prefers asset-major for the opposite reason).
// Windows are O(1) (running sums, refreshed exactly every L bars); Donchian max/min recompute their
// window (no per-thread deque on the GPU). Portfolio returns: warp-shuffle reduction per bar, then one
// double atomicAdd per warp and bar. Block statistics are accumulated per thread and written once.
// Precision: float32 (default, D14: workstation GPUs have weak FP64) or float64. --fmad=false keeps the
// CPU's no-contraction rule. Results are compared with the CPU by agreement, not bit for bit (atomics
// reorder the portfolio sums).

#include <cuda_runtime.h>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <fstream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#define CUDA_CHECK(x)                                                                              \
  do {                                                                                             \
    cudaError_t e_ = (x);                                                                          \
    if (e_ != cudaSuccess) throw std::runtime_error(std::string(#x) + ": " + cudaGetErrorString(e_)); \
  } while (0)

namespace {
enum Family { TSMOM = 0, MA_CROSS = 1, DONCHIAN = 2, ZSCORE_MR = 3, RSI_MR = 4 };
enum Mode { LONG_SHORT = 0, LONG_ONLY = 1 };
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

// --- host ----------------------------------------------------------------------------------------

// Minimal reader for the flat header.json written by bundle.py (numbers only).
double header_num(const std::string& json, const std::string& key) {
  const auto k = json.find("\"" + key + "\"");
  if (k == std::string::npos) throw std::runtime_error("header.json: missing " + key);
  return std::stod(json.substr(json.find(':', k) + 1));
}

template <class T>
std::vector<T> read_raw(const std::string& path, size_t n) {
  std::ifstream f(path, std::ios::binary);
  if (!f) throw std::runtime_error("cannot open " + path);
  std::vector<T> v(n);
  f.read(reinterpret_cast<char*>(v.data()), static_cast<std::streamsize>(n * sizeof(T)));
  if (static_cast<size_t>(f.gcount()) != n * sizeof(T)) throw std::runtime_error("short read " + path);
  return v;
}

template <class T>
void write_raw(const std::string& path, const std::vector<T>& v) {
  std::ofstream f(path, std::ios::binary);
  f.write(reinterpret_cast<const char*>(v.data()), static_cast<std::streamsize>(v.size() * sizeof(T)));
  if (!f) throw std::runtime_error("cannot write " + path);
}

struct Bundle {
  int T, A, V, S, offset, blen;
  double cost, borrow;
  std::vector<double> close, x, params;
  std::vector<uint8_t> mask;
  std::vector<long long> first, last;
  std::vector<int> family, mode;
};

Bundle load_bundle(const std::string& dir) {
  std::ifstream hf(dir + "/header.json");
  if (!hf) throw std::runtime_error("cannot open " + dir + "/header.json");
  std::stringstream ss;
  ss << hf.rdbuf();
  const std::string h = ss.str();
  Bundle b;
  b.T = static_cast<int>(header_num(h, "T"));
  b.A = static_cast<int>(header_num(h, "A"));
  b.V = static_cast<int>(header_num(h, "V"));
  b.S = static_cast<int>(header_num(h, "S"));
  b.offset = static_cast<int>(header_num(h, "offset"));
  b.blen = static_cast<int>(header_num(h, "blen"));
  b.cost = header_num(h, "cost");
  b.borrow = header_num(h, "borrow");
  const size_t TA = static_cast<size_t>(b.T) * b.A;
  b.close = read_raw<double>(dir + "/close.f64", TA);
  b.x = read_raw<double>(dir + "/x.f64", TA);
  b.mask = read_raw<uint8_t>(dir + "/mask.u8", TA);
  b.first = read_raw<long long>(dir + "/first.i64", b.A);
  b.last = read_raw<long long>(dir + "/last.i64", b.A);
  b.family = read_raw<int>(dir + "/family.i32", b.V);
  b.mode = read_raw<int>(dir + "/mode.i32", b.V);
  b.params = read_raw<double>(dir + "/params.f64", static_cast<size_t>(b.V) * 4);
  if (b.S > kMaxBlocks) throw std::runtime_error("S must be <= 32 on the GPU");
  if (b.V > 65535) throw std::runtime_error("V must be <= 65535 (grid.y limit)");
  return b;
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

using clk = std::chrono::steady_clock;
double secs(clk::time_point a, clk::time_point b) { return std::chrono::duration<double>(b - a).count(); }

template <class R>
GpuTimes run(const Bundle& B, int block, std::vector<double>& port, std::vector<double>& bs, std::vector<double>& bq) {
  const size_t T = B.T, A = B.A, V = B.V, S = B.S;
  GpuTimes gt;
  const auto h0 = clk::now();
  const std::vector<R> close(B.close.begin(), B.close.end()), x(B.x.begin(), B.x.end());
  R* d_close = to_device(close);
  R* d_x = to_device(x);
  uint8_t* d_mask = to_device(B.mask);
  long long* d_first = to_device(B.first);
  long long* d_last = to_device(B.last);
  int* d_fam = to_device(B.family);
  int* d_mode = to_device(B.mode);
  double* d_par = to_device(B.params);
  double *d_port, *d_bs, *d_bq;
  CUDA_CHECK(cudaMalloc(&d_port, sizeof(double) * V * T));
  CUDA_CHECK(cudaMalloc(&d_bs, sizeof(double) * V * A * S));
  CUDA_CHECK(cudaMalloc(&d_bq, sizeof(double) * V * A * S));
  CUDA_CHECK(cudaMemset(d_port, 0, sizeof(double) * V * T));
  CUDA_CHECK(cudaDeviceSynchronize());
  gt.h2d_s = secs(h0, clk::now());

  const Params prm{B.T, B.A, B.V, B.S, B.offset, B.blen, B.cost, B.borrow};
  const dim3 grid(static_cast<unsigned>((A + block - 1) / block), static_cast<unsigned>(V));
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
  port.resize(V * T);
  bs.resize(V * A * S);
  bq.resize(V * A * S);
  CUDA_CHECK(cudaMemcpy(port.data(), d_port, sizeof(double) * V * T, cudaMemcpyDeviceToHost));
  CUDA_CHECK(cudaMemcpy(bs.data(), d_bs, sizeof(double) * V * A * S, cudaMemcpyDeviceToHost));
  CUDA_CHECK(cudaMemcpy(bq.data(), d_bq, sizeof(double) * V * A * S, cudaMemcpyDeviceToHost));
  gt.d2h_s = secs(d0, clk::now());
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
  std::string bundle, out, precision = "float";
  int block = 128, reps = 1;
  for (int i = 1; i < argc; ++i) {
    const std::string k = argv[i];
    auto val = [&]() -> std::string {
      if (i + 1 >= argc) throw std::invalid_argument("missing value for " + k);
      return argv[++i];
    };
    if (k == "--bundle") bundle = val();
    else if (k == "--out") out = val();
    else if (k == "--precision") precision = val();
    else if (k == "--block") block = std::stoi(val());
    else if (k == "--reps") reps = std::stoi(val());
    else throw std::invalid_argument("usage: hpcta_cuda --bundle DIR --out DIR [--precision float|double] "
                                     "[--block 128] [--reps 1]");
  }
  if (bundle.empty() || out.empty()) throw std::invalid_argument("--bundle and --out are required");
  if (precision != "float" && precision != "double") throw std::invalid_argument("--precision float|double");

  cudaDeviceProp prop{};
  CUDA_CHECK(cudaGetDeviceProperties(&prop, 0));
  CUDA_CHECK(cudaFree(nullptr));  // create the context outside the timed region
  const auto l0 = clk::now();
  const Bundle B = load_bundle(bundle);
  const double load_s = secs(l0, clk::now());

  std::vector<double> port, bs, bq;
  std::ostringstream reps_json;
  GpuTimes best{1e30, 1e30, 1e30};
  for (int r = 0; r < reps; ++r) {
    const GpuTimes g = precision == "float" ? run<float>(B, block, port, bs, bq) : run<double>(B, block, port, bs, bq);
    reps_json << (r ? ", " : "") << "{\"h2d_s\": " << g.h2d_s << ", \"kernel_s\": " << g.kernel_s
              << ", \"d2h_s\": " << g.d2h_s << "}";
    if (g.kernel_s < best.kernel_s) best = g;
  }
  write_raw(out + "/portfolio.f64", port);
  write_raw(out + "/bsum.f64", bs);
  write_raw(out + "/bsq.f64", bq);
  const double bar_updates = static_cast<double>(B.V) * B.A * B.T;
  char when[32];
  const std::time_t now = std::time(nullptr);
  std::strftime(when, sizeof when, "%Y-%m-%dT%H:%M:%S+00:00", std::gmtime(&now));
  std::ofstream js(out + "/run.json");
  js.precision(9);
  js << "{\"implementation\": \"cuda-" << precision << "\", \"engine\": \"cuda\", \"T\": " << B.T << ", \"A\": " << B.A
     << ", \"V\": " << B.V << ", \"gpu\": {\"name\": \"" << prop.name << "\", \"sm\": " << prop.major * 10 + prop.minor
     << ", \"sms\": " << prop.multiProcessorCount << ", \"mem_gb\": " << prop.totalGlobalMem / 1e9
     << ", \"block\": " << block << ", \"precision\": \"" << precision << "\", \"reps\": [" << reps_json.str()
     << "]}, \"timings\": {\"load_s\": " << load_s << ", \"h2d_s\": " << best.h2d_s << ", \"compute_s\": "
     << best.kernel_s << ", \"d2h_s\": " << best.d2h_s << ", \"total_s\": " << best.h2d_s + best.kernel_s + best.d2h_s
     << "}, \"bar_updates_per_s\": " << bar_updates / best.kernel_s << ", \"finished\": \"" << when << "\"}\n";
  std::printf("cuda %s on %s (sm_%d): V=%d A=%d T=%d kernel=%.3fs h2d=%.3fs d2h=%.3fs bar-updates/s=%.3e\n",
              precision.c_str(), prop.name, prop.major * 10 + prop.minor, B.V, B.A, B.T, best.kernel_s, best.h2d_s,
              best.d2h_s, bar_updates / best.kernel_s);
  return 0;
} catch (const std::exception& e) {
  std::fprintf(stderr, "hpcta_cuda: %s\n", e.what());
  return 1;
}
