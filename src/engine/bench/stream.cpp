// hpcta_stream: STREAM-style memory bandwidth (McCalpin's copy/scale/add/triad) with OpenMP.
// The roofline ceiling for the bottleneck analysis: we have no hardware counters on SciTech
// (perf_event_paranoid=4), so the achievable DRAM bandwidth is measured directly.
//
//   OMP_NUM_THREADS=32 OMP_PLACES=cores OMP_PROC_BIND=close hpcta_stream [n_elements=100000000] [reps=10]
// Prints one JSON line. Arrays are initialised in parallel with the same static schedule as the
// kernels (first touch), and each kernel's best time over the repetitions is reported, as in STREAM.

#include <omp.h>

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <memory>

int main(int argc, char** argv) {
  const long n = argc > 1 ? std::atol(argv[1]) : 100'000'000L;
  const int reps = argc > 2 ? std::atoi(argv[2]) : 10;
  std::unique_ptr<double[]> a(new double[n]), b(new double[n]), c(new double[n]);
#pragma omp parallel for schedule(static)
  for (long i = 0; i < n; ++i) {
    a[i] = 1.0;
    b[i] = 2.0;
    c[i] = 0.0;
  }
  const double s = 3.0;
  double best[4];
  std::fill(best, best + 4, std::numeric_limits<double>::max());
  using clk = std::chrono::steady_clock;
  auto time_it = [&](int k, auto&& body) {
    const auto t0 = clk::now();
    body();
    best[k] = std::min(best[k], std::chrono::duration<double>(clk::now() - t0).count());
  };
  for (int r = 0; r < reps; ++r) {
    time_it(0, [&] {
#pragma omp parallel for schedule(static)
      for (long i = 0; i < n; ++i) c[i] = a[i];
    });
    time_it(1, [&] {
#pragma omp parallel for schedule(static)
      for (long i = 0; i < n; ++i) b[i] = s * c[i];
    });
    time_it(2, [&] {
#pragma omp parallel for schedule(static)
      for (long i = 0; i < n; ++i) c[i] = a[i] + b[i];
    });
    time_it(3, [&] {
#pragma omp parallel for schedule(static)
      for (long i = 0; i < n; ++i) a[i] = b[i] + s * c[i];
    });
  }
  const double bytes[4] = {2.0 * 8 * n, 2.0 * 8 * n, 3.0 * 8 * n, 3.0 * 8 * n};
  double check = 0;
  for (long i = 0; i < n; i += n / 16 + 1) check += a[i];
  std::printf("{\"threads\": %d, \"n\": %ld, \"reps\": %d, \"copy_GBs\": %.2f, \"scale_GBs\": %.2f, "
              "\"add_GBs\": %.2f, \"triad_GBs\": %.2f, \"check\": %.3f}\n",
              omp_get_max_threads(), n, reps, bytes[0] / best[0] / 1e9, bytes[1] / best[1] / 1e9,
              bytes[2] / best[2] / 1e9, bytes[3] / best[3] / 1e9, check);
  return 0;
}
