# ENGINE SPEC — semantics every implementation must match

> **Status: v1.0 (2026-10-28).** This file is the contract between implementations. The NumPy reference
> (`src/hpcta/`), the serial/OpenMP/MPI C++ engine (`src/engine/`) and the CUDA/OpenACC kernels must
> produce **identical results** (float64: ≤ 1e-12 relative; see §9) for the same inputs. If something is
> ambiguous, fix it here first and then in code.

## 1. Vocabulary
| Symbol | Meaning |
|---|---|
| `T` | number of bars (time steps), index `t = 0..T-1` |
| `A` | number of assets, index `a` |
| `V` | number of strategy *variants* (family + parameters + mode), index `v` |
| *backtest* | one (variant, asset) pair. A sweep runs `V × A` backtests |
| *strategy* (for CSCV/agents) | either a **portfolio strategy** (one variant across all assets, `N = V`) or an **asset strategy** (one backtest, `N = V·A`) |
| `S` | number of CSCV blocks (even), giving `C(S, S/2)` splits |

## 2. Data model (canonical dataset, HDF5)
All panel arrays are **time-major `[T, A]`, C-order** (row `t` is contiguous over assets). This layout
lets the CPU vectorise across assets with SIMD and lets GPU threads read coalesced memory.

| Path | Type | Meaning |
|---|---|---|
| `/prices/close` | f8 `[T,A]` | close price; **NaN outside the listing interval** |
| `/prices/open` | f8 `[T,A]` | open price; NaN outside the listing interval |
| `/prices/volume` | f8 `[T,A]` | volume (universe construction only) |
| `/universe/mask` | u1 `[T,A]` | 1 = the asset may be *held* after the decision at bar `t` |
| `/assets/first`, `/assets/last` | i8 `[A]` | first / last bar with a valid price (inclusive) |
| `/assets/symbol` | str `[A]` | identifier |
| `/time/index` | i8 `[T]` | bar timestamp (unix seconds, UTC) |
| attrs on `/` | | `schema_version=1`, `name`, `source`, `periods_per_year`, `generator` (JSON), `created` |

Invariants (enforced by data preparation, checked by `validate_dataset`):
- Inside `[first, last]` prices are finite and > 0. Internal gaps are forward-filled during preparation,
  and the fill count is recorded in the attributes.
- `mask[t,a] = 1` implies `first ≤ t ≤ last`.

## 3. Variants
A variant is `(family: i4, params: f8[4], mode: i4)`. They are stored in `/variants/{family,params,mode}`.
Grids are defined in TOML (`configs/grids/*.toml`) and expanded by `hpcta make-grid`. Python is the single
source of truth for grids; C++ only reads the expanded table.

`mode`: `0 = long_short` (position ∈ {−1, 0, +1}), `1 = long_only` (negative positions become 0).

## 4. Strategy families (v1, close-price only)
All families compute a **target state** `q_t ∈ {−1, 0, +1}` at the close of bar `t`, using only
`close[first..t]`. Window statistics are over the last `n` closes *including* `t`:
`SMA_n(t) = mean(C[t-n+1..t])` and `STD_n(t)` = population std (ddof 0) over the same window.
`warmup` = the minimum `t − first` needed before the family may emit a non-zero state. A bar is
*valid* if `t − first ≥ warmup` and `t ≤ last`. On invalid bars `q_t = 0` and the state machine is reset to 0.

| id | family | params `p[0..3]` | rule | warmup | naive cost |
|---|---|---|---|---|---|
| 0 | `tsmom` | `L` | `q = sign(C[t] − C[t−L])` | `L` | O(1) |
| 1 | `ma_cross` | `F, S` (`F < S`) | `q = sign(SMA_F − SMA_S)`, `q = 0` if `\|SMA_F − SMA_S\| ≤ ε·\|SMA_S\|` | `S − 1` | O(F+S) |
| 2 | `donchian` | `N` | `hi = max C[t−N..t−1]`, `lo = min C[t−N..t−1]`; `q = +1` if `C[t] > hi`, `−1` if `C[t] < lo`, else `q_{t−1}` | `N` | O(N) |
| 3 | `zscore_mr` | `L, k_in, k_out` (`k_out < k_in`) | `z = (C[t] − SMA_L)/STD_L` (`z = 0` if `STD_L ≤ ε·\|SMA_L\|`). From 0: `−1` if `z > k_in`, `+1` if `z < −k_in`. Long: `−1` if `z > k_in`; else 0 if `z ≥ −k_out`; else stay. Short: `+1` if `z < −k_in`; else 0 if `z ≤ k_out`; else stay | `L − 1` | O(L) |
| 4 | `rsi_mr` | `N, lo, hi` | `Δ_i = C[i] − C[i−1]`; `G = mean(max(Δ,0))`, `Lo = mean(max(−Δ,0))` over `i = t−N+1..t`; `RSI = 100·G/(G+Lo)` (50 if `G+Lo = 0`). From 0: `+1` if `RSI < lo`, `−1` if `RSI > hi`. Long: 0 if `RSI ≥ 50`. Short: 0 if `RSI ≤ 50` | `N` | O(N) |

**Tie tolerance ε = 1e-10 (relative).** With flat or tick-quantised prices (e.g. hourly crypto, forward-filled
gaps) two moving averages can be mathematically equal and a window's standard deviation mathematically 0;
the computed values then differ from 0 only by rounding, and a decision based on them is noise. Such
values count as ties (no MA signal, z = 0). Without this rule the reference's own decisions depend on
summation order, and the O(1) kernel disagreed with it on 1.7% of crypto block sums (job 25520).

`sign(0) = 0`. Comparisons are strict, exactly as written. **Optimised implementations may use O(1)
incremental updates** (running sums, monotonic deques). They must still match the reference within §9
tolerance. Any decision flips caused by floating-point differences near thresholds are counted and
reported (see §9).

## 5. Positions and returns (per backtest)
Run-level parameters:
- `exec ∈ {next_open, next_close}`
- `cost_bps` (one-way, per unit of position change)
- `borrow_bps_annual`
- `periods_per_year`

1. **Held position:** `w_t = mode_filter(q_t)`. Then `w_t = 0` if `mask[t,a] = 0` or `t ≥ last[a]`.
   The internal state machine keeps running when masked; only the *held* position is forced to 0.
   (Forcing 0 at `t ≥ last` only liquidates at delisting. It gives no look-ahead advantage, because
   returns after `last` are 0 anyway.)
2. **Execution returns:** `P = open` for `next_open`, `P = close` for `next_close`.
   `x[t] = P[t]/P[t−1] − 1` for `first < t ≤ last`, else `0`.
3. **Strategy return on bar t** (decided at `t−2`, traded at `t−1`, earning `t−1 → t`):
   ```
   r[t] = w[t−2]·x[t] − c·|w[t−2] − w[t−3]| − b·max(−w[t−2], 0)
   c = cost_bps·1e−4,  b = borrow_bps_annual·1e−4 / periods_per_year,  w[<0] = 0
   ```
   For `next_open`: decided at close `t−2`, bought at open `t−1`, valued at open `t` → `x[t]`.
   For `next_close`: bought at close `t−1`, valued at close `t` → `x[t]`. Both reduce to the same formula.
4. **Delisting:** the last tradable price is the exit price. There is no recovery and no extra delisting
   loss (no CRSP delisting returns are available; documented limitation).

## 6. Outputs (results HDF5)
| Path | Type | Meaning |
|---|---|---|
| `/portfolio/returns` | f8 `[V,T]` | equal-capital sleeves: `R[v,t] = Σ_a r[v,a,t] / max(1, U[t−2])`, where `U[t] = Σ_a mask[t,a]` |
| `/blocks/sum`, `/blocks/sumsq` | f8 `[V,A,S]` | per-backtest block sufficient statistics of `r` |
| `/blocks/count` | i8 `[A,S]` | bars in the block where the asset is *alive*: `first+1 ≤ t ≤ min(last+2, T−1)` |
| `/blocks/edges` | i8 `[S+1]` | block boundaries |
| `/variants/*` | | copy of the variant table |
| `/debug/positions`, `/debug/returns` | `[V,T,A]` | optional, small runs only |
| attrs on `/` | | `run_metadata` (JSON, see §10) |

**Blocks:** `b = T // S`, `offset = T − S·b` (the leading remainder is dropped, since it sits inside the
warm-up anyway). Block `s` = bars `[offset + s·b, offset + (s+1)·b)`.

Equal-capital sleeves are implicitly rebalanced every bar at no cost. This is a documented simplification.

## 7. CSCV / PBO (Bailey, Borwein, López de Prado & Zhu, 2017)
Inputs: per-strategy block statistics `(n_s, Σr_s, Σr²_s)` for `s = 0..S−1`. For each of the `C(S, S/2)`
splits (IS block set `J`, OOS = complement):
1. `SR_IS[i]` = Sharpe of strategy `i` over the blocks in `J`, computed from the summed statistics:
   `μ = Σr/n`, `σ² = (Σr² − n·μ²)/(n−1)`, `SR = μ/σ` (0 if `σ ≤ 0` or `n < 2`). This equals the Sharpe of
   the concatenated series exactly, up to rounding.
2. `n* = argmax_i SR_IS[i]`. **Ties go to the lowest index**, which matches `MPI_MAXLOC`.
3. `rank = 1 + #{i : SR_OOS[i] < SR_OOS[n*]} + 0.5·#{i ≠ n* : SR_OOS[i] = SR_OOS[n*]}`;
   `ω = rank/(N+1)`; `λ = ln(ω/(1−ω))`.
4. **PBO = #{splits with λ ≤ 0} / #splits.** We also report the λ distribution, the IS-vs-OOS Sharpe pairs
   of `n*` (performance degradation slope) and P(SR_OOS[n*] < 0).

Splits are enumerated in lexicographic order of `J` (as `itertools.combinations(range(S), S/2)`), so
every implementation can be compared split by split.

**Summation order (bit-reproducibility).** Every sum over blocks or bars runs left to right, starting
from 0.0, in increasing block/bar index: the totals `Σ_s`, the IS sums `Σ_{s∈J}` (J ascending), and the
portfolio-level block statistics `Σ_{t∈block}`. OOS statistics are `total − IS`. The NumPy reference
does this with explicit column loops, not `ndarray.sum`, because NumPy's reduction order depends on
its version (1.26 sums 16 columns pairwise, 2.x sequentially). With this rule the C++ and MPI CSCV
match the reference bit for bit, independent of the NumPy version and the number of ranks.

## 8. Metrics
- Sharpe (annualised) = `mean/std(ddof=1) · √periods_per_year`
- total return (compounded)
- max drawdown on the compounded equity
- turnover = mean `|Δw|` per bar
- exposure = mean `|w|`

The Deflated Sharpe Ratio (Bailey & López de Prado, 2014) is computed on per-period Sharpe with
non-excess kurtosis; formulas are in `related-work.md`.

## 9. Correctness and tolerance
- float64 implementations must match the reference within ≤ 1e-12 relative on `/portfolio/returns` and
  the block statistics, with **zero decision flips** on the test datasets.
- CSCV: the IS-best strategy, its IS/OOS Sharpe ratios and the PBO must match the reference **exactly**
  (§7 summation order; `sqrt` is correctly rounded everywhere). `λ` may differ by a few ulps, because
  `log` is not correctly rounded and NumPy may use SVML's AVX-512 `log` while C++ uses glibc's.
- Lower-precision paths (float32, GPU) report:
  - the **decision agreement rate** (fraction of `(v,a,t)` with the same `w`);
  - the relative error of the block statistics.

  This is the precision sensitivity experiment.
- Property tests: (a) **no look-ahead**: changing prices after bar `t` must leave `w[0..t]` unchanged;
  (b) zero cost and flat positions give zero returns; (c) costs are charged exactly on position changes.

## 10. Run metadata (written by every run)
A JSON object with these fields:
- git SHA and dirty flag
- hostname and command line
- implementation and its version
- language/runtime versions
- compiler and flags (C++)
- loaded modules (`LOADEDMODULES`)
- all `SLURM_*` and `OMP_*` environment variables
- seed(s)
- input file SHA-256
- run parameters
- wall-clock timings per phase
- start/end timestamps (UTC)

## 11. Synthetic data (for scaling experiments, CI, and ground truth)
Counter-based RNG: `u = splitmix64(seed, stream, asset, t)`. Every number depends only on its
coordinates, so any rank or thread can generate any slice independently, and Python and C++ produce the
same streams. Model per asset:
- market factor `m_t = σ_m·g_t·ξ_t`, with a shared crisis regime `g_t ∈ {1, κ}` (2-state Markov chain)
- idiosyncratic AR(1) `u_t = φ_a·u_{t−1} + σ_a·ε_t`; log-return `r_t = μ_a + β_a·m_t + u_t`
- the market factor correlates the assets; without it diversification makes every long-only rule look spectacular
- assets come in three groups by idiosyncratic `φ`: **momentum** (`φ > 0`), **mean-reverting** (`φ < 0`) and **pure noise**
  (`φ = 0`), so we know the ground truth when testing PBO
- late listings, delistings and "bankruptcies" (crash before delisting)
- open = previous close × overnight move correlated with `r_t`

Exact formulas are in `src/hpcta/synthetic.py` and stay the reference for the C++ port.
