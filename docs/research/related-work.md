# Related work, tools and target system (researched 2026-10-28)

[V] = checked against a primary source. [M] = from memory or secondary sources, so check before citing.

## Papers
| Paper | Use in our project |
|---|---|
| Bailey, Borwein, López de Prado & Zhu, "The Probability of Backtest Overfitting", *J. Computational Finance* 20(4), 2017, doi:10.21314/JCF.2016.322 [V] | **CSCV / PBO.** Input is the T×N returns matrix. Split it into S even blocks; each of the C(S,S/2) combinations is the in-sample (IS) set and its complement the out-of-sample (OOS) set. Take n\* = IS-best strategy, ω̄ = its relative OOS rank, λ = logit(ω̄). **PBO = P(λ ≤ 0).** S=16 gives 12,870 splits |
| Bailey & López de Prado, "The Deflated Sharpe Ratio", *JPM* 40(5), 2014 [formula V] | SR₀ = √V[SRₙ]·[(1−γ)Φ⁻¹(1−1/N) + γΦ⁻¹(1−1/(Ne))]; DSR = Φ((SR̂−SR₀)√(T−1)/√(1−γ̂₃SR̂+((γ̂₄−1)/4)SR̂²)). Needs N independent trials, V[SR], skew, kurtosis (non-excess), T. SR is per period |
| Harvey & Liu, "Backtesting", *JPM* 42(1), 2015 [V] | Sharpe haircut via multiple-testing adjustment (Bonferroni / Holm / BHY) |
| White (2000) Reality Check; Hansen (2005) SPA; Romano & Wolf (2005); Sullivan, Timmermann & White (1999, ~7,800 technical rules) [M] | Bootstrap "is the best of N rules better than the benchmark?" tests. Cost ≈ B × N × T: with B=1000, N=10⁶, T=5000 that is ~5·10¹² ops. **A heavy, embarrassingly parallel GPU/MPI workload** |
| Moskowitz, Ooi & Pedersen, "Time series momentum", *JFE* 104(2), 2012 [M] | TSMOM: 12-month lookback; positions scaled to 40% ex-ante vol (EWMA, centre of mass 60 days) |
| Jegadeesh & Titman, *JF* 48(1), 1993 [M] | Cross-sectional momentum, J/K formation and holding periods with a skip period |
| Gatev, Goetzmann & Rouwenhorst, "Pairs Trading", *RFS* 19(3), 2006 [M] | Distance method: 12-month formation, 6-month trading, 2σ entry, wait one day |
| López de Prado, *Advances in Financial Machine Learning*, 2018 [M] | Meta-labeling; triple-barrier labelling; purged and embargoed k-fold CV; combinatorial purged CV (CPCV) |
| Freund & Schapire (Hedge, 1997); Helmbold et al. (EG, 1998); Cover (1991); Li & Hoi survey (2014) [M] | Online-learning ensemble agents with regret bounds |
| Moreira & Muir, "Volatility-managed portfolios", *JF* 72(4), 2017 [M] | Volatility-targeting overlay |
| AQR (Frazzini, Israel, Moskowitz), trading costs, SSRN 3229719 [V] | Live market impact: mean ~9 bps, median ~6 bps |
| STAC-A3 benchmark; NVIDIA DGX-2 result (20M simulations × 50 instruments in 60 min) | Only vendor benchmarks exist; peer-reviewed literature on HPC backtesting is thin, which supports our novelty argument |

## Open-source projects (status 2026-10)
| Project | Status | Role for us |
|---|---|---|
| vectorbt 1.2.0 (2026-10-19) | active; Apache-2.0 + Commons Clause | **Correctness oracle** (`Portfolio.from_signals`), fast enough to cross-check thousands of variants |
| backtesting.py 0.6.6 | active, AGPL, single asset | – |
| zipline-reloaded 3.2.1 | active | – |
| NautilusTrader | very active, LGPL, event-driven | candidate execution layer for **future live trading** |
| LEAN (QuantConnect) | active | – |
| Backtrader | dormant since 2024 | avoid |
| R `pbo` 1.3.5, pypbo | stable / active (AGPL) | **Oracle for our CSCV/PBO implementation** |

Correctness strategy: (1) a naive pandas/NumPy loop as ground truth, (2) vectorbt to cross-check PnL and
fees, (3) R `pbo` / pypbo to cross-check PBO. The tolerance target is ~1e-10 in float64.

## MareNostrum 5 (BSC, Barcelona) — eventual target
- **GPP partition:** 6,408 nodes, each with 2× Xeon Platinum 8480+ (**112 cores**), 256 GB DDR5 (216 nodes have
  1 TB, 72 have HBM), 960 GB NVMe. NDR200 interconnect, with one adapter shared by 2 nodes (~100 Gb/s per node).
  The fat-tree is non-blocking within 2,160-node islands.
- **ACC partition:** 1,120 nodes, each with **4× H100 64 GB** + 2× Xeon 8460Y+ (80 cores), 512 GB, 4× NDR200
  (800 Gb/s).
- **Storage:** GPFS, 248 PB, 1.6 TB/s. Data goes in and out through `transfer1–4.bsc.es`.
- **Environment:** modules (`bsc/1.0`, EESSI). **No outgoing internet from login or compute nodes.**
  **Singularity only, without fakeroot** (images are built off-site). QoS names include `gp_debug`,
  `gp_ehpc` and `acc_ehpc`.
- **EuroHPC access:** Benchmark (monthly cut-off, 3 months), Development (monthly cut-off, 12 months,
  "small number of node-hours"), Regular (Mar/Sep), AI for Science (cut-offs 30 Oct 2026 and 11 Dec 2026).
  Portugal is in the MN5 consortium (FCT/RNCA national access).

## Realism defaults
- **Timing:** signal computed on the close at t, executed at the t+1 open (conservative variant: t+1 close).
  Ex-ante volatility only. Point-in-time universe.
- **Equity costs:** base 5–10 bps one-way. Sensitivity grid 0 / 5 / 10 / 20 / 30 bps. Short borrow ~25 bps/yr
  (general collateral).
- **Crypto costs:** Binance spot 0.10% taker (0.075% paid in BNB); USD-M futures 0.02% maker / 0.05% taker,
  plus perp funding; slippage on top.
- **Sizing:** volatility targeting (40% per asset as in MOP, or a 10–15% portfolio target).
