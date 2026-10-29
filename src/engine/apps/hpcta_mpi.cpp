// hpcta_mpi: hybrid MPI x OpenMP backtest sweep + distributed CSCV/PBO.
//
//   srun --mpi=pmix -n R --cpus-per-task=2*t  hpcta_mpi --data D.h5 --variants V.h5
//        [--dist block|cyclic|dynamic] [--chunk 1] [--threads t] [--schedule dynamic,1] [--take N]
//        [--cscv none|asset|portfolio] [--cscv-batch 64] [--cscv-rebalance 1|0] [--cscv-csv C.csv]
//        [--out R.h5|none] [--timing-json T.json] [--exec ...] [--cost-bps ...] [--borrow-bps ...] [--blocks 16]
//        [--kernel naive|transposed|fast]
//
// Variants are distributed over ranks:
//   block   - contiguous ranges (static; inherits the family-major cost imbalance of the grid)
//   cyclic  - round-robin (static; cheap and well mixed)
//   dynamic - a global counter on rank 0, served by a helper thread; every OpenMP thread of every
//             rank fetches `--chunk` variants at a time (needs MPI_THREAD_MULTIPLE).
// Inside a rank, static lists run as `omp for schedule(runtime)`. Each rank keeps only the rows it
// computed. The results hash and the CSCV need no gather; `--out` gathers the rows to rank 0.

#include <mpi.h>
#include <omp.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <memory>
#include <stdexcept>
#include <string>
#include <thread>

#include "hpcta/cscv.hpp"
#include "hpcta/h5io.hpp"
#include "hpcta/meta.hpp"
#include "hpcta/report.hpp"
#include "hpcta/sweep.hpp"

using namespace hpcta;

namespace {
using clk = std::chrono::steady_clock;
double secs(clk::time_point a, clk::time_point b) { return std::chrono::duration<double>(b - a).count(); }

const char* kUsage =
    "usage: srun --mpi=pmix -n R hpcta_mpi --data D.h5 --variants V.h5 [--dist block|cyclic|dynamic]\n"
    "       [--chunk 1] [--threads t] [--schedule dynamic,1] [--take N] [--cscv none|asset|portfolio]\n"
    "       [--cscv-batch 64] [--cscv-rebalance 1|0] [--cscv-csv C.csv] [--out R.h5|none] [--timing-json T.json]\n"
    "       [--exec next_open|next_close] [--cost-bps 5] [--borrow-bps 25] [--blocks 16]\n"
    "       [--kernel naive|transposed|fast]";

struct Args {
  std::string data, variants, out = "none", timing_json, cscv = "asset", cscv_csv, dist = "dynamic";
  int64_t take = 0, chunk = 1;
  int cscv_batch = 64;
  bool cscv_rebalance = true;
  RunConfig cfg;
  OmpConfig omp;
};

Args parse(int argc, char** argv) {
  Args a;
  a.omp.schedule = "dynamic,1";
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
    else if (k == "--dist") a.dist = val();
    else if (k == "--chunk") a.chunk = std::stoll(val());
    else if (k == "--threads") a.omp.threads = std::stoi(val());
    else if (k == "--schedule") a.omp.schedule = val();
    else if (k == "--take") a.take = std::stoll(val());
    else if (k == "--cscv") a.cscv = val();
    else if (k == "--cscv-batch") a.cscv_batch = std::stoi(val());
    else if (k == "--cscv-csv") a.cscv_csv = val();
    else if (k == "--cscv-rebalance") a.cscv_rebalance = val() != "0";
    else if (k == "--cost-bps") a.cfg.cost_bps = std::stod(val());
    else if (k == "--borrow-bps") a.cfg.borrow_bps_annual = std::stod(val());
    else if (k == "--blocks") a.cfg.n_blocks = std::stoi(val());
    else if (k == "--kernel") a.cfg.kernel = parse_kernel(val());
    else if (k == "--exec") {
      std::string e = val();
      if (e == "next_open") a.cfg.exec = Exec::NextOpen;
      else if (e == "next_close") a.cfg.exec = Exec::NextClose;
      else throw std::invalid_argument("--exec must be next_open or next_close");
    } else if (k == "-h" || k == "--help") {
      std::puts(kUsage);
      std::exit(0);
    } else throw std::invalid_argument("unknown argument " + k);
  }
  if (a.data.empty() || a.variants.empty()) throw std::invalid_argument("--data and --variants are required");
  if (a.dist != "block" && a.dist != "cyclic" && a.dist != "dynamic")
    throw std::invalid_argument("--dist must be block, cyclic or dynamic");
  if (a.cscv != "none" && a.cscv != "asset" && a.cscv != "portfolio")
    throw std::invalid_argument("--cscv must be none, asset or portfolio");
  if (a.chunk < 1 || a.cscv_batch < 1) throw std::invalid_argument("--chunk and --cscv-batch must be >= 1");
  return a;
}

// Global variant counter for --dist dynamic. Rank 0's threads take from the atomic directly; other
// ranks' threads send a request to rank 0, where a helper thread answers (tag = kReply + thread id).
class Dispenser {
 public:
  static constexpr int kRequest = 1, kReply = 1000;
  Dispenser(MPI_Comm comm, int rank, int64_t V, int64_t chunk) : comm_(comm), rank_(rank), V_(V), chunk_(chunk) {}

  int64_t fetch(int tid) {
    if (rank_ == 0) return next_.fetch_add(chunk_);
    int64_t v;
    MPI_Send(&tid, 1, MPI_INT, 0, kRequest, comm_);
    MPI_Recv(&v, 1, MPI_INT64_T, 0, kReply + tid, comm_, MPI_STATUS_IGNORE);
    return v;
  }

  // Rank 0 helper thread: answer until every remote thread has been told "no more work".
  void serve(int remote_threads) {
    int finished = 0;
    while (finished < remote_threads) {
      int flag = 0;
      MPI_Status st;
      MPI_Iprobe(MPI_ANY_SOURCE, kRequest, comm_, &flag, &st);
      if (!flag) {
        std::this_thread::sleep_for(std::chrono::microseconds(20));  // do not burn a compute core
        continue;
      }
      int tid;
      MPI_Recv(&tid, 1, MPI_INT, st.MPI_SOURCE, kRequest, comm_, MPI_STATUS_IGNORE);
      const int64_t v = next_.fetch_add(chunk_);
      MPI_Send(&v, 1, MPI_INT64_T, st.MPI_SOURCE, kReply + tid, comm_);
      ++requests_;
      if (v >= V_) ++finished;
    }
  }
  int64_t requests() const { return requests_; }

 private:
  MPI_Comm comm_;
  int rank_;
  int64_t V_, chunk_;
  std::atomic<int64_t> next_{0};
  int64_t requests_ = 0;
};

// Rows this rank computed, in slot order. Buffers are allocated without initialisation, so under
// --dist dynamic (capacity V) only the pages of rows actually used are touched (first touch by the
// computing thread).
struct LocalRows {
  int64_t T = 0, AS = 0;
  std::unique_ptr<double[]> port, bs, bq;
  std::vector<int64_t> variant;  // slot -> variant id
  std::atomic<int64_t> used{0};
  void reserve(int64_t cap, int64_t T_, int64_t AS_) {
    T = T_; AS = AS_;
    port.reset(new double[std::max<int64_t>(cap, 1) * T]);
    bs.reset(new double[std::max<int64_t>(cap, 1) * AS]);
    bq.reset(new double[std::max<int64_t>(cap, 1) * AS]);
    variant.assign(cap, -1);
  }
};

struct RankStat {  // fixed-size record gathered on rank 0
  double load_s, compute_s, wait_s, busy_max_s, busy_mean_s, cscv_compute_s, cscv_comm_s;
  int64_t variants, threads, cpu_first;
  char host[32];
};
}  // namespace

int main(int argc, char** argv) {
  int provided = 0;
  MPI_Init_thread(&argc, &argv, MPI_THREAD_MULTIPLE, &provided);
  int rank = 0, size = 1;
  MPI_Comm_rank(MPI_COMM_WORLD, &rank);
  MPI_Comm_size(MPI_COMM_WORLD, &size);
  int status = 0;
  try {
    const Args a = parse(argc, argv);
    if (a.dist == "dynamic" && size > 1 && provided < MPI_THREAD_MULTIPLE)
      throw std::runtime_error("--dist dynamic needs MPI_THREAD_MULTIPLE");
    Json meta = common_metadata("cpp-mpi", argc, argv);
    apply_omp_config(a.omp);
    int team = 1;
#pragma omp parallel
#pragma omp single
    team = omp_get_num_threads();

    // --- load (every rank reads the inputs) ---------------------------------------------------
    MPI_Barrier(MPI_COMM_WORLD);
    const auto l0 = clk::now();
    const Panel P = load_panel(a.data);
    const VariantTable vt = take_variants(load_variants(a.variants), a.take);
    const Prepared pp = prepare(P, a.cfg);
    const double load_s = secs(l0, clk::now());
    const int64_t V = vt.size(), T = P.T, A = P.A, S = pp.S, AS = A * S;

    // --- sweep --------------------------------------------------------------------------------
    std::vector<int64_t> mine;  // static distributions: this rank's variants
    if (a.dist == "block") {
      for (int64_t v = rank * V / size; v < (rank + 1) * V / size; ++v) mine.push_back(v);
    } else if (a.dist == "cyclic") {
      for (int64_t v = rank; v < V; v += size) mine.push_back(v);
    }
    LocalRows rows;
    rows.reserve(a.dist == "dynamic" ? V : static_cast<int64_t>(mine.size()), T, AS);
    std::vector<ThreadStat> tstats(team);

    std::vector<int> teams(size);
    MPI_Allgather(&team, 1, MPI_INT, teams.data(), 1, MPI_INT, MPI_COMM_WORLD);
    MPI_Comm dcomm;
    MPI_Comm_dup(MPI_COMM_WORLD, &dcomm);
    Dispenser disp(dcomm, rank, V, a.chunk);
    std::thread server;

    MPI_Barrier(MPI_COMM_WORLD);
    const auto c0 = clk::now();
    if (a.dist == "dynamic" && rank == 0 && size > 1) {
      int remote = 0;
      for (int r = 1; r < size; ++r) remote += teams[r];
      server = std::thread([&disp, remote] { disp.serve(remote); });
    }
#pragma omp parallel
    {
      const int tid = omp_get_thread_num();
      ThreadStat st;
      st.cpu_start = current_cpu();
      const auto tb = clk::now();
      auto run = [&](int64_t v, int64_t slot) {
        backtest_variant(P, vt, pp, v, &rows.port[slot * T], &rows.bs[slot * AS], &rows.bq[slot * AS]);
        rows.variant[slot] = v;
        ++st.variants;
      };
      if (a.dist == "dynamic") {
        for (int64_t v0 = disp.fetch(tid); v0 < V; v0 = disp.fetch(tid))
          for (int64_t v = v0; v < std::min(V, v0 + a.chunk); ++v) run(v, rows.used.fetch_add(1));
      } else {
#pragma omp for schedule(runtime) nowait
        for (int64_t i = 0; i < static_cast<int64_t>(mine.size()); ++i) run(mine[i], i);
      }
      st.busy_s = secs(tb, clk::now());
      st.cpu_end = current_cpu();
      tstats[tid] = st;
    }
    if (a.dist != "dynamic") rows.used = static_cast<int64_t>(mine.size());
    const auto c1 = clk::now();
    if (server.joinable()) server.join();
    MPI_Barrier(MPI_COMM_WORLD);
    const auto c2 = clk::now();
    const int64_t nloc = rows.used;

    // --- results hash (order-independent, no data movement) -----------------------------------
    uint64_t h = 0, hsum = 0;
    for (int64_t s = 0; s < nloc; ++s)
      h += variant_hash(rows.variant[s], &rows.port[s * T], T, &rows.bs[s * AS], &rows.bq[s * AS], AS);
    MPI_Reduce(&h, &hsum, 1, MPI_UINT64_T, MPI_SUM, 0, MPI_COMM_WORLD);

    // --- CSCV ----------------------------------------------------------------------------------
    CscvOutput cs;
    double cscv_wall = 0, rebalance_s = 0;
    if (a.cscv != "none") {
      CscvInput in;
      in.S = static_cast<int>(S);
      if (a.cscv == "asset") {
        in.n_global = V * A;
        in.gid.resize(nloc * A);
        in.n.resize(nloc * AS);
        in.s1.resize(nloc * AS);
        in.s2.resize(nloc * AS);
        for (int64_t s = 0; s < nloc; ++s)
          for (int64_t aa = 0; aa < A; ++aa) {
            const int64_t i = s * A + aa;
            in.gid[i] = rows.variant[s] * A + aa;
            for (int64_t b = 0; b < S; ++b) {
              in.n[i * S + b] = static_cast<double>(pp.bcount[aa * S + b]);
              in.s1[i * S + b] = rows.bs[s * AS + aa * S + b];
              in.s2[i * S + b] = rows.bq[s * AS + aa * S + b];
            }
          }
      } else {  // portfolio level: block stats of each variant's portfolio return series
        in.n_global = V;
        in.gid.resize(nloc);
        in.n.resize(nloc * S);
        in.s1.resize(nloc * S);
        in.s2.resize(nloc * S);
        for (int64_t s = 0; s < nloc; ++s) {
          in.gid[s] = rows.variant[s];
          const double* x = &rows.port[s * T];
          for (int64_t b = 0; b < S; ++b) {
            double s1 = 0, s2 = 0;
            for (int64_t t = pp.edges[b]; t < pp.edges[b + 1]; ++t) {
              s1 += x[t];
              s2 += x[t] * x[t];
            }
            in.n[s * S + b] = static_cast<double>(pp.blen);
            in.s1[s * S + b] = s1;
            in.s2[s * S + b] = s2;
          }
        }
      }
      MPI_Barrier(MPI_COMM_WORLD);
      const auto k0 = clk::now();
      if (a.cscv_rebalance && size > 1) in = cscv_rebalance(in, MPI_COMM_WORLD);  // no-op for 1 rank
      const auto k1 = clk::now();
      cs = cscv_mpi(in, MPI_COMM_WORLD, a.cscv_batch);
      cscv_wall = secs(k0, clk::now());
      rebalance_s = secs(k0, k1);
    }

    // --- per-rank statistics -------------------------------------------------------------------
    RankStat rs{};
    rs.load_s = load_s;
    rs.compute_s = secs(c0, c1);
    rs.wait_s = secs(c1, c2);
    for (const ThreadStat& t : tstats) rs.busy_max_s = std::max(rs.busy_max_s, t.busy_s), rs.busy_mean_s += t.busy_s;
    rs.busy_mean_s /= std::max(team, 1);
    rs.cscv_compute_s = cs.compute_s;
    rs.cscv_comm_s = cs.comm_s;
    rs.variants = nloc;
    rs.threads = team;
    rs.cpu_first = tstats.empty() ? -1 : tstats[0].cpu_start;
    gethostname(rs.host, sizeof rs.host - 1);
    std::vector<RankStat> all(rank == 0 ? size : 0);
    MPI_Gather(&rs, sizeof rs, MPI_BYTE, all.data(), sizeof rs, MPI_BYTE, 0, MPI_COMM_WORLD);

    // --- optional gather of all rows to rank 0 and HDF5 write -----------------------------------
    const bool write = a.out != "none";
    Results R;
    double gather_s = 0;
    if (write) {
      const auto g0 = clk::now();
      MPI_Datatype row_T, row_AS;
      MPI_Type_contiguous(static_cast<int>(T), MPI_DOUBLE, &row_T);
      MPI_Type_contiguous(static_cast<int>(AS), MPI_DOUBLE, &row_AS);
      MPI_Type_commit(&row_T);
      MPI_Type_commit(&row_AS);
      const int n = static_cast<int>(nloc);
      std::vector<int> cnt(size), dsp(size);
      MPI_Gather(&n, 1, MPI_INT, cnt.data(), 1, MPI_INT, 0, MPI_COMM_WORLD);
      for (int r = 1; r < size; ++r) dsp[r] = dsp[r - 1] + cnt[r - 1];
      std::vector<int64_t> ids(rank == 0 ? V : 0);
      std::vector<double> port(rank == 0 ? V * T : 0), bs(rank == 0 ? V * AS : 0), bq(rank == 0 ? V * AS : 0);
      MPI_Gatherv(rows.variant.data(), n, MPI_INT64_T, ids.data(), cnt.data(), dsp.data(), MPI_INT64_T, 0, MPI_COMM_WORLD);
      MPI_Gatherv(rows.port.get(), n, row_T, port.data(), cnt.data(), dsp.data(), row_T, 0, MPI_COMM_WORLD);
      MPI_Gatherv(rows.bs.get(), n, row_AS, bs.data(), cnt.data(), dsp.data(), row_AS, 0, MPI_COMM_WORLD);
      MPI_Gatherv(rows.bq.get(), n, row_AS, bq.data(), cnt.data(), dsp.data(), row_AS, 0, MPI_COMM_WORLD);
      MPI_Type_free(&row_T);
      MPI_Type_free(&row_AS);
      if (rank == 0) {
        R.V = V; R.T = T; R.A = A; R.S = S;
        R.edges = pp.edges;
        R.bcount = pp.bcount;
        R.portfolio.resize(V * T);
        R.bsum.resize(V * AS);
        R.bsq.resize(V * AS);
        for (int64_t k = 0; k < V; ++k) {
          const int64_t v = ids[k];
          std::copy_n(&port[k * T], T, &R.portfolio[v * T]);
          std::copy_n(&bs[k * AS], AS, &R.bsum[v * AS]);
          std::copy_n(&bq[k * AS], AS, &R.bsq[v * AS]);
        }
      }
      gather_s = secs(g0, clk::now());
    }

    // --- report (rank 0) -------------------------------------------------------------------------
    if (rank == 0) {
      const double compute = secs(c0, c2);  // global sweep time: first start to last finish
      double cmax = 0, csum = 0, lmax = 0;
      std::vector<Json> per_rank;
      for (int r = 0; r < size; ++r) {
        const RankStat& x = all[r];
        cmax = std::max(cmax, x.compute_s);
        csum += x.compute_s;
        lmax = std::max(lmax, x.load_s);
        Json j;
        j.integer("rank", r).str("host", x.host).integer("threads", x.threads).integer("cpu_first", x.cpu_first)
            .integer("variants", x.variants).num("load_s", x.load_s).num("compute_s", x.compute_s)
            .num("wait_s", x.wait_s).num("busy_max_s", x.busy_max_s).num("busy_mean_s", x.busy_mean_s)
            .num("cscv_compute_s", x.cscv_compute_s).num("cscv_comm_s", x.cscv_comm_s);
        per_rank.push_back(j);
      }
      int nodes = 0;
      {
        std::vector<std::string> hosts;
        for (const RankStat& x : all) hosts.emplace_back(x.host);
        std::sort(hosts.begin(), hosts.end());
        nodes = static_cast<int>(std::unique(hosts.begin(), hosts.end()) - hosts.begin());
      }
      const double backtests = static_cast<double>(V) * A;
      Json timings, mpi, omp, cscv;
      timings.num("load_s", lmax).num("compute_s", compute).num("cscv_s", cscv_wall).num("gather_s", gather_s)
          .num("total_s", compute + cscv_wall);
      mpi.integer("ranks", size).integer("nodes", nodes).str("dist", a.dist).integer("chunk", a.chunk)
          .integer("thread_level", provided).integer("dispenser_requests", disp.requests())
          .num("rank_imbalance", csum > 0 ? cmax * size / csum : 1.0)
          .array("per_rank", per_rank);
      omp.integer("threads", team).str("schedule", a.dist == "dynamic" ? "mpi-dynamic," + std::to_string(a.chunk)
                                                                       : omp_schedule_string())
          .str("proc_bind", omp_proc_bind_string())
          .num("imbalance", all[0].busy_mean_s > 0 ? all[0].busy_max_s / all[0].busy_mean_s : 1.0);
      if (a.cscv != "none") {
        int64_t loss = 0;
        for (double x : cs.sr_oos) loss += x < 0;
        cscv.str("level", a.cscv).num("pbo", cs.pbo).integer("n_splits", cs.n_splits)
            .integer("n_strategies", cs.n_strategies).integer("batch", cs.batch).integer("collectives", cs.collectives)
            .boolean("rebalance", a.cscv_rebalance).num("rebalance_s", rebalance_s)
            .num("prob_oos_loss", static_cast<double>(loss) / static_cast<double>(cs.n_splits))
            .num("wall_s", cscv_wall).num("compute_s_rank0", cs.compute_s).num("comm_s_rank0", cs.comm_s);
      }
      meta.str("engine", "mpi")
          .object("params", params_json(a.cfg))
          .str("data", a.data).str("variants", a.variants).integer("take", a.take)
          .integer("T", T).integer("A", A).integer("V", V).num("periods_per_year", P.periods_per_year)
          .num("backtests", backtests)
          .object("timings", timings).object("mpi", mpi).object("omp", omp)
          .num("bar_updates_per_s", backtests * static_cast<double>(T) / compute)
          .str("results_hash", hex64(hsum))
          .boolean("results_written", write)
          .str("finished", now_utc());
      if (a.cscv != "none") meta.object("cscv", cscv);
      const std::string js = meta.dump();
      if (write) save_results(a.out, R, vt, js);
      if (!a.timing_json.empty()) std::ofstream(a.timing_json) << js << "\n";
      if (!a.cscv_csv.empty() && a.cscv != "none") {
        std::ofstream f(a.cscv_csv);
        f << "split,best,sr_is,sr_oos,lambda\n";
        f.precision(17);
        for (int64_t j = 0; j < cs.n_splits; ++j)
          f << j << ',' << cs.best[j] << ',' << cs.sr_is[j] << ',' << cs.sr_oos[j] << ',' << cs.lambda[j] << '\n';
      }
      std::printf("mpi: ranks=%d nodes=%d threads=%d dist=%s V=%lld A=%lld T=%lld load=%.2fs compute=%.3fs "
                  "rank-imbalance=%.3f cscv=%s %.3fs (comm %.3fs, %lld collectives) pbo=%.4f hash=%s\n",
                  size, nodes, team, a.dist.c_str(), (long long)V, (long long)A, (long long)T, lmax, compute,
                  csum > 0 ? cmax * size / csum : 1.0, a.cscv.c_str(), cscv_wall, cs.comm_s,
                  (long long)cs.collectives, cs.pbo, hex64(hsum).c_str());
    }
    MPI_Comm_free(&dcomm);
  } catch (const std::exception& e) {
    std::fprintf(stderr, "hpcta_mpi[%d]: %s\n", rank, e.what());
    status = 1;
    MPI_Abort(MPI_COMM_WORLD, 1);
  }
  MPI_Finalize();
  return status;
}
