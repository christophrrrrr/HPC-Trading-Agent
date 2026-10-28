// hpcta_sweep: run a backtest sweep on a dataset + variant table and write the results file.
//
//   hpcta_sweep --data D.h5 --variants V.h5 --out R.h5 [--exec next_open|next_close]
//               [--cost-bps 5] [--borrow-bps 25] [--blocks 16] [--timing-json T.json]

#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>

#include "hpcta/h5io.hpp"
#include "hpcta/meta.hpp"
#include "hpcta/sweep.hpp"

using namespace hpcta;

namespace {
struct Args {
  std::string data, variants, out, timing_json;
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
    else if (k == "--cost-bps") a.cfg.cost_bps = std::stod(val());
    else if (k == "--borrow-bps") a.cfg.borrow_bps_annual = std::stod(val());
    else if (k == "--blocks") a.cfg.n_blocks = std::stoi(val());
    else if (k == "--exec") {
      std::string e = val();
      if (e == "next_open") a.cfg.exec = Exec::NextOpen;
      else if (e == "next_close") a.cfg.exec = Exec::NextClose;
      else throw std::invalid_argument("--exec must be next_open or next_close");
    } else if (k == "-h" || k == "--help") {
      std::puts("usage: hpcta_sweep --data D.h5 --variants V.h5 --out R.h5 [--exec next_open|next_close] "
                "[--cost-bps 5] [--borrow-bps 25] [--blocks 16] [--timing-json T.json]");
      std::exit(0);
    } else throw std::invalid_argument("unknown argument " + k);
  }
  if (a.data.empty() || a.variants.empty() || a.out.empty())
    throw std::invalid_argument("--data, --variants and --out are required");
  return a;
}
}  // namespace

int main(int argc, char** argv) try {
  Args a = parse(argc, argv);
  Json meta = common_metadata("cpp-serial", argc, argv);

  const Panel P = load_panel(a.data);
  const VariantTable vt = load_variants(a.variants);
  SweepTimings tm;
  const Results R = run_sweep_serial(P, vt, a.cfg, tm);

  const double total = tm.setup_s + tm.compute_s + tm.finalize_s;
  const double backtests = static_cast<double>(vt.size()) * P.A;
  Json params, timings;
  params.str("exec", a.cfg.exec == Exec::NextOpen ? "next_open" : "next_close")
      .num("cost_bps", a.cfg.cost_bps)
      .num("borrow_bps_annual", a.cfg.borrow_bps_annual)
      .integer("n_blocks", a.cfg.n_blocks);
  timings.num("setup_s", tm.setup_s).num("compute_s", tm.compute_s).num("finalize_s", tm.finalize_s)
      .num("total_s", total);
  meta.object("params", params)
      .str("data", a.data)
      .str("variants", a.variants)
      .integer("T", P.T).integer("A", P.A).integer("V", vt.size())
      .num("backtests", backtests)
      .object("timings", timings)
      .num("backtests_per_s", backtests / total)
      .num("bar_updates_per_s", backtests * static_cast<double>(P.T) / total)
      .str("finished", now_utc());
  const std::string js = meta.dump();

  save_results(a.out, R, vt, js);
  if (!a.timing_json.empty()) std::ofstream(a.timing_json) << js << "\n";
  std::printf("wrote %s: V=%lld A=%lld T=%lld backtests=%.0f total=%.3fs compute=%.3fs bar-updates/s=%.3e\n",
              a.out.c_str(), (long long)vt.size(), (long long)P.A, (long long)P.T, backtests, total,
              tm.compute_s, backtests * static_cast<double>(P.T) / total);
  return 0;
} catch (const std::exception& e) {
  std::fprintf(stderr, "hpcta_sweep: %s\n", e.what());
  return 1;
}
