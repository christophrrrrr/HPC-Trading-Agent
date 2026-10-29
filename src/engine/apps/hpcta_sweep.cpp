// hpcta_sweep: run a backtest sweep on a dataset + variant table and write the results file.
//
//   hpcta_sweep --data D.h5 --variants V.h5 --out R.h5|none [--exec next_open|next_close]
//               [--cost-bps 5] [--borrow-bps 25] [--blocks 16] [--timing-json T.json] [--kernel naive|transposed|fast]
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
#include "hpcta/report.hpp"
#include "hpcta/sweep.hpp"

using namespace hpcta;

namespace {
const char* kUsage =
    "usage: hpcta_sweep --data D.h5 --variants V.h5 --out R.h5|none [--exec next_open|next_close]\n"
    "                   [--cost-bps 5] [--borrow-bps 25] [--blocks 16] [--timing-json T.json]\n"
    "                   [--engine serial|omp] [--threads N] [--schedule static|dynamic|guided[,chunk]]\n"
    "                   [--take N] [--variant-times V.csv] [--kernel naive|transposed|fast]";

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
    else if (k == "--kernel") a.cfg.kernel = parse_kernel(val());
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

double secs_since(std::chrono::steady_clock::time_point a) {
  return std::chrono::duration<double>(std::chrono::steady_clock::now() - a).count();
}
}  // namespace

int main(int argc, char** argv) try {
  Args a = parse(argc, argv);
  Json meta = common_metadata(a.engine == "omp" ? "cpp-omp" : "cpp-serial", argc, argv);

  const auto t_load = std::chrono::steady_clock::now();
  const Panel P = load_panel(a.data);
  const VariantTable vt = take_variants(load_variants(a.variants), a.take);
  const double load_s = secs_since(t_load);

  SweepTimings tm;
  const Results R = a.engine == "omp" ? run_sweep_omp(P, vt, a.cfg, a.omp, tm) : run_sweep_serial(P, vt, a.cfg, tm);
  const int threads = static_cast<int>(tm.threads.size());

  const Json omp = threads_json(tm.threads, a.engine == "omp");
  double busy_max = 0, busy_sum = 0;
  for (const ThreadStat& t : tm.threads) busy_max = std::max(busy_max, t.busy_s), busy_sum += t.busy_s;
  const double imbalance = busy_sum > 0 ? busy_max * tm.threads.size() / busy_sum : 1.0;
  const std::string hash = hex64(results_hash(R));

  const auto t_write = std::chrono::steady_clock::now();
  const bool write = a.out != "none";
  const double total = tm.setup_s + tm.compute_s;
  const double backtests = static_cast<double>(vt.size()) * P.A;
  Json timings;
  timings.num("load_s", load_s).num("setup_s", tm.setup_s).num("compute_s", tm.compute_s).num("total_s", total);
  meta.str("engine", a.engine)
      .object("params", params_json(a.cfg))
      .str("data", a.data)
      .str("variants", a.variants)
      .integer("take", a.take)
      .integer("T", P.T).integer("A", P.A).integer("V", vt.size()).num("periods_per_year", P.periods_per_year)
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
              (long long)P.A, (long long)P.T, total, tm.compute_s, imbalance,
              backtests * static_cast<double>(P.T) / total, hash.c_str(), secs_since(t_write));
  return 0;
} catch (const std::exception& e) {
  std::fprintf(stderr, "hpcta_sweep: %s\n", e.what());
  return 1;
}
