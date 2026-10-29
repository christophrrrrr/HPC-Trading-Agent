// hpcta_acc: the backtest sweep with OpenACC (Phase 4, R5: a second GPU programming model).
//
//   nvc++ -O3 -std=c++17 -acc -gpu=ccnative -Mnofma -Minfo=accel hpcta_acc.cpp -o hpcta_acc
//   ./hpcta_acc --bundle DIR --out DIR [--precision float|double] [--chunk 64] [--reps 3]
//
// Same algorithm and bundle format as the CUDA engine (src/engine/cuda/hpcta_cuda.cu), expressed with
// directives only, which changes how the portfolio sum over assets is done:
//   phase 1: `parallel loop gang vector collapse(2)` over (variant, asset) of a chunk of variants; each iteration
//            scans time with O(1) windows and writes its per-bar return to a time-major buffer
//            ret[v][t][a] (coalesced: neighbouring iterations are neighbouring assets) plus its block stats;
//   phase 2: `parallel loop gang` over (variant, bar) with a `loop vector reduction(+)` over assets.
// No atomics (CUDA uses warp shuffles + atomicAdd), so the summation order is fixed. The chunk of
// variants bounds the buffer: chunk x T x A x sizeof(real).

#include <openacc.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <fstream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
constexpr int kMaxBlocks = 32;
constexpr double kTieEps = 1e-10;
enum Family { TSMOM = 0, MA_CROSS = 1, DONCHIAN = 2, ZSCORE_MR = 3, RSI_MR = 4 };
enum Mode { LONG_SHORT = 0, LONG_ONLY = 1 };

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

using clk = std::chrono::steady_clock;
double secs(clk::time_point a, clk::time_point b) { return std::chrono::duration<double>(b - a).count(); }

struct Times {
  double h2d_s = 0, kernel_s = 0, d2h_s = 0;
};

template <class R>
Times run(int T, int A, int V, int S, int offset, int blen, double cost_d, double borrow_d,
          const std::vector<double>& close_d, const std::vector<double>& x_d, const std::vector<uint8_t>& mask_v,
          const std::vector<long long>& first_v, const std::vector<long long>& last_v, const std::vector<int>& fam_v,
          const std::vector<int>& mode_v, const std::vector<double>& par_v, int chunk, std::vector<double>& port_v,
          std::vector<double>& bs_v, std::vector<double>& bq_v) {
  Times tm;
  const size_t TA = static_cast<size_t>(T) * A;
  std::vector<R> close_r(close_d.begin(), close_d.end()), x_r(x_d.begin(), x_d.end());
  port_v.assign(static_cast<size_t>(V) * T, 0.0);
  bs_v.assign(static_cast<size_t>(V) * A * S, 0.0);
  bq_v.assign(static_cast<size_t>(V) * A * S, 0.0);
  const R* close = close_r.data();
  const R* x = x_r.data();
  const uint8_t* mask = mask_v.data();
  const long long* first = first_v.data();
  const long long* last = last_v.data();
  const int* family = fam_v.data();
  const int* mode = mode_v.data();
  const double* params = par_v.data();
  double* port = port_v.data();
  double* bsum = bs_v.data();
  double* bsq = bq_v.data();
  const size_t nret = static_cast<size_t>(chunk) * TA;
  R* ret = static_cast<R*>(acc_malloc(nret * sizeof(R)));
  if (!ret) throw std::runtime_error("acc_malloc failed for the return buffer");
  const R cost = static_cast<R>(cost_d), borrow = static_cast<R>(borrow_d);

  const auto h0 = clk::now();
#pragma acc enter data copyin(close[0:TA], x[0:TA], mask[0:TA], first[0:A], last[0:A], family[0:V], mode[0:V], \
                              params[0:4 * V]) create(port[0:V * T], bsum[0:V * A * S], bsq[0:V * A * S])
  tm.h2d_s = secs(h0, clk::now());

  const auto k0 = clk::now();
  for (int v0 = 0; v0 < V; v0 += chunk) {
    const int nv = std::min(chunk, V - v0);
// gang vector: one thread per (variant, asset), consecutive threads on consecutive assets (coalesced).
    // Without `vector` here nvc++ gives each (variant, asset) a whole gang and vectorises the short
    // window refresh loops instead, leaving the time loop on one thread per gang (job 25537: 5.4 s).
#pragma acc parallel loop gang vector collapse(2) vector_length(128) \
    present(close, x, mask, first, last, family, mode, params, bsum, bsq) deviceptr(ret)
    for (int vv = 0; vv < nv; ++vv) {
      for (int a = 0; a < A; ++a) {
        const int v = v0 + vv;
        const int fam = family[v], md = mode[v];
        const int L0 = static_cast<int>(params[4 * v]), L1 = static_cast<int>(params[4 * v + 1]);
        const R k1 = static_cast<R>(params[4 * v + 1]), k2 = static_cast<R>(params[4 * v + 2]);
        int wu = 0;
        if (fam == TSMOM || fam == DONCHIAN || fam == RSI_MR) wu = L0;
        else if (fam == MA_CROSS) wu = L1 - 1;
        else if (fam == ZSCORE_MR) wu = L0 - 1;
        const long long f = first[a], l = last[a], t0 = f + wu;
        R bs[kMaxBlocks], bq[kMaxBlocks];
#pragma acc loop seq
        for (int s = 0; s < S; ++s) bs[s] = bq[s] = R(0);
        R s1 = 0, s2 = 0, g = 0, lo_ = 0, K = 0;
        long long r1 = t0, r2 = t0;
        int state = 0;
        R w1 = 0, w2 = 0, w3 = 0;
#pragma acc loop seq
        for (int t = 0; t < T; ++t) {
          if (t >= t0 && t <= l) {
            const R ct = close[static_cast<size_t>(t) * A + a];
            if (fam == TSMOM) {
              const R d = ct - close[static_cast<size_t>(t - L0) * A + a];
              state = (d > R(0)) - (d < R(0));
            } else if (fam == MA_CROSS) {
              if (t == r1) {
                s1 = 0;
#pragma acc loop seq
                for (long long k = t - L0 + 1; k <= t; ++k) s1 += close[k * A + a];
                r1 = t + L0;
              } else {
                s1 += ct - close[static_cast<size_t>(t - L0) * A + a];
              }
              if (t == r2) {
                s2 = 0;
#pragma acc loop seq
                for (long long k = t - L1 + 1; k <= t; ++k) s2 += close[k * A + a];
                r2 = t + L1;
              } else {
                s2 += ct - close[static_cast<size_t>(t - L1) * A + a];
              }
              const R fast = s1 / R(L0), slow = s2 / R(L1), d = fast - slow;
              state = std::fabs(static_cast<double>(d)) <= kTieEps * std::fabs(static_cast<double>(slow))
                          ? 0 : (d > R(0)) - (d < R(0));
            } else if (fam == DONCHIAN) {
              R hi = close[static_cast<size_t>(t - L0) * A + a], lo = hi;
#pragma acc loop seq
              for (long long k = t - L0 + 1; k < t; ++k) {
                const R ck = close[k * A + a];
                hi = ck > hi ? ck : hi;
                lo = ck < lo ? ck : lo;
              }
              state = ct > hi ? 1 : (ct < lo ? -1 : state);
            } else if (fam == ZSCORE_MR) {
              const R dL = R(L0);
              if (t == r1) {
                R s = 0;
#pragma acc loop seq
                for (long long k = t - L0 + 1; k <= t; ++k) s += close[k * A + a];
                K = s / dL;
                s1 = 0;
                s2 = 0;
#pragma acc loop seq
                for (long long k = t - L0 + 1; k <= t; ++k) {
                  const R d = close[k * A + a] - K;
                  s1 += d;
                  s2 += d * d;
                }
                r1 = t + L0;
              } else {
                const R din = ct - K, dout = close[static_cast<size_t>(t - L0) * A + a] - K;
                s1 += din - dout;
                s2 += din * din - dout * dout;
              }
              const R mu = s1 / dL, m = K + mu, var = s2 / dL - mu * mu;
              const R sd = std::sqrt(var > R(0) ? var : R(0));
              const R z = static_cast<double>(sd) > kTieEps * std::fabs(static_cast<double>(m)) ? (ct - m) / sd : R(0);
              if (state == 0) state = z > k1 ? -1 : (z < -k1 ? 1 : 0);
              else if (state == 1) state = z > k1 ? -1 : (z >= -k2 ? 0 : 1);
              else state = z < -k1 ? 1 : (z <= k2 ? 0 : -1);
            } else if (fam == RSI_MR) {
              if (t == r1) {
                g = 0;
                lo_ = 0;
#pragma acc loop seq
                for (long long k = t - L0 + 1; k <= t; ++k) {
                  const R d = close[k * A + a] - close[(k - 1) * A + a];
                  g += d > R(0) ? d : R(0);
                  lo_ += d < R(0) ? -d : R(0);
                }
                r1 = t + L0;
              } else {
                const R din = ct - close[static_cast<size_t>(t - 1) * A + a];
                const R dout = close[static_cast<size_t>(t - L0) * A + a] - close[static_cast<size_t>(t - L0 - 1) * A + a];
                g += (din > R(0) ? din : R(0)) - (dout > R(0) ? dout : R(0));
                lo_ += (din < R(0) ? -din : R(0)) - (dout < R(0) ? -dout : R(0));
              }
              const R gm = g / R(L0), lm = lo_ / R(L0), den = gm + lm;
              const R rsi = den > R(0) ? R(100) * gm / den : R(50);
              if (state == 0) state = rsi < k1 ? 1 : (rsi > k2 ? -1 : 0);
              else if (state == 1) state = rsi >= R(50) ? 0 : 1;
              else state = rsi <= R(50) ? 0 : -1;
            }
          } else {
            state = 0;
          }
          R w = static_cast<R>(state);
          if (md == LONG_ONLY && w < R(0)) w = R(0);
          if (!mask[static_cast<size_t>(t) * A + a] || t >= l) w = R(0);
          const R r = w2 * x[static_cast<size_t>(t) * A + a] - cost * std::fabs(w2 - w3) - borrow * (w2 < R(0) ? -w2 : R(0));
          ret[(static_cast<size_t>(vv) * T + t) * A + a] = r;
          if (t >= offset) {
            const int s = (t - offset) / blen;
            bs[s] += r;
            bq[s] += r * r;
          }
          w3 = w2;
          w2 = w1;
          w1 = w;
        }
        const size_t base = (static_cast<size_t>(v) * A + a) * S;
#pragma acc loop seq
        for (int s = 0; s < S; ++s) {
          bsum[base + s] = static_cast<double>(bs[s]);
          bsq[base + s] = static_cast<double>(bq[s]);
        }
      }
    }
#pragma acc parallel loop gang collapse(2) present(port) deviceptr(ret)
    for (int vv = 0; vv < nv; ++vv) {
      for (int t = 0; t < T; ++t) {
        double sum = 0.0;
#pragma acc loop vector reduction(+ : sum)
        for (int a = 0; a < A; ++a) sum += static_cast<double>(ret[(static_cast<size_t>(vv) * T + t) * A + a]);
        port[static_cast<size_t>(v0 + vv) * T + t] = sum;
      }
    }
  }
#pragma acc wait
  tm.kernel_s = secs(k0, clk::now());

  const auto d0 = clk::now();
#pragma acc exit data copyout(port[0:V * T], bsum[0:V * A * S], bsq[0:V * A * S]) \
    delete(close, x, mask, first, last, family, mode, params)
  tm.d2h_s = secs(d0, clk::now());
  acc_free(ret);
  return tm;
}
}  // namespace

int main(int argc, char** argv) try {
  std::string bundle, out, precision = "float";
  int chunk = 64, reps = 1;
  for (int i = 1; i < argc; ++i) {
    const std::string k = argv[i];
    auto val = [&]() -> std::string {
      if (i + 1 >= argc) throw std::invalid_argument("missing value for " + k);
      return argv[++i];
    };
    if (k == "--bundle") bundle = val();
    else if (k == "--out") out = val();
    else if (k == "--precision") precision = val();
    else if (k == "--chunk") chunk = std::stoi(val());
    else if (k == "--reps") reps = std::stoi(val());
    else throw std::invalid_argument("usage: hpcta_acc --bundle DIR --out DIR [--precision float|double] [--chunk 64] [--reps 1]");
  }
  if (bundle.empty() || out.empty()) throw std::invalid_argument("--bundle and --out are required");
  acc_init(acc_device_nvidia);

  std::ifstream hf(bundle + "/header.json");
  if (!hf) throw std::runtime_error("cannot open " + bundle + "/header.json");
  std::stringstream ss;
  ss << hf.rdbuf();
  const std::string h = ss.str();
  const int T = static_cast<int>(header_num(h, "T")), A = static_cast<int>(header_num(h, "A"));
  const int V = static_cast<int>(header_num(h, "V")), S = static_cast<int>(header_num(h, "S"));
  const int offset = static_cast<int>(header_num(h, "offset")), blen = static_cast<int>(header_num(h, "blen"));
  if (S > kMaxBlocks) throw std::runtime_error("S must be <= 32");
  const size_t TA = static_cast<size_t>(T) * A;
  const auto close = read_raw<double>(bundle + "/close.f64", TA);
  const auto x = read_raw<double>(bundle + "/x.f64", TA);
  const auto mask = read_raw<uint8_t>(bundle + "/mask.u8", TA);
  const auto first = read_raw<long long>(bundle + "/first.i64", A);
  const auto last = read_raw<long long>(bundle + "/last.i64", A);
  const auto fam = read_raw<int>(bundle + "/family.i32", V);
  const auto mode = read_raw<int>(bundle + "/mode.i32", V);
  const auto par = read_raw<double>(bundle + "/params.f64", static_cast<size_t>(V) * 4);

  std::vector<double> port, bs, bq;
  std::ostringstream reps_json;
  Times best{1e30, 1e30, 1e30};
  for (int r = 0; r < reps; ++r) {
    const Times t = precision == "double"
        ? run<double>(T, A, V, S, offset, blen, header_num(h, "cost"), header_num(h, "borrow"), close, x, mask, first,
                      last, fam, mode, par, chunk, port, bs, bq)
        : run<float>(T, A, V, S, offset, blen, header_num(h, "cost"), header_num(h, "borrow"), close, x, mask, first,
                     last, fam, mode, par, chunk, port, bs, bq);
    reps_json << (r ? ", " : "") << "{\"h2d_s\": " << t.h2d_s << ", \"kernel_s\": " << t.kernel_s << ", \"d2h_s\": " << t.d2h_s << "}";
    if (t.kernel_s < best.kernel_s) best = t;
  }
  write_raw(out + "/portfolio.f64", port);
  write_raw(out + "/bsum.f64", bs);
  write_raw(out + "/bsq.f64", bq);
  const double bar_updates = static_cast<double>(V) * A * T;
  char when[32];
  const std::time_t now = std::time(nullptr);
  std::strftime(when, sizeof when, "%Y-%m-%dT%H:%M:%S+00:00", std::gmtime(&now));
  std::ofstream js(out + "/run.json");
  js.precision(9);
  js << "{\"implementation\": \"openacc-" << precision << "\", \"engine\": \"openacc\", \"T\": " << T << ", \"A\": " << A
     << ", \"V\": " << V << ", \"acc\": {\"chunk\": " << chunk << ", \"precision\": \"" << precision << "\", \"reps\": ["
     << reps_json.str() << "]}, \"timings\": {\"h2d_s\": " << best.h2d_s << ", \"compute_s\": " << best.kernel_s
     << ", \"d2h_s\": " << best.d2h_s << ", \"total_s\": " << best.h2d_s + best.kernel_s + best.d2h_s
     << "}, \"bar_updates_per_s\": " << bar_updates / best.kernel_s << ", \"finished\": \"" << when << "\"}\n";
  std::printf("openacc %s: V=%d A=%d T=%d kernel=%.3fs h2d=%.3fs d2h=%.3fs bar-updates/s=%.3e\n", precision.c_str(), V,
              A, T, best.kernel_s, best.h2d_s, best.d2h_s, bar_updates / best.kernel_s);
  return 0;
} catch (const std::exception& e) {
  std::fprintf(stderr, "hpcta_acc: %s\n", e.what());
  return 1;
}
