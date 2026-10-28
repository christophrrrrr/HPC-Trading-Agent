// hpcta_sweep: run a backtest sweep on a dataset + variant table and write the results file.
//
//   hpcta_sweep --data D.h5 --variants V.h5 --out R.h5|none [--exec next_open|next_close]
//               [--cost-bps 5] [--borrow-bps 25] [--blocks 16] [--timing-json T.json]
//               [--engine serial|omp] [--threads N] [--schedule static|dynamic|guided[,chunk]]
//               [--take N] [--variant-times V.csv]
//
// --out none skips the HDF5 write (scaling runs); the results hash in the metadata still lets
// runs be compared bit for bit. --take N keeps N variants evenly strided over the table (weak scaling).

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>

#include "hpcta/h5io.hpp"
#include "hpcta/meta.hpp"
#include "hpcta/sweep.hpp"

using namespace hpcta;

namespace {
const char* kUsage =
    "usage: hpcta_sweep --data D.h5 --variants V.h5 --out R.h5|none [--exec next_open|next_close]\n"
    "                   [--cost-bps 5] [--borrow-bps 25] [--blocks 16] [--timing-json T.json]\n"
    "                   [--engine serial|omp] [--threads N] [--schedule static|dynamic|guided[,chunk]]\n"
    "                   [--take N] [--variant-times V.csv]";

struct Args {
  std::string data, variants, out, timing_json, variant_times, engine = "omp";
  int64_t take = 0;
  RunConfig cfg;
  OmpConfig omp;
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
    else if (k == "--variant-times") a.variant_times = val();
    else if (k == "--cost-bps") a.cfg.cost_bps = std::stod(val());
    else if (k == "--borrow-bps") a.cfg.borrow_bps_annual = std::stod(val());
    else if (k == "--blocks") a.cfg.n_blocks = std::stoi(val());
    else if (k == "--threads") a.omp.threads = std::stoi(val());
    else if (k == "--schedule") a.omp.schedule = val();
    else if (k == "--take") a.take = std::stoll(val());
    else if (k == "--engine") {
      a.engine = val();
      if (a.engine != "serial" && a.engine != "omp") throw std::invalid_argument("--engine must be serial or omp");
    } else if (k == "--exec") {
      std::string e = val();
      if (e == "next_open") a.cfg.exec = Exec::NextOpen;
      else if (e == "next_close") a.cfg.exec = Exec::NextClose;
      else throw std::invalid_argument("--exec must be next_open or next_close");
    } else if (k == "-h" || k == "--help") {
      std::puts(kUsage);
      std::exit(0);
    } else throw std::invalid_argument("unknown argument " + k);
  }
  if (a.data.empty() || a.variants.empty() || a.out.empty())
    throw std::invalid_argument("--data, --variants and --out are required");
  return a;
}

// N variants at indices floor(i * V / N): an evenly strided, representative subset of the grid.
VariantTable take(const VariantTable& vt, int64_t n) {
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

// FNV-1a over the raw bytes of the result arrays, as 64-bit words: equal hashes = bit-identical runs.
std::string results_hash(const Results& R) {
  uint64_t h = 1469598103934665603ULL;
  auto mix = [&](const std::vector<double>& v) {
    for (double d : v) {
      uint64_t w;
      std::memcpy(&w, &d, sizeof w);
      h = (h ^ w) * 1099511628211ULL;
    }
  };
  mix(R.portfolio);
  mix(R.bsum);
  mix(R.bsq);
  char buf[17];
  std::snprintf(buf, sizeof buf, "%016llx", static_cast<unsigned long long>(h));
  return buf;
}

double secs_since(std::chrono::steady_clock::time_point a) {
  return std::chrono::duration<double>(std::chrono::steady_clock::now() - a).count();
}
}  // namespace

int main(int argc, char** argv) try {
  Args a = parse(argc, argv);
  Json meta = common_metadata(a.engine == "omp" ? "cpp-omp" : "cpp-serial", argc, argv);

  const auto t_load = std::chrono::steady_clock::now();
  const Panel P = load_panel(a.data);
  const VariantTable vt = take(load_variants(a.variants), a.take);
  const double load_s = secs_since(t_load);

  SweepTimings tm;
  const Results R = a.engine == "omp" ? run_sweep_omp(P, vt, a.cfg, a.omp, tm) : run_sweep_serial(P, vt, a.cfg, tm);
  const int threads = static_cast<int>(tm.threads.size());

  // Load balance: busy time of the slowest thread relative to the mean (1 = perfect).
  double busy_max = 0, busy_sum = 0;
  std::vector<Json> per_thread;
  for (size_t i = 0; i < tm.threads.size(); ++i) {
    const ThreadStat& s = tm.threads[i];
    busy_max = std::max(busy_max, s.busy_s);
    busy_sum += s.busy_s;
    Json j;
    j.integer("thread", static_cast<long long>(i)).integer("cpu_start", s.cpu_start).integer("cpu_end", s.cpu_end)
        .integer("variants", s.variants).num("busy_s", s.busy_s);
    per_thread.push_back(j);
  }
  const double busy_mean = busy_sum / std::max(threads, 1);
  const std::string hash = results_hash(R);

  const auto t_write = std::chrono::steady_clock::now();
  const bool write = a.out != "none";
  const double total = tm.setup_s + tm.compute_s + tm.finalize_s;
  const double backtests = static_cast<double>(vt.size()) * P.A;
  Json params, timings, omp;
  params.str("exec", a.cfg.exec == Exec::NextOpen ? "next_open" : "next_close")
      .num("cost_bps", a.cfg.cost_bps)
      .num("borrow_bps_annual", a.cfg.borrow_bps_annual)
      .integer("n_blocks", a.cfg.n_blocks);
  timings.num("load_s", load_s).num("setup_s", tm.setup_s).num("compute_s", tm.compute_s)
      .num("finalize_s", tm.finalize_s).num("total_s", total);
  if (a.engine == "omp") {
    omp.integer("threads", threads)
        .str("schedule", omp_schedule_string())
        .str("proc_bind", omp_proc_bind_string());
  } else {
    omp.integer("threads", 1).str("schedule", "serial").str("proc_bind", "n/a");
  }
  omp.num("busy_max_s", busy_max).num("busy_mean_s", busy_mean)
      .num("imbalance", busy_mean > 0 ? busy_max / busy_mean : 1.0)
      .array("per_thread", per_thread);
  meta.str("engine", a.engine)
      .object("params", params)
      .str("data", a.data)
      .str("variants", a.variants)
      .integer("take", a.take)
      .integer("T", P.T).integer("A", P.A).integer("V", vt.size())
      .num("backtests", backtests)
      .object("timings", timings)
      .object("omp", omp)
      .num("backtests_per_s", backtests / total)
      .num("bar_updates_per_s", backtests * static_cast<double>(P.T) / total)
      .str("results_hash", hash)
      .boolean("results_written", write)
      .str("finished", now_utc());
  const std::string js = meta.dump();

  if (write) save_results(a.out, R, vt, js);
  if (!a.timing_json.empty()) std::ofstream(a.timing_json) << js << "\n";
  if (!a.variant_times.empty()) {
    std::ofstream f(a.variant_times);
    f << "variant,family,mode,p0,p1,p2,p3,seconds,thread\n";
    f.precision(9);
    for (int64_t v = 0; v < vt.size(); ++v) {
      const double* p = vt.p(v);
      f << v << ',' << vt.family[v] << ',' << vt.mode[v] << ',' << p[0] << ',' << p[1] << ',' << p[2] << ','
        << p[3] << ',' << tm.variant_s[v] << ',' << tm.variant_thread[v] << '\n';
    }
  }
  std::printf("%s: engine=%s threads=%d schedule=%s V=%lld A=%lld T=%lld total=%.3fs compute=%.3fs "
              "imbalance=%.3f bar-updates/s=%.3e hash=%s write=%.2fs\n",
              write ? a.out.c_str() : "(not written)", a.engine.c_str(), threads,
              a.engine == "omp" ? omp_schedule_string().c_str() : "serial", (long long)vt.size(),
              (long long)P.A, (long long)P.T, total, tm.compute_s, busy_mean > 0 ? busy_max / busy_mean : 1.0,
              backtests * static_cast<double>(P.T) / total, hash.c_str(), secs_since(t_write));
  return 0;
} catch (const std::exception& e) {
  std::fprintf(stderr, "hpcta_sweep: %s\n", e.what());
  return 1;
}
