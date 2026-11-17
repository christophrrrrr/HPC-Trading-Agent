// Progress presentation, 24 Nov 2026: ~10 minutes, 13 slides, in the order of the professor's brief
// (problem, workload and why HPC; planned solution and technologies; what ran on SciTech; measurements;
// problems, division of work and plan). Native charts where we had them, report figures elsewhere.
//   NODE_PATH=.tools/slides/node_modules node docs/slides/build_progress.js
// Optional: APPLY_THEME=<path to apply_theme.js>, as for build_slides.js.
// Every number comes from the report (docs/report/main.tex) and the result files it cites.

const path = require("path");
const pptxgen = require("pptxgenjs");

const THEME = {
  name: "Group06 Terminal",
  headFontFace: "Calibri",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "0E1A2B", lt1: "FFFFFF", dk2: "1D3557", lt2: "EEF2F6",
    accent1: "E8A33D", accent2: "1B9AAA", accent3: "D1495B", accent4: "6C7A89",
    accent5: "8AB17D", accent6: "B5838D", hlink: "1B9AAA", folHlink: "6C7A89",
  },
};
const K = THEME.colors;
const OUT = path.join(__dirname, "Group06_Progress_Presentation.pptx");
const FIG = (n) => path.join(__dirname, "..", "figures", `${n}.png`);

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10 x 5.625 in
pres.author = "Group 06";
pres.title = "How Overfit Is Your Backtest? Progress review";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

// ---------------------------------------------------------------- layouts
pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: K.dk1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 1.35, w: 8.8, h: 1.3, fontSize: 40, bold: true,
      color: C.background1, valign: "bottom", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.6, y: 2.75, w: 8.8, h: 0.6, fontSize: 18,
      color: C.accent1, margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: K.lt1 },
  margin: [0.4, 0.5, 0.5, 0.5],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9.0, h: 0.7, fontSize: 26, bold: true,
      color: C.text1, valign: "middle", margin: 0 }, text: "" } },
    { text: { text: "Group 06 · How overfit is your backtest? · progress review, 24 Nov 2026",
      options: { x: 0.5, y: 5.2, w: 7, h: 0.3, fontSize: 10, color: K.accent4, margin: 0 } } },
  ],
  slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.3, fontSize: 10, color: K.accent4, align: "right" },
});
pres.defineSlideMaster({
  title: "CLOSING_DARK",
  background: { color: K.dk1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9.0, h: 0.7, fontSize: 26, bold: true,
      color: C.background1, valign: "middle", margin: 0 }, text: "" } },
  ],
  slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.3, fontSize: 10, color: K.accent4, align: "right" },
});

// ---------------------------------------------------------------- helpers
function badge(slide, n, x, y, name) { // the motif: an amber numbered circle
  slide.addShape(pres.shapes.OVAL, { x, y, w: 0.42, h: 0.42, fill: { color: C.accent1 }, line: { color: C.accent1 },
    objectName: name });
  slide.addText(String(n), { x, y, w: 0.42, h: 0.42, fontSize: 16, bold: true, color: C.text1, align: "center",
    valign: "middle", margin: 0, isTextBox: true, objectName: name + " number" });
}
function stat(slide, big, label, x, y, w, name, dark = false) {
  slide.addText(big, { x, y, w, h: 0.7, fontSize: 36, bold: true, color: dark ? C.accent1 : C.text2, margin: 0,
    valign: "bottom", isTextBox: true, objectName: name + " value" });
  slide.addText(label, { x, y: y + 0.72, w, h: 0.5, fontSize: 12, color: dark ? C.background2 : C.accent4, margin: 0,
    valign: "top", isTextBox: true, objectName: name + " label" });
}
function card(slide, x, y, w, h, name, fill = C.background2) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill },
    line: { color: fill }, objectName: name });
}
function titled(slide, x, y, w, h, head, body, name, opts = {}) {
  slide.addText([
    { text: head, options: { bold: true, fontSize: opts.hs || 13, color: opts.hc || C.text1, breakLine: true } },
    { text: body, options: { fontSize: opts.bs || 11, color: opts.bc || C.accent4 } },
  ], { x, y, w, h, margin: 0, valign: "top", isTextBox: true, paraSpaceAfter: 2, objectName: name });
}
function image(slide, name, x, y, w, ratio, alt) {
  slide.addImage({ path: FIG(name), x, y, w, h: w / ratio, altText: alt, objectName: alt });
}
const HEAD = (t) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text1 } } });

let s;

// ---------------------------------------------------------------- 1. title
pres.addSection({ title: "Title" });
s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Title" });
s.addText("How Overfit Is Your Backtest?", { placeholder: "title" });
s.addText("Progress review · parallel strategy sweeps and the Probability of Backtest Overfitting", { placeholder: "body" });
s.addText([
  { text: "Group 06", options: { bold: true, color: C.background1, breakLine: true } },
  { text: "Hernán Chacón Villaverde · Jad El Aawar · Adrià Fijo Garriga ·", options: { breakLine: true } },
  { text: "Alex Antonio Garcia Perdriau · Nicolás González Erales · Christoph Rintz" },
], { x: 0.6, y: 3.75, w: 8.8, h: 1.0, fontSize: 14, color: C.background2, margin: 0, valign: "top", isTextBox: true,
  objectName: "Authors" });
s.addNotes("Ten minutes in the order you asked for: the problem and why it needs HPC, our design and the parallel " +
  "technologies, what we ran on SciTech, the measurements, and then problems, division of work and the plan to " +
  "the December deadline.");

// ---------------------------------------------------------------- 2. the problem
pres.addSection({ title: "Problem, workload, why HPC" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Problem, workload, why HPC" });
s.addText("The problem: enough trials make any backtest look good", { placeholder: "title" });
s.addText([
  { text: "A trader backtests many parameter settings and keeps the best one. With enough trials, the best " +
    "in-sample result is mostly luck.", options: { breakLine: true, bullet: true } },
  { text: "CSCV (Bailey et al.) splits the history into 16 blocks, takes every half as in-sample: " +
    "C(16,8) = 12,870 splits.", options: { breakLine: true, bullet: true } },
  { text: "For each split: where does the in-sample winner rank out of sample? The share of splits where it " +
    "lands below the median is the Probability of Backtest Overfitting (PBO).", options: { breakLine: true, bullet: true } },
  { text: "Our question: how overfit is picking the best backtest, on real survivorship-free data, and which " +
    "selection rule survives?", options: { bullet: true } },
], { x: 0.5, y: 1.15, w: 4.6, h: 3.9, fontSize: 13, color: C.text1, margin: 0, valign: "top", paraSpaceAfter: 8,
  isTextBox: true, objectName: "Problem bullets" });
// CSCV diagnostic (US stocks, 12,870 splits): histogram of lambda = logit of the IS-best's OOS rank
// (results/real/us_eodhd_pit_top500/julia_25819/cscv_*_splits.csv), as in build_slides.js
const lamBins = ["-3", "", "-2", "", "-1", "", "0", "", "1", "", "2", "", "3", "", "4", "",
  "5", "", "6", "", "7"];
s.addChart(pres.charts.BAR, [
  { name: "best stock × strategy: PBO 0.46 (0.15 if well sampled)", labels: lamBins,
    values: [28, 287, 200, 1449, 267, 3695, 78, 438, 9, 3426, 23, 128, 0, 0, 413, 967, 186, 366, 617, 284, 9] },
  { name: "best strategy portfolio: PBO 0.13", labels: lamBins,
    values: [2, 13, 52, 79, 499, 976, 1033, 1160, 4277, 3347, 966, 376, 85, 5, 0, 0, 0, 0, 0, 0, 0] },
], { x: 5.4, y: 1.1, w: 4.1, h: 3.1, barDir: "col", barGrouping: "clustered", barGapWidthPct: 20,
  chartColors: [K.accent3, K.accent2], showTitle: true, title: "US stocks: where the in-sample winner ranks OOS",
  titleFontSize: 11, titleColor: K.dk1, titleFontFace: "+mn-lt", showLegend: true, legendPos: "b", legendFontSize: 9,
  legendFontFace: "+mn-lt", legendColor: K.dk1, catAxisTitle: "λ: left of 0 = below the OOS median (PBO = share left of 0)",
  showCatAxisTitle: true, catAxisTitleFontSize: 9, catAxisTitleColor: K.accent4, catAxisLabelColor: K.accent4,
  valAxisLabelColor: K.accent4, catAxisLabelFontSize: 8, valAxisLabelFontSize: 8, catAxisLabelFontFace: "+mn-lt",
  valAxisLabelFontFace: "+mn-lt", catAxisLabelFrequency: 2, valGridLine: { color: K.lt2, size: 0.75 },
  catGridLine: { style: "none" }, objectName: "CSCV lambda histogram" });
s.addText([
  { text: "1.43 → 0.20  ", options: { bold: true, fontSize: 18, color: C.text2 } },
  { text: "Sharpe ratio of the best backtest, in-sample → out of sample", options: { fontSize: 12, color: C.accent4 } },
], { x: 5.4, y: 4.3, w: 4.1, h: 0.7, margin: 0, valign: "top", isTextBox: true, objectName: "Haircut" });
s.addNotes("Everyone who backtests has this problem: try enough parameter settings and one looks brilliant by " +
  "chance. The standard test is CSCV: cut the history into 16 blocks, use every combination of 8 as in-sample, " +
  "12,870 splits, and check where the in-sample winner ranks on the other half. The share of splits where it ends " +
  "up below the median is the probability of backtest overfitting. On US stocks, picking the best stock-strategy " +
  "pair is overfit 46% of the time; picking the best strategy portfolio 13%. The best backtest keeps a seventh " +
  "of its Sharpe ratio out of sample.");

// ---------------------------------------------------------------- 3. workload and why HPC
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Problem, workload, why HPC" });
s.addText("Workload and datasets, and why this needs HPC", { placeholder: "title" });
const data = [
  ["US stocks, daily 2000–2026", "point-in-time top 500 of NYSE+NASDAQ incl. delisted names: 2,090 series × 6,726 bars"],
  ["Crypto, hourly 2018–2026", "point-in-time top 10 on Binance: 94 series × 76,656 bars"],
  ["Synthetic market (scaling runs)", "seeded: 1,000 assets × 5,040 bars, identical inputs for every job"],
];
data.forEach(([h, d], i) => {
  const y = 1.15 + i * 1.0;
  card(s, 0.5, y, 4.1, 0.88, `Dataset ${i + 1} card`);
  titled(s, 0.65, y + 0.1, 3.8, 0.72, h, d, `Dataset ${i + 1}`);
});
s.addTable([
  [HEAD("Phase"), HEAD("Size"), HEAD("Serial")],
  ["Sweep", "918 variants × 1,000 assets × 5,040 bars = 4.6·10⁹ bar updates", "242.5 s"],
  ["CSCV / PBO", "918,000 strategies × 12,870 splits", "134 s"],
  ["Sensitivity", "S = 8…20 blocks: up to 184,756 splits", "52 s on 32 cores"],
], { x: 4.85, y: 1.15, w: 4.65, colW: [1.05, 2.6, 1.0], fontSize: 12, color: C.text1, valign: "middle",
  border: { type: "solid", pt: 0.5, color: K.lt2 }, rowH: [0.45, 0.85, 0.75, 0.8], margin: [0.03, 0.06, 0.03, 0.06],
  objectName: "Workload table" });
card(s, 0.5, 4.2, 9.0, 0.85, "Why HPC card", C.text2);
s.addText([
  { text: "Why HPC: ", options: { bold: true, color: C.accent1 } },
  { text: "an ensemble of independent backtests (task-parallel over variants, data-parallel over assets) feeding a " +
    "reduction-heavy statistics phase. One run is ~6 min serial; the study runs it hundreds of times (scaling, " +
    "repetitions, sensitivity, two markets), and the splits grow as C(S, S/2).", options: { color: C.background1 } },
], { x: 0.7, y: 4.25, w: 8.6, h: 0.75, fontSize: 12, margin: 0, valign: "middle", isTextBox: true,
  objectName: "Why HPC text" });
s.addNotes("Three datasets. Real US stocks over 26 years, survivorship-free: about 1,600 of the 2,090 names were later " +
  "delisted, and we keep them because dropping them flatters every strategy. Hourly crypto. And a seeded synthetic market so every " +
  "scaling job sees identical inputs. The workload: one sweep is 4.6 billion bar updates, 4 minutes serially; the " +
  "CSCV over 918 thousand candidates is another 2 minutes. That alone is not HPC. What makes it HPC is that the " +
  "study needs hundreds of these runs, and the number of splits grows combinatorially with the block count: " +
  "184 thousand at 20 blocks. In the course's terms: an ensemble, task-parallel over variants, data-parallel over " +
  "assets, then a reduction-heavy phase; the metric is throughput and time to decision.");

// ---------------------------------------------------------------- 4. planned solution: algorithms and design
pres.addSection({ title: "Solution and technologies" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Solution and technologies" });
s.addText("Design: a five-stage pipeline around one validated kernel", { placeholder: "title" });
const stages = [
  ["Data", "Python: EODHD, Binance, Yahoo → point-in-time panels in HDF5"],
  ["Sweep", "C++ engine: 5 rule families × parameters, long/short and long-only = 918 variants"],
  ["CSCV / PBO", "rank of the in-sample winner out of sample, 12,870 splits"],
  ["Tests", "White's Reality Check, Hansen's SPA, Deflated Sharpe, block bootstrap"],
  ["Agents", "walk-forward: best backtest, top-k, equal weight, online Hedge"],
];
stages.forEach(([h, d], i) => {
  const x = 0.5 + i * 1.84;
  card(s, x, 1.2, 1.62, 1.6, `Stage ${i + 1} card`, i === 1 || i === 2 ? C.text2 : C.background2);
  const dark = i === 1 || i === 2;
  titled(s, x + 0.1, 1.3, 1.42, 1.45, h, d, `Stage ${i + 1}`,
    { hc: dark ? C.accent1 : C.text1, bc: dark ? C.background1 : C.accent4, bs: 10.5 });
  if (i < 4) s.addShape(pres.shapes.LINE, { x: x + 1.64, y: 2.0, w: 0.18, h: 0,
    line: { color: K.accent4, width: 1.5, endArrowType: "triangle" }, objectName: `Arrow ${i + 1}` });
});
s.addText("dark = the parallel engine (C++17: OpenMP, MPI, CUDA, OpenACC)", { x: 0.5, y: 2.88, w: 9, h: 0.25,
  fontSize: 10, italic: true, color: K.accent4, margin: 0, isTextBox: true, objectName: "Stage legend" });
const decisions = [
  ["Bit-checked kernel", "validated bit for bit against a NumPy reference; fixed summation order → the same results hash for any thread or rank count"],
  ["Two phases, two decompositions", "sweep split by variant (costs differ 26× → dynamic); CSCV split by strategy, rebalanced by count"],
  ["Sufficient statistics", "per-block sums replace full return series in the CSCV, so it fits in memory and distributes with one reduction"],
];
decisions.forEach(([h, d], i) => {
  const x = 0.5 + i * 3.05;
  badge(s, i + 1, x, 3.3, `Decision ${i + 1}`);
  titled(s, x + 0.52, 3.27, 2.4, 1.8, h, d, `Decision ${i + 1} text`);
});
s.addNotes("The application is a pipeline. Python prepares the data as point-in-time panels in HDF5. The C++ engine " +
  "runs the sweep: five families of trading rules, trend-following and mean-reversion, with their parameter grids, " +
  "918 variants. Then the CSCV, the statistical tests and the walk-forward agents. Three design decisions matter " +
  "for HPC. The kernel is checked bit for bit against a NumPy reference, and we fixed the summation order, so every " +
  "parallel run gives the same hash: correctness is testable. The two phases need different decompositions. And " +
  "the CSCV works on per-block sums, not full return series, which is what makes it distributable.");

// ---------------------------------------------------------------- 5. technologies and why
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Solution and technologies" });
s.addText("Parallel technologies, and why each one", { placeholder: "title" });
const box = (x, y, w, h, fill, title, sub, name, tc) => {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.1, fill: { color: fill }, line: { color: fill },
    objectName: name });
  s.addText([{ text: title, options: { bold: true, fontSize: 13, breakLine: true } }, { text: sub, options: { fontSize: 10.5 } }],
    { x: x + 0.15, y: y + 0.08, w: w - 0.3, h: 0.62, color: tc, margin: 0, valign: "top", isTextBox: true,
      objectName: name + " text" });
};
box(0.5, 1.15, 3.9, 2.8, C.text2, "MPI ranks (1–2 nodes)", "dynamic variant dispenser · custom Allreduce for CSCV · Alltoallv rebalance",
  "MPI box", C.background1);
box(0.72, 1.95, 3.46, 1.8, C.accent2, "OpenMP threads", "schedule(dynamic,1), pinned to cores", "OpenMP box", C.background1);
box(0.94, 2.78, 3.02, 0.82, C.background1, "Per-variant kernel", "O(1) rolling windows, bit-checked", "Kernel box", C.text1);
box(0.5, 4.1, 3.9, 0.95, C.accent1, "GPU: CUDA and OpenACC", "one thread per (variant, asset), float32 or float64", "GPU box", C.text1);
s.addTable([
  [HEAD("Technology"), HEAD("Why"), HEAD("Status")],
  ["OpenMP", "variants are independent and share read-only data; costs differ 26×, so dynamic scheduling", "final"],
  ["MPI", "a second node, and the CSCV's distributed reduction (custom Allreduce)", "final"],
  ["CUDA", "4.6·10⁹ independent per-asset scans: one GPU thread each", "final (standalone)"],
  ["OpenACC", "does a directive version reach CUDA speed with less code?", "tested: 1.8–2.6× slower"],
  ["UCX, parallel HDF5", "default MPI transport; parallel output", "dropped: slow path; 0.3 GB is enough serially"],
], { x: 4.65, y: 1.15, w: 4.85, colW: [1.05, 2.55, 1.25], fontSize: 10, color: C.text1, valign: "middle",
  border: { type: "solid", pt: 0.5, color: K.lt2 }, rowH: 0.62, margin: [0.03, 0.06, 0.03, 0.06],
  objectName: "Technology matrix" });
s.addNotes("Three CPU layers and a GPU path. MPI ranks pull variants from a dynamic dispenser, OpenMP threads inside " +
  "each rank, and the kernel. Why each: OpenMP because the variants are independent and share the data, and their " +
  "costs differ 26 times, so the schedule must be dynamic. MPI to use a second node and because the CSCV ends in " +
  "a global reduction. CUDA because every variant-asset pair is an independent scan, 4.6 billion of them. OpenACC " +
  "as the comparison: same kernel with directives; it works but is about twice as slow as CUDA. We dropped UCX, " +
  "the default MPI transport, and parallel HDF5, which we did not need.");

// ---------------------------------------------------------------- 6. what ran on SciTech
pres.addSection({ title: "Implemented and run on SciTech" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Implemented and run on SciTech" });
s.addText("What ran on SciTech: 95 Slurm jobs", { placeholder: "title" });
card(s, 0.5, 1.15, 2.75, 3.9, "Cluster card");
titled(s, 0.65, 1.25, 2.45, 3.7, "Two shared nodes",
  "julia: 2× AMD EPYC 9745 (Zen 5c), RTX PRO 6000 Blackwell\n\nhaskell: 2× AMD EPYC 9755 (Zen 5), 2× RTX 6000 Ada\n\n" +
  "Ethernet between them\n\nStudent QoS: 32 physical cores and 1 GPU per user (64 cores for one day in November)",
  "Cluster facts");
s.addChart(pres.charts.BAR, [{
  name: "jobs",
  labels: ["real-data runs", "tests", "MPI scaling", "builds", "OpenMP scaling", "cachegrind", "kernel bench",
    "GPU bench / profile", "baselines", "sensitivity", "MPI network probe", "reproduction check"],
  values: [20, 12, 12, 11, 10, 8, 5, 5, 5, 4, 2, 1],
}], { x: 3.4, y: 1.1, w: 3.05, h: 3.95, barDir: "bar", catAxisOrientation: "maxMin", chartColors: [K.accent2],
  barGapWidthPct: 40, showTitle: true, title: "Slurm jobs by type (logs in results/logs)", titleFontSize: 10,
  titleColor: K.dk1, titleFontFace: "+mn-lt", showLegend: false, showValue: true, dataLabelColor: K.dk1,
  dataLabelFontSize: 8, catAxisLabelColor: K.dk1, valAxisHidden: true, catAxisLabelFontSize: 8,
  catAxisLabelFontFace: "+mn-lt", valGridLine: { style: "none" }, catGridLine: { style: "none" },
  objectName: "Slurm job chart" });
card(s, 6.6, 1.15, 2.9, 2.1, "Script card", C.text1);
s.addText([
  "#SBATCH --nodes=2 --ntasks-per-node=32",
  "#SBATCH --cpus-per-task=2 --time=01:00:00",
  "source env/scitech/mpi.sh  # TCP, fast subnet",
  "export OMP_PLACES=cores OMP_PROC_BIND=close",
  "srun --mpi=pmix --cpu-bind=cores \\",
  "  build/scitech/hpcta_mpi --threads 32 \\",
  "  --dist dynamic --cscv asset --cscv-batch 64",
].map((t, i, a) => ({ text: t, options: { breakLine: i < a.length - 1 } })),
{ x: 6.7, y: 1.22, w: 2.75, h: 1.75, fontFace: "Consolas", fontSize: 7.5, color: C.background1, margin: 0,
  valign: "top", isTextBox: true, objectName: "Slurm excerpt" });
s.addText("slurm/mpi_scaling.sbatch, the 2 × 32 run (simplified)", { x: 6.7, y: 2.95, w: 2.75, h: 0.25,
  fontSize: 8, italic: true, color: K.lt2, margin: 0, isTextBox: true, objectName: "Slurm excerpt caption" });
s.addText([
  { text: "Builds and tests run as Slurm jobs too", options: { bullet: true, breakLine: true } },
  { text: "Same results hash in every OpenMP, MPI and GPU run", options: { bullet: true, breakLine: true } },
  { text: "REPRODUCE.md maps each figure to its job and command; checked from a clean clone", options: { bullet: true } },
], { x: 6.6, y: 3.4, w: 2.9, h: 1.65, fontSize: 11, color: C.text1, margin: 0, valign: "top", paraSpaceAfter: 4,
  isTextBox: true, objectName: "Evidence bullets" });
s.addNotes("Everything ran on SciTech's two nodes, which are different CPUs, Zen 5c and Zen 5, joined by Ethernet. " +
  "Our quota is 32 physical cores and one GPU; for one day this month the admins raised it to 64 so we could run " +
  "the two-node comparison properly. About 95 Slurm jobs, by type on the chart: real-data runs, tests, scaling " +
  "experiments, builds, profiling. On the right is the core of the two-node job script: two nodes, 32 tasks each, " +
  "TCP on the fast subnet, threads pinned to cores. Two kinds of evidence: every parallel run reproduces the same " +
  "results hash, and every figure in the report is mapped to its job and command in REPRODUCE.md.");

// ---------------------------------------------------------------- 7. measurements: OpenMP
pres.addSection({ title: "Measurements" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Measurements" });
s.addText("OpenMP: 29× on 32 cores, 55× on 64 (dynamic schedule)", { placeholder: "title" });
image(s, "omp_strong_scaling", 0.5, 1.1, 5.0, 946 / 738, "OpenMP strong and weak scaling figure");
stat(s, "29×", "on 32 cores, 91–92% efficiency on both nodes (dynamic schedule)", 5.9, 1.1, 3.6, "OMP 32");
stat(s, "55×", "on 64 cores, 86% (julia, one-day 128-CPU limit); 74.9× with SMT", 5.9, 2.4, 3.6, "OMP 64");
stat(s, "14×", "with the default static schedule: slowest thread 2.25× the mean", 5.9, 3.7, 3.6, "OMP static");
s.addNotes("Strong scaling of the sweep against the serial engine. With dynamic scheduling: 29 times on 32 cores, " +
  "91 to 92 percent efficiency on both nodes, and when we had 64 cores, 55 times at 86 percent. The Karp-Flatt " +
  "serial fraction stays at about 0.3 percent, so there is no growing overhead. The blue line is the default " +
  "static schedule: it stops at 14 times because the strategies differ 26 times in cost and some threads get all " +
  "the expensive ones; we measured per-thread busy time to show that. Weak scaling holds 87 to 93 percent.");

// ---------------------------------------------------------------- 8. measurements: MPI and two nodes
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Measurements" });
s.addText("MPI: a second node adds its cores at no network cost", { placeholder: "title" });
image(s, "node64", 0.6, 1.1, 8.8, 1183 / 473, "One node versus two nodes figure");
s.addText([
  { text: "16+16 cores: ", options: { bold: true } },
  { text: "as fast as one node.  " },
  { text: "32+32: ", options: { bold: true } },
  { text: "as fast as 64 on one node.  " },
  { text: "Distributed CSCV: ", options: { bold: true } },
  { text: "134 s → 4.96 s (27×)." },
], { x: 0.6, y: 4.8, w: 8.8, h: 0.35, fontSize: 12, color: C.text1, margin: 0, valign: "middle", isTextBox: true,
  objectName: "MPI summary" });
s.addNotes("The node question, which the temporary quota let us answer. Left, the OpenMP curve to 64 cores. Right, " +
  "sweep and CSCV times with one MPI rank per node. With the same 32 cores split over two nodes, 16 plus 16, the " +
  "time is the same as on one node: distributing fixed work over Ethernet costs nothing. With 32 plus 32 the sweep " +
  "takes 4.35 seconds, the same as 64 cores on one node: the second node adds its cores. The distributed CSCV " +
  "goes from 134 seconds to under 5, and only 0.13 seconds of that is communication.");

// ---------------------------------------------------------------- 9. measurements: GPU
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Measurements" });
s.addText("GPU: the whole sweep in 0.08 s, 24× the 32-core CPU", { placeholder: "title" });
image(s, "gpu_sizes", 0.5, 1.1, 9.0, 1277 / 469, "CPU versus GPU over problem size figure");
const gpu = [
  ["0.077 s", "CUDA float32 incl. transfers"],
  ["3×", "in float64: these GPUs are FP32 parts"],
  ["1.8–2.6×", "OpenACC slower than CUDA"],
  ["same PBO", "float32 changes no decision"],
];
gpu.forEach(([v, l], i) => {
  const x = 0.5 + i * 2.27;
  s.addText([
    { text: v, options: { bold: true, fontSize: 20, color: C.text2, breakLine: true } },
    { text: l, options: { fontSize: 11, color: C.accent4 } },
  ], { x, y: 4.45, w: 2.15, h: 0.7, margin: 0, valign: "top", isTextBox: true, objectName: `GPU stat ${i + 1}` });
});
s.addNotes("On one GPU each thread backtests one variant on one asset. Over problem size the GPU overtakes the " +
  "optimized CPU early; at full size the sweep takes 0.077 seconds including transfers, 24 times the 32-core CPU " +
  "and 3,100 times the naive serial engine. In double precision the gain is only 3 times, because these are " +
  "single-precision GPUs; single precision changes no PBO. OpenACC, with directives only, is about twice as slow " +
  "as CUDA after we fixed its loop mapping.");

// ---------------------------------------------------------------- 10. bottlenecks and optimization
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Measurements" });
s.addText("Bottlenecks and fixes: 242 s down to 1.86 s on the CPU", { placeholder: "title" });
s.addChart(pres.charts.BAR, [{
  name: "time per sweep (s)",
  // values sit in the category labels: data labels on a log axis are misplaced by some renderers
  labels: ["serial, naive: 242.5 s", "32 cores, static: 17.5 s", "32 cores, dynamic: 8.1–8.3 s",
    "+ asset-major layout: 7.35 s", "+ O(1) windows: 1.86 s", "GPU, CUDA float32: 0.077 s"],
  values: [242.5, 17.5, 8.10, 7.35, 1.86, 0.077],
}], { x: 0.5, y: 1.1, w: 5.4, h: 3.95, barDir: "bar", catAxisOrientation: "maxMin", valAxisLogScaleBase: 10,
  valAxisMinVal: 0.01, valAxisMaxVal: 1000, chartColors: [K.dk2], barGapWidthPct: 60,
  showTitle: true, title: "Time per sweep, seconds (log scale)", titleFontSize: 12, titleColor: K.dk1, titleFontFace: "+mn-lt",
  showLegend: false, catAxisLabelColor: K.dk1, valAxisLabelColor: K.accent4, catAxisLabelFontSize: 10,
  valAxisLabelFontSize: 10, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
  valGridLine: { color: K.lt2, size: 0.75 }, catGridLine: { style: "none" }, objectName: "Optimization ladder chart" });
const fixes = [
  ["Load imbalance", "costs differ 26× → dynamic scheduling: 2.15× at 32 threads"],
  ["Compute, not memory", "needs ≤ 9 of 90 GB/s (STREAM) → layout + O(1) windows: 4.5×"],
  ["Network path", "UCX picked 23 MB/s → TCP on the fast subnet: 1.17 GB/s"],
];
fixes.forEach(([h, d], i) => {
  const y = 1.15 + i * 0.78;
  badge(s, i + 1, 6.2, y + 0.02, `Fix ${i + 1}`);
  titled(s, 6.75, y, 2.75, 0.75, h, d, `Fix ${i + 1} text`, { bc: C.text2 });
});
// where a run spends its time (4 ranks x 8 threads, asset-level CSCV): julia_25500 r4t8 and julia_25570 run_asset
s.addChart(pres.charts.BAR, [
  { name: "sweep", labels: ["synthetic, naive", "stocks, O(1)"], values: [8.83, 1.15] },
  { name: "CSCV compute", labels: ["synthetic, naive", "stocks, O(1)"], values: [5.80, 3.17] },
  { name: "other (comm., load, gather)", labels: ["synthetic, naive", "stocks, O(1)"], values: [0.28, 0.35] },
], { x: 6.1, y: 3.5, w: 3.4, h: 1.55, barDir: "bar", barGrouping: "stacked", catAxisOrientation: "maxMin",
  chartColors: [K.dk2, K.accent3, K.accent4], barGapWidthPct: 40,
  showTitle: true, title: "Next bottleneck: CSCV is 71% of a run", titleFontSize: 11, titleColor: K.dk1,
  titleFontFace: "+mn-lt", showLegend: true, legendPos: "b", legendFontSize: 8, legendFontFace: "+mn-lt",
  legendColor: K.dk1, catAxisLabelColor: K.dk1, valAxisLabelColor: K.accent4, catAxisLabelFontSize: 9,
  valAxisLabelFontSize: 8, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
  valGridLine: { color: K.lt2, size: 0.75 }, catGridLine: { style: "none" }, objectName: "Time breakdown chart" });
s.addNotes("Three bottlenecks, each found by measurement. Load imbalance: per-thread busy times; dynamic scheduling, " +
  "2.15 times. Memory or compute: the cluster blocks hardware counters, so we measured STREAM bandwidth, 90 " +
  "gigabytes per second, against what the kernel needs, at most 9: it is compute-bound, so the fix was " +
  "algorithmic, running sums instead of recomputing every window, plus an asset-major layout: 4.5 times. Network: " +
  "the default MPI transport chose a 50 times slower path; forcing TCP on the fast subnet fixed it. Together: 242 " +
  "seconds to 1.86 on the CPU, 130 times. And the bottleneck moves: on real data the CSCV is now 71 percent of a run.");

// ---------------------------------------------------------------- 11. problems encountered
pres.addSection({ title: "Problems, work division, plan" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Problems, work division, plan" });
s.addText("Problems we hit, and what we changed", { placeholder: "title" });
const problems = [
  ["MPI transport", "UCX chose a 50× slower path and crashed at 16 ranks per node → ob1/TCP on the fast subnet"],
  ["OpenACC 38× slower", "the compiler report showed gang-only loop mapping → explicit gang/vector mapping"],
  ["Login-node builds", "a VM with a different CPU: binaries failed on the nodes → every build is a Slurm job"],
  ["Weak-scaling bug", "116–138% efficiency: an option silently capped the variant count → now an error"],
  ["No hardware counters", "perf and GPU counters blocked → per-thread timers, STREAM, cachegrind, Nsight Systems"],
  ["32-core quota", "planned 128 cores → redesigned around 1–32; a one-day raise gave the 64-core runs"],
];
problems.forEach(([h, d], i) => {
  const col = i % 3, row = Math.floor(i / 3);
  const x = 0.5 + col * 3.05, y = 1.15 + row * 1.98;
  card(s, x, y, 2.9, 1.85, `Problem ${i + 1} card`);
  badge(s, i + 1, x + 0.15, y + 0.15, `Problem ${i + 1}`);
  titled(s, x + 0.15, y + 0.67, 2.6, 1.15, h, d, `Problem ${i + 1} text`, { hs: 13, bs: 11 });
});
s.addNotes("What went wrong, all dated in our journal. The MPI default transport picked a slow network path and " +
  "crashed; we forced TCP on the fast subnet. OpenACC first ran 38 times slower; the compiler's mapping report " +
  "showed why. Binaries built on the login node failed on the compute nodes, which have a different CPU, so builds " +
  "became Slurm jobs. A bug made weak scaling look better than perfect; we found it because 138 percent is " +
  "impossible. Hardware counters are blocked, so we profiled with timers, STREAM and cachegrind. And the 32-core " +
  "quota meant redesigning the experiments; the one-day raise filled the gap.");

// ---------------------------------------------------------------- 12. division of work and plan
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Problems, work division, plan" });
s.addText("Division of work, status, and the plan to 15 December", { placeholder: "title" });
const TODO = { text: "[to fill in]", options: { color: C.accent3, italic: true } };
s.addTable([
  [HEAD("Member"), HEAD("Main contribution")],
  ["Hernán Chacón Villaverde", TODO], ["Jad El Aawar", TODO], ["Adrià Fijo Garriga", TODO],
  ["Alex Antonio Garcia Perdriau", TODO], ["Nicolás González Erales", TODO], ["Christoph Rintz", TODO],
], { x: 0.5, y: 1.15, w: 4.5, colW: [2.0, 2.5], fontSize: 11, color: C.text1, valign: "middle",
  border: { type: "solid", pt: 0.5, color: K.lt2 }, rowH: 0.5, margin: [0.03, 0.08, 0.03, 0.08],
  objectName: "Contribution table" });
card(s, 5.3, 1.15, 4.2, 1.85, "Done card");
titled(s, 5.45, 1.25, 3.95, 1.7, "Done",
  "Engine with OpenMP, MPI, CUDA, OpenACC · all scaling, profiling and optimization experiments incl. 64 cores · " +
  "real-data study on stocks and crypto · report draft with EuroHPC plan · REPRODUCE.md, tagged release",
  "Done text", { hc: C.accent5 });
card(s, 5.3, 3.15, 4.2, 1.9, "Next card", C.text2);
titled(s, 5.45, 3.25, 3.95, 1.75, "Until 15 December",
  "1. Fold in today's feedback\n2. Record the 10-minute final video\n3. Optional: which rule works on which " +
  "asset type, validated with nested CSCV (EuroHPC-sized)\n4. Check every submitted file opens; repo public",
  "Next text", { hc: C.accent1, bc: C.background1 });
s.addNotes("Division of work: [each member says in one sentence what they owned]. Status: the engine and all four " +
  "parallel versions work, all planned experiments ran, including the 64-core runs this month, and the report " +
  "draft exists. What is still missing is mostly delivery: your feedback, the recorded video, and a final check of " +
  "the submission. One open research question we may still run: does a different rule work on different kinds of " +
  "assets? Our first pass says no; the proper test needs a nested CSCV, which is the part that would need EuroHPC.");

// ---------------------------------------------------------------- 13. lessons and EuroHPC
pres.addSection({ title: "Lessons and EuroHPC" });
s = pres.addSlide({ masterName: "CLOSING_DARK", sectionTitle: "Lessons and EuroHPC" });
s.addText("Lessons so far, and the EuroHPC scale-up · questions?", { placeholder: "title" });
const lessons = [
  ["Measure before blaming", "the network was a wrong path, not slow hardware"],
  ["Decompose per phase", "the sweep balances time, the CSCV balances counts"],
  ["Read the compiler", "one OpenACC loop mapping cost 38×"],
  ["Test the claims", "survivors-only crypto: −47% becomes +3,142%"],
];
lessons.forEach(([h, d], i) => {
  const y = 1.2 + i * 0.95;
  badge(s, i + 1, 0.5, y + 0.02, `Lesson ${i + 1}`);
  titled(s, 1.05, y, 2.45, 0.85, h, d, `Lesson ${i + 1} text`, { hc: C.background1, bc: C.background2 });
});
s.addChart(pres.charts.BAR, [{
  name: "GPP node-hours",
  labels: ["weak scaling, 1–64 nodes", "porting, failed runs", "CSCV / network studies",
    "production + robustness", "strong scaling"],
  values: [190, 50, 50, 42, 21],
}], { x: 3.65, y: 1.15, w: 3.15, h: 3.85, barDir: "bar", catAxisOrientation: "maxMin", chartColors: [K.accent2],
  barGapWidthPct: 50, showTitle: true, title: "Where 353 CPU node-hours go (+13% margin → 400)", titleFontSize: 11, titleColor: K.lt1,
  titleFontFace: "+mn-lt", showLegend: false, showValue: true, dataLabelColor: K.lt1, dataLabelFontSize: 9,
  catAxisLabelColor: K.lt2, valAxisLabelColor: K.lt2, catAxisLabelFontSize: 9, valAxisLabelFontSize: 9,
  catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", valAxisMinVal: 0, valAxisMaxVal: 220,
  valGridLine: { color: K.dk2, size: 0.75 }, catGridLine: { style: "none" }, objectName: "EuroHPC budget chart" });
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 7.0, y: 1.2, w: 2.5, h: 3.8, rectRadius: 0.1, fill: { color: C.text2 },
  line: { color: C.text2 }, objectName: "EuroHPC card" });
s.addText("MareNostrum 5", { x: 7.2, y: 1.35, w: 2.15, h: 0.35, fontSize: 16, bold: true, color: C.background1,
  margin: 0, isTextBox: true, objectName: "EuroHPC title" });
s.addText("400 + 80", { x: 7.2, y: 1.75, w: 2.15, h: 0.6, fontSize: 30, bold: true, color: C.accent1, margin: 0,
  valign: "bottom", isTextBox: true, objectName: "Request value" });
s.addText("CPU + GPU node-hours, derived from our measured throughput", { x: 7.2, y: 2.4, w: 2.15, h: 0.6,
  fontSize: 11, color: C.background2, margin: 0, valign: "top", isTextBox: true, objectName: "Request label" });
s.addText([
  { text: "US top-1000 point-in-time stocks", options: { bullet: true, breakLine: true } },
  { text: "minute crypto: 1.2·10⁹ bars", options: { bullet: true, breakLine: true } },
  { text: "nested CSCV: rule × asset type", options: { bullet: true } },
], { x: 7.2, y: 3.15, w: 2.2, h: 1.7, fontSize: 11, color: C.background2, margin: 0, valign: "top", paraSpaceAfter: 4,
  isTextBox: true, objectName: "EuroHPC scope" });
s.addNotes("Four lessons so far: measure before blaming the network; two phases need two decompositions; read the " +
  "compiler's report; and test your claims, because survivorship bias turns a 47 percent loss into a 3,142 percent " +
  "gain. The scale-up plan for MareNostrum 5: wider stock universes, minute-level crypto and the nested CSCV, with " +
  "scaling to 64 nodes. 400 CPU and 80 GPU node-hours, derived from the throughput we measured; most of it is " +
  "scaling studies, not production. We would welcome your feedback, especially on what the final report and video " +
  "should emphasise. Thank you.");

// ---------------------------------------------------------------- write
(async () => {
  await pres.writeFile({ fileName: OUT });
  if (process.env.APPLY_THEME) {
    const { applyTheme } = require(process.env.APPLY_THEME);
    await applyTheme(OUT, THEME);
  }
  console.log("wrote", OUT);
})();
