#include "hpcta/cscv.hpp"

#include <omp.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace hpcta {
namespace {
using clk = std::chrono::steady_clock;
double secs(clk::time_point a, clk::time_point b) { return std::chrono::duration<double>(b - a).count(); }

// Same expression order as cscv.sharpe_from_stats (NumPy): mu = s1/n, var = (s2 - n*mu*mu)/(n-1).
inline double sharpe(double n, double s1, double s2) {
  const double mu = s1 / n;
  const double var = (s2 - n * mu * mu) / (n - 1.0);
  return (n >= 2.0 && var > 0.0) ? mu / std::sqrt(var) : 0.0;
}

struct Best {
  double sr_is;
  int64_t gid;
  double sr_oos;
};

inline bool better(const Best& a, const Best& b) {
  return a.sr_is > b.sr_is || (a.sr_is == b.sr_is && a.gid < b.gid);
}

void best_op(void* in, void* inout, int* len, MPI_Datatype*) {
  const Best* a = static_cast<const Best*>(in);
  Best* b = static_cast<Best*>(inout);
  for (int k = 0; k < *len; ++k)
    if (better(a[k], b[k])) b[k] = a[k];
}
}  // namespace

std::vector<int> cscv_splits(int S) {
  if (S < 2 || S % 2) throw std::invalid_argument("CSCV needs an even number of blocks >= 2");
  const int H = S / 2;
  std::vector<int> out, c(H);
  for (int i = 0; i < H; ++i) c[i] = i;
  while (true) {
    out.insert(out.end(), c.begin(), c.end());
    int i = H - 1;
    while (i >= 0 && c[i] == S - H + i) --i;
    if (i < 0) break;
    ++c[i];
    for (int j = i + 1; j < H; ++j) c[j] = c[j - 1] + 1;
  }
  return out;
}

CscvInput cscv_rebalance(const CscvInput& in, MPI_Comm comm) {
  int P = 1, rank = 0;
  MPI_Comm_size(comm, &P);
  MPI_Comm_rank(comm, &rank);
  const int S = in.S, W = 3 * S;  // one strategy travels as [n(S), s1(S), s2(S)]
  const int64_t N = in.n_global, NL = static_cast<int64_t>(in.gid.size());
  auto start = [&](int r) { return static_cast<int64_t>(r) * N / P; };
  auto owner = [&](int64_t g) {
    int r = static_cast<int>(std::min<int64_t>(P - 1, g * P / std::max<int64_t>(N, 1)));
    while (r > 0 && start(r) > g) --r;
    while (r < P - 1 && start(r + 1) <= g) ++r;
    return r;
  };
  std::vector<int> scount(P, 0), rcount(P), sdisp(P, 0), rdisp(P, 0), dest(NL);
  for (int64_t i = 0; i < NL; ++i) ++scount[dest[i] = owner(in.gid[i])];
  MPI_Alltoall(scount.data(), 1, MPI_INT, rcount.data(), 1, MPI_INT, comm);
  for (int r = 1; r < P; ++r) {
    sdisp[r] = sdisp[r - 1] + scount[r - 1];
    rdisp[r] = rdisp[r - 1] + rcount[r - 1];
  }
  const int64_t nr = rdisp[P - 1] + rcount[P - 1];
  std::vector<int64_t> sg(NL), rg(nr);
  std::vector<double> sv(NL * W), rv(nr * W);
  std::vector<int> fill(sdisp);
  for (int64_t i = 0; i < NL; ++i) {
    const int64_t k = fill[dest[i]]++;
    sg[k] = in.gid[i];
    std::copy_n(&in.n[i * S], S, &sv[k * W]);
    std::copy_n(&in.s1[i * S], S, &sv[k * W + S]);
    std::copy_n(&in.s2[i * S], S, &sv[k * W + 2 * S]);
  }
  MPI_Datatype row;
  MPI_Type_contiguous(W, MPI_DOUBLE, &row);
  MPI_Type_commit(&row);
  MPI_Alltoallv(sg.data(), scount.data(), sdisp.data(), MPI_INT64_T, rg.data(), rcount.data(), rdisp.data(),
                MPI_INT64_T, comm);
  MPI_Alltoallv(sv.data(), scount.data(), sdisp.data(), row, rv.data(), rcount.data(), rdisp.data(), row, comm);
  MPI_Type_free(&row);

  CscvInput out;
  out.S = S;
  out.n_global = N;
  out.gid = std::move(rg);
  out.n.resize(nr * S);
  out.s1.resize(nr * S);
  out.s2.resize(nr * S);
  for (int64_t i = 0; i < nr; ++i) {
    std::copy_n(&rv[i * W], S, &out.n[i * S]);
    std::copy_n(&rv[i * W + S], S, &out.s1[i * S]);
    std::copy_n(&rv[i * W + 2 * S], S, &out.s2[i * S]);
  }
  return out;
}

CscvOutput cscv_mpi(const CscvInput& in, MPI_Comm comm, int batch) {
  const int S = in.S, H = S / 2;
  const int64_t NL = static_cast<int64_t>(in.gid.size());
  const std::vector<int> split = cscv_splits(S);
  const int64_t J = static_cast<int64_t>(split.size()) / H;
  const int64_t B = std::max<int64_t>(1, std::min<int64_t>(batch, J));

  CscvOutput out;
  out.n_splits = J;
  out.n_strategies = in.n_global;
  out.batch = B;
  out.best.resize(J);
  out.sr_is.resize(J);
  out.sr_oos.resize(J);
  out.lambda.resize(J);

  MPI_Datatype best_t;
  MPI_Type_contiguous(sizeof(Best), MPI_BYTE, &best_t);
  MPI_Type_commit(&best_t);
  MPI_Op op;
  MPI_Op_create(best_op, 1, &op);

  // Totals over all blocks, summed in block order from 0.0 like ndarray.sum(axis=1).
  std::vector<double> tn(NL), t1(NL), t2(NL);
#pragma omp parallel for schedule(static)
  for (int64_t i = 0; i < NL; ++i) {
    double a = 0, b = 0, c = 0;
    for (int s = 0; s < S; ++s) {
      a += in.n[i * S + s];
      b += in.s1[i * S + s];
      c += in.s2[i * S + s];
    }
    tn[i] = a; t1[i] = b; t2[i] = c;
  }

  std::vector<double> oos(B * NL);
  std::vector<Best> best(B);
  std::vector<int64_t> counts(2 * B);  // [less..., equal...]
  const double neg_inf = -std::numeric_limits<double>::infinity();

  for (int64_t j0 = 0; j0 < J; j0 += B) {
    const int64_t nb = std::min(B, J - j0);
    const auto c0 = clk::now();
    std::fill(best.begin(), best.end(), Best{neg_inf, std::numeric_limits<int64_t>::max(), 0.0});
#pragma omp parallel
    {
      std::vector<Best> tb(nb, Best{neg_inf, std::numeric_limits<int64_t>::max(), 0.0});
#pragma omp for schedule(static)
      for (int64_t i = 0; i < NL; ++i) {
        const double* n = &in.n[i * S];
        const double* s1 = &in.s1[i * S];
        const double* s2 = &in.s2[i * S];
        for (int64_t b = 0; b < nb; ++b) {
          const int* Jb = &split[(j0 + b) * H];
          double ni = 0, a = 0, q = 0;
          for (int k = 0; k < H; ++k) {
            ni += n[Jb[k]];
            a += s1[Jb[k]];
            q += s2[Jb[k]];
          }
          const Best cand{sharpe(ni, a, q), in.gid[i], sharpe(tn[i] - ni, t1[i] - a, t2[i] - q)};
          oos[b * NL + i] = cand.sr_oos;
          if (better(cand, tb[b])) tb[b] = cand;
        }
      }
#pragma omp critical
      for (int64_t b = 0; b < nb; ++b)
        if (better(tb[b], best[b])) best[b] = tb[b];
    }
    const auto c1 = clk::now();
    MPI_Allreduce(MPI_IN_PLACE, best.data(), static_cast<int>(nb), best_t, op, comm);
    const auto c2 = clk::now();

    std::fill(counts.begin(), counts.end(), 0);
    int64_t* less = counts.data();
    int64_t* equal = counts.data() + B;
    for (int64_t b = 0; b < nb; ++b) {
      const double o = best[b].sr_oos;
      const double* x = &oos[b * NL];
      int64_t l = 0, e = 0;
#pragma omp parallel for schedule(static) reduction(+ : l, e)
      for (int64_t i = 0; i < NL; ++i) {
        l += x[i] < o;
        e += x[i] == o;
      }
      less[b] = l;
      equal[b] = e;
    }
    const auto c3 = clk::now();
    MPI_Allreduce(MPI_IN_PLACE, counts.data(), static_cast<int>(2 * B), MPI_INT64_T, MPI_SUM, comm);
    const auto c4 = clk::now();
    out.collectives += 2;
    out.compute_s += secs(c0, c1) + secs(c2, c3);
    out.comm_s += secs(c1, c2) + secs(c3, c4);

    for (int64_t b = 0; b < nb; ++b) {
      const double ties = static_cast<double>(equal[b] - 1);  // the winner itself is not a tie
      const double w = (1.0 + static_cast<double>(less[b]) + 0.5 * ties) / (static_cast<double>(in.n_global) + 1.0);
      out.best[j0 + b] = best[b].gid;
      out.sr_is[j0 + b] = best[b].sr_is;
      out.sr_oos[j0 + b] = best[b].sr_oos;
      out.lambda[j0 + b] = std::log(w / (1.0 - w));
    }
  }
  int64_t le0 = 0;
  for (double l : out.lambda) le0 += l <= 0.0;
  out.pbo = static_cast<double>(le0) / static_cast<double>(J);

  MPI_Op_free(&op);
  MPI_Type_free(&best_t);
  return out;
}

}  // namespace hpcta
