#pragma once
// Distributed CSCV / PBO on per-block sufficient statistics (ENGINE.md §7, Bailey et al. 2017).
//
// Strategies are spread over MPI ranks; each rank holds (n, Σr, Σr²) per block for its strategies.
// Splits are processed in batches of B:
//   1. every rank computes IS and OOS Sharpe ratios of its strategies for the B splits (OpenMP over
//      strategies) and its local IS-best per split (ties -> lowest global id, as NumPy's argmax);
//   2. one MPI_Allreduce with a custom op picks the global IS-best per split and carries its OOS Sharpe;
//   3. every rank counts its strategies with OOS Sharpe below / equal to the winner's;
//   4. one MPI_Allreduce(SUM) of the counts gives the winner's relative OOS rank -> logit lambda.
// So a run costs 2 * ceil(n_splits / B) collectives; B is the latency/memory trade-off (E3).
// Sums run in the same order as the NumPy reference, so the results are bit-identical to it.

#include <mpi.h>

#include <cstdint>
#include <vector>

namespace hpcta {

struct CscvInput {
  int S = 0;                      // blocks
  int64_t n_global = 0;           // strategies over all ranks
  std::vector<int64_t> gid;       // [N_local] global strategy ids
  std::vector<double> n, s1, s2;  // [N_local, S] count, Σr, Σr² per block
};

struct CscvOutput {
  double pbo = 0;
  int64_t n_splits = 0, n_strategies = 0, collectives = 0, batch = 0;
  double compute_s = 0, comm_s = 0;  // this rank: local work vs time inside collectives (incl. waiting)
  // Per split, valid on every rank (allreduced):
  std::vector<int64_t> best;
  std::vector<double> sr_is, sr_oos, lambda;
};

// Lexicographic S-choose-S/2 combinations, the order of itertools.combinations (ENGINE.md §7).
std::vector<int> cscv_splits(int S);

CscvOutput cscv_mpi(const CscvInput& in, MPI_Comm comm, int batch);

// Moves strategies so that rank r holds the contiguous id range [r*N/P, (r+1)*N/P) (one
// MPI_Alltoallv). The sweep balances *time* (dynamic distribution), which leaves ranks with unequal
// strategy *counts*; the CSCV cost is proportional to the count, so it is rebalanced first.
CscvInput cscv_rebalance(const CscvInput& in, MPI_Comm comm);

}  // namespace hpcta
