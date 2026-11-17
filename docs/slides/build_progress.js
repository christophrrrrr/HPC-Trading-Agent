// Progress presentation, 24 Nov 2026: ~10 minutes, 14 slides, in the order of the professor's brief
// (problem, workload and why HPC; planned solution and technologies; what ran on SciTech; measurements;
// problems, division of work and plan). Plain white style; native charts where we had them, report
// figures elsewhere.
//   NODE_PATH=.tools/slides/node_modules node docs/slides/build_progress.js
// Optional: APPLY_THEME=<path to apply_theme.js>, as for build_slides.js.
// Every number comes from the report (docs/report/main.tex) and the result files it cites.

const path = require("path");
const pptxgen = require("pptxgenjs");

const THEME = {
  name: "Group06 Plain",
  headFontFace: "Calibri",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "0E1A2B", lt1: "FFFFFF", dk2: "1D3557", lt2: "EEF2F6",
    accent1: "1B9AAA", accent2: "D1495B", accent3: "6C7A89", accent4: "1D3557",
    accent5: "8AB17D", accent6: "B5838D", hlink: "1B9AAA", folHlink: "6C7A89",
  },
};
const K = THEME.colors;
const INK = K.dk1, NAVY = K.dk2, TEAL = K.accent1, RED = K.accent2, GRAY = K.accent3, LIGHT = K.lt2;
const OUT = path.join(__dirname, "Group06_Progress_Presentation.pptx");
const FIG = (n) => path.join(__dirname, "..", "figures", `${n}.png`);

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10 x 5.625 in
pres.author = "Group 06";
pres.title = "Is the Best Trading Strategy Just Luck?";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };

pres.defineSlideMaster({
  title: "PLAIN",
  background: { color: K.lt1 },
  margin: [0.4, 0.5, 0.5, 0.5],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9.0, h: 0.7, fontSize: 26, bold: true,
      color: INK, valign: "middle", margin: 0 }, text: "" } },
    { line: { x: 0.5, y: 1.0, w: 9.0, h: 0, line: { color: TEAL, width: 1.5 } } },
  ],
  slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.3, fontSize: 10, color: GRAY, align: "right" },
});

// ---------------------------------------------------------------- helpers
const T = (s) => ({ text: s });
const B = (s) => ({ text: s, options: { bold: true } });
function bullets(slide, items, x, y, w, h, name, fontSize = 14, marks = false) {
  // items: array of arrays of runs; each item is one paragraph (with a bullet mark only for short lists:
  // the mark must sit on every run of the paragraph, or PowerPoint drops it)
  const runs = [];
  items.forEach((item, i) => item.forEach((r, j) => runs.push({ text: r.text, options: {
    ...(r.options || {}), bullet: marks ? true : undefined, breakLine: j === item.length - 1 && i < items.length - 1 } })));
  slide.addText(runs, { x, y, w, h, fontSize, color: INK, margin: 0, valign: "top", paraSpaceAfter: 8,
    isTextBox: true, objectName: name });
}
function image(slide, name, x, y, w, ratio, alt) {
  slide.addImage({ path: FIG(name), x, y, w, h: w / ratio, altText: alt, objectName: alt });
}
const HEAD = (t) => ({ text: t, options: { bold: true, color: K.lt1, fill: { color: NAVY } } });
const TABLE = { color: INK, valign: "middle", border: { type: "solid", pt: 0.5, color: "D5DCE3" },
  margin: [0.03, 0.08, 0.03, 0.08] };
const AXES = { titleFontFace: "+mn-lt", titleColor: INK, catAxisLabelColor: INK, valAxisLabelColor: GRAY,
  catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", valGridLine: { color: LIGHT, size: 0.75 },
  catGridLine: { style: "none" } };

let s;

// ---------------------------------------------------------------- 1. title
s = pres.addSlide({ masterName: "PLAIN" });
s.addText("Is the Best Trading Strategy Just Luck?", { x: 0.5, y: 1.2, w: 9.0, h: 0.9, fontSize: 38, bold: true,
  color: INK, margin: 0, valign: "bottom", isTextBox: true, objectName: "Title" });
s.addText("Backtesting 918 trading rules on 26 years of stocks and 8 years of crypto, in parallel on the SciTech " +
  "cluster, to measure how often the winning strategy is overfit", { x: 0.5, y: 2.2, w: 8.6, h: 0.8, fontSize: 18,
  color: TEAL, margin: 0, valign: "top", isTextBox: true, objectName: "Subtitle" });
s.addText([
  { text: "Group 06 · progress review, 24 November 2026", options: { bold: true, breakLine: true } },
  { text: "Hernán Chacón Villaverde · Jad El Aawar · Adrià Fijo Garriga · Alex Antonio Garcia Perdriau · " +
    "Nicolás González Erales · Christoph Rintz" },
], { x: 0.5, y: 3.9, w: 9.0, h: 0.9, fontSize: 13, color: GRAY, margin: 0, valign: "top", isTextBox: true,
  objectName: "Authors" });
s.addNotes("Our project asks a question every trader faces: when you test many trading strategies and one looks " +
  "great, is it skill or luck? We test 918 trading rules on 26 years of stocks and on crypto, and measure how " +
  "often the winner is overfit. That needs a lot of compute, which is the HPC part. Ten minutes in the order you " +
  "asked for: problem and why HPC, our design, what ran on SciTech, measurements, then problems and the plan.");

// ---------------------------------------------------------------- 2. trading intuition
s = pres.addSlide({ masterName: "PLAIN" });
s.addText("Trading rules, backtests, and the luck problem", { placeholder: "title" });
bullets(s, [
  [B("A trading rule "), T("turns past prices into buy and sell decisions, e.g. buy when a short moving average " +
    "crosses above a long one (trend), or buy after a sharp fall (mean reversion).")],
  [B("A backtest "), T("replays the rule on historical prices and scores it, here by the Sharpe ratio: return per " +
    "unit of risk.")],
  [T("Each rule has parameters. We test "), B("918 rule settings"), T(" on every asset, and the best one always " +
    "looks good in the past.")],
  [B("The question: "), T("does the winner keep winning on data it was not picked on?")],
], 0.5, 1.25, 5.0, 3.8, "Trading bullets");
s.addChart(pres.charts.BAR, [{ name: "Sharpe ratio", labels: ["years it was picked on", "the years after"],
  values: [1.43, 0.20] }], { x: 5.9, y: 1.2, w: 3.6, h: 3.85, barDir: "col", chartColors: [TEAL],
  barGapWidthPct: 60, showValue: true, dataLabelFontSize: 14, dataLabelColor: INK, dataLabelFormatCode: "0.00",
  showTitle: true, title: "Best US-stock backtest, Sharpe ratio", titleFontSize: 12, showLegend: false,
  catAxisLabelFontSize: 11, valAxisLabelFontSize: 9, valAxisMinVal: 0, valAxisMaxVal: 1.6, valAxisMajorUnit: 0.4,
  ...AXES, objectName: "Haircut chart" });
s.addNotes("First the trading side. A trading rule turns prices into decisions: for example, buy when a short " +
  "moving average crosses above a long one, which follows trends, or buy after a sharp fall, which bets on a " +
  "bounce. A backtest replays the rule on history and scores it; we use the Sharpe ratio, return per unit of " +
  "risk. Every rule has parameters, so we test 918 settings, and something always looks good in the past. " +
  "The chart is the punchline from our real stock data: picking the best backtest gives a Sharpe ratio of 1.43 " +
  "in the years it was picked on and 0.20 in the years after. It keeps a seventh. So: skill or luck?");

// ---------------------------------------------------------------- 3. CSCV / PBO
s = pres.addSlide({ masterName: "PLAIN" });
s.addText("How we measure overfitting: CSCV and PBO", { placeholder: "title" });
bullets(s, [
  [T("Cut the history into "), B("16 blocks"), T(".")],
  [T("Use 8 blocks to pick the best strategy, the other 8 to test it. Every way of choosing the 8 gives "),
    B("12,870 splits"), T(".")],
  [T("The "), B("Probability of Backtest Overfitting (PBO)"), T(" is the share of splits where the winner ends " +
    "up in the bottom half on the test blocks. 0.5 means picking the best is no better than a coin flip.")],
  [T("US stocks: picking the best stock and rule pair has "), B("PBO 0.46"), T("; picking the best portfolio of " +
    "rules, "), B("0.13"), T(".")],
], 0.5, 1.25, 4.6, 3.8, "CSCV bullets");
// lambda = logit of the in-sample winner's out-of-sample rank, 12,870 splits, US stocks
// (results/real/us_eodhd_pit_top500/julia_25819/cscv_*_splits.csv), as in build_slides.js
const lamBins = ["-3", "", "-2", "", "-1", "", "0", "", "1", "", "2", "", "3", "", "4", "",
  "5", "", "6", "", "7"];
s.addChart(pres.charts.BAR, [
  { name: "best stock × rule: PBO 0.46", labels: lamBins,
    values: [28, 287, 200, 1449, 267, 3695, 78, 438, 9, 3426, 23, 128, 0, 0, 413, 967, 186, 366, 617, 284, 9] },
  { name: "best rule portfolio: PBO 0.13", labels: lamBins,
    values: [2, 13, 52, 79, 499, 976, 1033, 1160, 4277, 3347, 966, 376, 85, 5, 0, 0, 0, 0, 0, 0, 0] },
], { x: 5.3, y: 1.2, w: 4.2, h: 3.85, barDir: "col", barGrouping: "clustered", barGapWidthPct: 20,
  chartColors: [RED, TEAL], showTitle: true, title: "Where the winner ranks on the test blocks (12,870 splits)",
  titleFontSize: 11, showLegend: true, legendPos: "b", legendFontSize: 10, legendFontFace: "+mn-lt", legendColor: INK,
  catAxisTitle: "left of 0 = bottom half (overfit), right of 0 = top half", showCatAxisTitle: true,
  catAxisTitleFontSize: 9, catAxisTitleColor: GRAY, catAxisLabelFontSize: 8, valAxisLabelFontSize: 8,
  catAxisLabelFrequency: 2, ...AXES, objectName: "CSCV histogram" });
s.addNotes("To turn skill or luck into a number we use combinatorially symmetric cross-validation, CSCV. Cut 26 " +
  "years into 16 blocks. Pick the best strategy on 8 of them and test it on the other 8, for every possible " +
  "choice: 12,870 splits. The probability of backtest overfitting is the share of splits where the winner lands " +
  "in the bottom half on the test data; 0.5 is a coin flip. Picking the single best stock and rule pair: 0.46, " +
  "almost a coin flip. Picking the best portfolio of rules: 0.13. The red bars left of zero are the overfit splits.");

// ---------------------------------------------------------------- 4. workload and why HPC
s = pres.addSlide({ masterName: "PLAIN" });
s.addText("Workload and datasets, and why this needs HPC", { placeholder: "title" });
s.addTable([
  [HEAD("Dataset"), HEAD("Size")],
  ["US stocks, daily, 2000–2026", "top 500 at each date incl. later-delisted names: 2,090 series × 6,726 days"],
  ["Crypto, hourly, 2018–2026", "top 10 at each date on Binance: 94 series × 76,656 hours"],
  ["Synthetic market", "1,000 assets × 5,040 days, seeded: the same input for every scaling job"],
], { x: 0.5, y: 1.25, w: 4.35, colW: [1.55, 2.8], fontSize: 11, rowH: [0.4, 0.75, 0.65, 0.65], ...TABLE,
  objectName: "Dataset table" });
s.addTable([
  [HEAD("Phase"), HEAD("Size"), HEAD("Serial time")],
  ["Backtests", "918 rules × 1,000 assets × 5,040 days = 4.6·10⁹ price updates", "242.5 s"],
  ["CSCV / PBO", "918,000 strategies × 12,870 splits", "134 s"],
  ["Sensitivity", "8 to 20 blocks: up to 184,756 splits", "52 s on 32 cores"],
], { x: 5.1, y: 1.25, w: 4.4, colW: [1.1, 2.3, 1.0], fontSize: 11, rowH: [0.4, 0.75, 0.65, 0.65], ...TABLE,
  objectName: "Workload table" });
s.addText([
  B("Why HPC: "),
  T("one full run takes about 6 minutes on one core, but the study needs hundreds of them (scaling, repetitions, " +
    "sensitivity, two markets), and the number of splits explodes with the number of blocks. The backtests are " +
    "independent (parallel over rules and assets); the statistics end in one large reduction."),
], { x: 0.5, y: 4.0, w: 9.0, h: 1.0, fontSize: 13, color: INK, margin: 0, valign: "top", isTextBox: true,
  objectName: "Why HPC" });
s.addNotes("Three datasets. Real US stocks over 26 years, survivorship-free: about 1,600 of the 2,090 names were " +
  "later delisted, and we keep them, because dropping them makes every strategy look better. Hourly crypto. And a " +
  "seeded synthetic market so every scaling job sees the same input. One set of backtests is 4.6 billion price " +
  "updates, 4 minutes on one core; the overfitting analysis another 2. That alone is not HPC. The study needs " +
  "hundreds of such runs, and the splits grow combinatorially: 184 thousand at 20 blocks. In course terms: an " +
  "ensemble, task-parallel over rules, data-parallel over assets, then a reduction-heavy phase.");

// ---------------------------------------------------------------- 5. design
s = pres.addSlide({ masterName: "PLAIN" });
s.addText("Design: a five-stage pipeline around one validated kernel", { placeholder: "title" });
const stages = [
  ["Data", "prices from EODHD, Binance, Yahoo, with who was in the universe on each date (Python, HDF5)"],
  ["Backtests", "5 rule families × parameters, long-short and long-only: 918 rules"],
  ["CSCV / PBO", "where the winner ranks on the test blocks, 12,870 splits"],
  ["Tests", "White's Reality Check, Hansen's SPA, block bootstrap"],
  ["Agents", "pick strategies from past backtests, then trade them forward"],
];
stages.forEach(([h, d], i) => {
  const x = 0.5 + i * 1.84, eng = i === 1 || i === 2;
  s.addShape(pres.shapes.RECTANGLE, { x, y: 1.25, w: 1.62, h: 1.5, fill: { color: eng ? TEAL : LIGHT },
    line: { color: eng ? TEAL : LIGHT }, objectName: `Stage ${i + 1} box` });
  s.addText([{ text: h, options: { bold: true, fontSize: 13, breakLine: true } }, { text: d, options: { fontSize: 10.5 } }],
    { x: x + 0.1, y: 1.33, w: 1.42, h: 1.35, color: eng ? K.lt1 : INK, margin: 0, valign: "top", isTextBox: true,
      objectName: `Stage ${i + 1} text` });
  if (i < 4) s.addShape(pres.shapes.LINE, { x: x + 1.64, y: 2.0, w: 0.18, h: 0,
    line: { color: GRAY, width: 1.5, endArrowType: "triangle" }, objectName: `Arrow ${i + 1}` });
});
bullets(s, [
  [T("The two teal stages are the parallel engine: C++17 with OpenMP, MPI, CUDA and OpenACC.")],
  [T("The engine is checked "), B("bit for bit"), T(" against a simple NumPy version, and the summation order is " +
    "fixed, so every parallel run gives the same results hash.")],
  [T("The two phases are split differently: backtests by rule (their costs differ 26×), the CSCV by strategy.")],
  [T("The CSCV works on per-block sums instead of full return series, so it fits in memory and needs one reduction.")],
], 0.5, 3.0, 9.0, 2.1, "Design bullets", 12.5);
s.addNotes("The application is a pipeline. Python fetches prices and stores them per date. The C++ engine runs " +
  "the backtests: five families of rules, trend-following and mean-reversion, each with a parameter grid, 918 " +
  "rules. Then the overfitting analysis, the statistical tests, and agents that pick strategies from past " +
  "backtests and trade them forward, like a trader would. For HPC three choices matter: correctness is testable because every " +
  "parallel run must give the same hash; the two phases need different splits of the work; and the CSCV works " +
  "on per-block sums, which is what makes it distributable.");

// ---------------------------------------------------------------- 6. technologies
s = pres.addSlide({ masterName: "PLAIN" });
s.addText("Parallel technologies, and why each one", { placeholder: "title" });
const box = (x, y, w, h, fill, line, title, sub, name, tc) => {
  s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: fill }, line: { color: line, width: 1 }, objectName: name });
  s.addText([{ text: title, options: { bold: true, fontSize: 13, breakLine: true } }, { text: sub, options: { fontSize: 10.5 } }],
    { x: x + 0.15, y: y + 0.08, w: w - 0.3, h: 0.62, color: tc, margin: 0, valign: "top", isTextBox: true,
      objectName: name + " text" });
};
box(0.5, 1.25, 3.9, 2.75, NAVY, NAVY, "MPI ranks (1–2 nodes)", "hand out rules dynamically; CSCV reduction",
  "MPI box", K.lt1);
box(0.72, 2.0, 3.46, 1.8, TEAL, TEAL, "OpenMP threads", "dynamic schedule, pinned to cores", "OpenMP box", K.lt1);
box(0.94, 2.8, 3.02, 0.8, K.lt1, K.lt1, "Backtest kernel", "one rule on one asset", "Kernel box", INK);
box(0.5, 4.15, 3.9, 0.9, LIGHT, "D5DCE3", "GPU: CUDA and OpenACC", "one GPU thread per rule and asset", "GPU box", INK);
s.addTable([
  [HEAD("Technology"), HEAD("Why"), HEAD("Status")],
  ["OpenMP", "rules are independent and share the price data; their costs differ 26×", "used"],
  ["MPI", "a second node, and the CSCV's global reduction", "used"],
  ["CUDA", "4.6·10⁹ independent price updates: one GPU thread per rule and asset", "used (separate binary)"],
  ["OpenACC", "same kernel with directives: less code than CUDA, but how fast?", "tested: 1.8–2.6× slower"],
  ["UCX; parallel HDF5", "MPI's default network layer; parallel output", "dropped"],
], { x: 4.65, y: 1.25, w: 4.85, colW: [1.15, 2.6, 1.1], fontSize: 10.5, rowH: 0.62, ...TABLE,
  objectName: "Technology table" });
s.addNotes("Three CPU layers and a GPU path. MPI ranks hand out rules dynamically, OpenMP threads run inside each " +
  "rank, and the kernel backtests one rule on one asset. Why each: OpenMP because the rules are independent and " +
  "share the data, and their costs differ 26 times, so the schedule must be dynamic. MPI to use a second node and " +
  "because the CSCV ends in a global reduction. CUDA because every rule-asset pair is independent, 4.6 billion " +
  "price updates. OpenACC as the comparison: same kernel with directives; it works but is about twice as slow. " +
  "We dropped UCX, MPI's default network layer, because it picked a slow path, and parallel HDF5, which we did not need.");

// ---------------------------------------------------------------- 7. what ran on SciTech
s = pres.addSlide({ masterName: "PLAIN" });
s.addText("What ran on SciTech: 95 Slurm jobs", { placeholder: "title" });
bullets(s, [
  [B("julia: "), T("2× AMD EPYC 9745 (Zen 5c), one RTX PRO 6000 GPU")],
  [B("haskell: "), T("2× AMD EPYC 9755 (Zen 5), two RTX 6000 Ada GPUs")],
  [B("Network: "), T("Ethernet; both nodes shared with other groups")],
  [B("Our quota: "), T("32 cores and 1 GPU; 64 cores for one day in November")],
], 0.5, 1.25, 2.8, 3.8, "Cluster bullets", 12);
s.addChart(pres.charts.BAR, [{
  name: "jobs",
  labels: ["real-data runs", "tests", "MPI scaling", "builds", "OpenMP scaling", "cachegrind", "kernel bench",
    "GPU bench / profile", "baselines", "sensitivity", "MPI network probe", "reproduction check"],
  values: [20, 12, 12, 11, 10, 8, 5, 5, 5, 4, 2, 1],
}], { x: 3.4, y: 1.15, w: 3.05, h: 3.95, barDir: "bar", catAxisOrientation: "maxMin", chartColors: [TEAL],
  barGapWidthPct: 40, showTitle: true, title: "Slurm jobs by type", titleFontSize: 11, showLegend: false,
  showValue: true, dataLabelColor: INK, dataLabelFontSize: 8, valAxisHidden: true, catAxisLabelFontSize: 8,
  ...AXES, valGridLine: { style: "none" }, objectName: "Slurm job chart" });
s.addShape(pres.shapes.RECTANGLE, { x: 6.6, y: 1.25, w: 2.9, h: 1.85, fill: { color: LIGHT }, line: { color: LIGHT },
  objectName: "Script box" });
s.addText([
  "#SBATCH --nodes=2 --ntasks-per-node=32",
  "#SBATCH --cpus-per-task=2 --time=01:00:00",
  "source env/scitech/mpi.sh",
  "export OMP_PLACES=cores OMP_PROC_BIND=close",
  "srun --mpi=pmix --cpu-bind=cores \\",
  "  build/scitech/hpcta_mpi --threads 32 \\",
  "  --dist dynamic --cscv asset",
].map((t, i, a) => ({ text: t, options: { breakLine: i < a.length - 1 } })),
{ x: 6.7, y: 1.33, w: 2.75, h: 1.7, fontFace: "Consolas", fontSize: 7.5, color: INK, margin: 0, valign: "top",
  isTextBox: true, objectName: "Slurm excerpt" });
bullets(s, [
  [T("Builds and tests run as Slurm jobs too.")],
  [T("Every OpenMP, MPI and GPU run gives the same results hash.")],
  [T("REPRODUCE.md maps each figure to its job and command.")],
], 6.6, 3.3, 2.9, 1.8, "Evidence bullets", 11, true);
s.addNotes("Everything ran on SciTech's two nodes, which have different CPUs and are joined by Ethernet. Our quota " +
  "is 32 cores and one GPU; for one day this month the admins raised it to 64 so we could run the two-node " +
  "comparison properly. About 95 Slurm jobs, by type on the chart. On the right is the core of the two-node job " +
  "script: two nodes, 32 tasks each, TCP on the fast subnet, threads pinned to cores. The evidence: every parallel " +
  "run reproduces the same results hash, and every figure in the report maps to its job in REPRODUCE.md.");

// ---------------------------------------------------------------- 8. OpenMP
s = pres.addSlide({ masterName: "PLAIN" });
s.addText("OpenMP: 29× on 32 cores, 55× on 64", { placeholder: "title" });
image(s, "omp_strong_scaling", 0.5, 1.15, 4.95, 946 / 738, "OpenMP strong and weak scaling figure");
bullets(s, [
  [B("29×"), T(" on 32 cores with a dynamic schedule, 91–92% efficiency on both nodes.")],
  [B("55×"), T(" on 64 cores (86%) during the one-day quota raise; 74.9× with hyper-threading.")],
  [B("14×"), T(" with the default static schedule: some threads get all the expensive rules, the slowest takes " +
    "2.25× the average.")],
  [B("87–93%"), T(" weak-scaling efficiency (more rules with more cores).")],
], 5.8, 1.3, 3.7, 3.8, "OpenMP bullets", 13);
s.addNotes("Speedup of the backtests against one core. With a dynamic schedule: 29 times on 32 cores, 91 to 92 " +
  "percent efficiency on both nodes, and with 64 cores, 55 times at 86 percent. The serial fraction stays around " +
  "0.3 percent, so there is no growing overhead. The blue line is the default static schedule: it stops at 14 " +
  "times because rules differ 26 times in cost and some threads get all the expensive ones; per-thread timings " +
  "showed that. Weak scaling holds 87 to 93 percent.");

// ---------------------------------------------------------------- 9. MPI and two nodes
s = pres.addSlide({ masterName: "PLAIN" });
s.addText("MPI: a second node adds its cores at no network cost", { placeholder: "title" });
image(s, "node64", 0.6, 1.15, 8.8, 1183 / 473, "One node versus two nodes figure");
s.addText([
  B("16+16 cores: "), T("as fast as 32 on one node.   "), B("32+32: "), T("as fast as 64 on one node.   "),
  B("Distributed CSCV: "), T("134 s → 4.96 s (27×)."),
], { x: 0.6, y: 4.75, w: 8.8, h: 0.35, fontSize: 12, color: INK, margin: 0, valign: "middle", isTextBox: true,
  objectName: "MPI summary" });
s.addNotes("The node question, which the temporary quota let us answer. Right panel: backtest and CSCV times with " +
  "one MPI rank per node. The same 32 cores split over two nodes, 16 plus 16, take the same time as on one node: " +
  "spreading fixed work over Ethernet costs nothing. With 32 plus 32 the backtests take 4.35 seconds, the same as " +
  "64 cores on one node: the second node adds its cores. The distributed CSCV goes from 134 seconds to under 5, " +
  "and only 0.13 seconds of that is communication.");

// ---------------------------------------------------------------- 10. GPU
s = pres.addSlide({ masterName: "PLAIN" });
s.addText("GPU: all backtests in 0.08 s, 24× the 32-core CPU", { placeholder: "title" });
image(s, "gpu_sizes", 0.5, 1.15, 9.0, 1277 / 469, "CPU versus GPU over problem size figure");
s.addText([
  B("0.077 s"), T(" in single precision including data transfers.   "), B("3×"),
  T(" in double precision: these GPUs are built for single precision.   "), B("OpenACC"),
  T(" is 1.8–2.6× slower than CUDA. Single precision changes no PBO."),
], { x: 0.5, y: 4.55, w: 9.0, h: 0.6, fontSize: 12, color: INK, margin: 0, valign: "top", isTextBox: true,
  objectName: "GPU summary" });
s.addNotes("On one GPU each thread backtests one rule on one asset. The GPU overtakes the optimized CPU early; at " +
  "full size all backtests take 0.077 seconds including transfers, 24 times the 32-core CPU and 3,100 times the " +
  "naive serial engine. In double precision the gain is only 3 times, because these are single-precision GPUs; " +
  "single precision changes no overfitting result. OpenACC, with directives only, is about twice as slow as CUDA.");

// ---------------------------------------------------------------- 11. bottlenecks and optimizations
s = pres.addSlide({ masterName: "PLAIN" });
s.addText("Bottlenecks and fixes: 242 s down to 1.86 s on the CPU", { placeholder: "title" });
s.addChart(pres.charts.BAR, [{
  name: "time (s)",
  // values sit in the category labels: data labels on a log axis are misplaced by some renderers
  labels: ["1 core, naive: 242.5 s", "32 cores, static: 17.5 s", "32 cores, dynamic: 8.1–8.3 s",
    "+ asset-major layout: 7.35 s", "+ O(1) windows: 1.86 s", "GPU, CUDA float32: 0.077 s"],
  values: [242.5, 17.5, 8.10, 7.35, 1.86, 0.077],
}], { x: 0.5, y: 1.15, w: 5.3, h: 3.95, barDir: "bar", catAxisOrientation: "maxMin", valAxisLogScaleBase: 10,
  valAxisMinVal: 0.01, valAxisMaxVal: 1000, chartColors: [NAVY], barGapWidthPct: 60,
  showTitle: true, title: "Time for all backtests, seconds (log scale)", titleFontSize: 12, showLegend: false,
  catAxisLabelFontSize: 10, valAxisLabelFontSize: 10, ...AXES, objectName: "Optimization ladder chart" });
s.addText([
  { text: "Load imbalance: ", options: { bold: true } },
  { text: "rule costs differ 26×, so a dynamic schedule (2.15× at 32 threads).", options: { breakLine: true } },
  { text: "Compute, not memory: ", options: { bold: true } },
  { text: "the kernel needs at most 9 of 90 GB/s, so we changed the algorithm: running sums instead of " +
    "recomputing every window, plus a better data layout (4.5×).", options: { breakLine: true } },
  { text: "Network: ", options: { bold: true } },
  { text: "MPI's default picked a 23 MB/s path; TCP on the fast subnet gives 1.17 GB/s." },
].map((r) => ({ ...r, options: { ...r.options, paraSpaceAfter: 8 } })),
{ x: 6.1, y: 1.25, w: 3.4, h: 2.45, fontSize: 11.5, color: INK, margin: 0, valign: "top", isTextBox: true,
  objectName: "Fixes" });
// where a run spends its time (4 ranks x 8 threads, asset-level CSCV): julia_25500 r4t8 and julia_25570 run_asset
s.addChart(pres.charts.BAR, [
  { name: "backtests", labels: ["synthetic, before", "stocks, after"], values: [8.83, 1.15] },
  { name: "CSCV", labels: ["synthetic, before", "stocks, after"], values: [5.80, 3.17] },
  { name: "other", labels: ["synthetic, before", "stocks, after"], values: [0.28, 0.35] },
], { x: 6.0, y: 3.75, w: 3.5, h: 1.35, barDir: "bar", barGrouping: "stacked", catAxisOrientation: "maxMin",
  chartColors: [NAVY, RED, GRAY], barGapWidthPct: 40, showTitle: true, title: "Next bottleneck: the CSCV (s)",
  titleFontSize: 10, showLegend: true, legendPos: "r", legendFontSize: 8, legendFontFace: "+mn-lt",
  legendColor: INK, catAxisLabelFontSize: 8, valAxisLabelFontSize: 8, ...AXES, objectName: "Time breakdown chart" });
s.addNotes("Three bottlenecks, each found by measurement. Load imbalance: per-thread timings; dynamic scheduling, " +
  "2.15 times. Memory or compute: the cluster blocks hardware counters, so we measured memory bandwidth, 90 " +
  "gigabytes per second, against what the kernel needs, at most 9. It is compute-bound, so the fix was " +
  "algorithmic: running sums instead of recomputing every moving average, plus a better layout, 4.5 times. " +
  "Network: MPI's default chose a slow path; forcing TCP on the fast subnet fixed it. Together 242 seconds to 1.86 " +
  "on the CPU, 130 times. And the bottleneck moves: now the overfitting analysis is 71 percent of a run.");

// ---------------------------------------------------------------- 12. problems
s = pres.addSlide({ masterName: "PLAIN" });
s.addText("Problems we hit, and what we changed", { placeholder: "title" });
s.addTable([
  [HEAD("What went wrong"), HEAD("What we changed")],
  ["MPI's default network layer (UCX) chose a 50× slower path and crashed at 16 ranks per node",
    "forced TCP on the fast subnet"],
  ["OpenACC ran 38× slower than it should: the compiler mapped the loops badly", "read the compiler report, set the loop mapping by hand"],
  ["Programs built on the login node (a different CPU) failed on the compute nodes", "every build runs as a Slurm job"],
  ["Weak scaling showed 116–138% efficiency: an option silently capped the number of rules", "it is now an error"],
  ["Hardware performance counters are blocked on the cluster", "per-thread timers, STREAM, cachegrind, Nsight Systems"],
  ["Quota of 32 cores instead of the 128 we planned for", "experiments redesigned for 1–32 cores; one-day raise for 64"],
], { x: 0.5, y: 1.25, w: 9.0, colW: [5.4, 3.6], fontSize: 12, rowH: [0.4, 0.58, 0.58, 0.58, 0.58, 0.58, 0.58],
  ...TABLE, objectName: "Problems table" });
s.addNotes("What went wrong, all dated in our journal. MPI's default network layer picked a slow path and crashed; " +
  "we forced TCP. OpenACC first ran 38 times slower; the compiler's report showed why. Programs built on the login " +
  "node failed on the compute nodes, which have a different CPU, so builds became Slurm jobs. A bug made weak " +
  "scaling look better than perfect; 138 percent is impossible, which is how we caught it. Hardware counters are " +
  "blocked, so we profiled with timers, STREAM and cachegrind. And the quota meant redesigning the experiments.");

// ---------------------------------------------------------------- 13. division of work and plan
s = pres.addSlide({ masterName: "PLAIN" });
s.addText("Division of work, status, and the plan to 15 December", { placeholder: "title" });
const TODO = { text: "[to fill in]", options: { color: RED, italic: true } };
s.addTable([
  [HEAD("Member"), HEAD("Main contribution")],
  ["Hernán Chacón Villaverde", TODO], ["Jad El Aawar", TODO], ["Adrià Fijo Garriga", TODO],
  ["Alex Antonio Garcia Perdriau", TODO], ["Nicolás González Erales", TODO], ["Christoph Rintz", TODO],
], { x: 0.5, y: 1.25, w: 4.5, colW: [2.0, 2.5], fontSize: 11, rowH: 0.5, ...TABLE, objectName: "Contribution table" });
s.addText("All planned experiments have run, including the 64-core runs, and the report draft is written. " +
  "Before 15 December:", { x: 5.3, y: 1.25, w: 4.2, h: 0.9, fontSize: 13, color: INK, margin: 0, valign: "top",
  isTextBox: true, objectName: "Status" });
bullets(s, [
  [T("fold in today's feedback")],
  [T("record the 10-minute final video")],
  [T("optional: does a different rule work on different kinds of stocks? A proper test needs a nested CSCV, " +
    "sized for EuroHPC")],
  [T("check that every submitted file opens; make the repository public")],
], 5.3, 2.25, 4.2, 2.8, "Plan bullets", 13, true);
s.addNotes("Division of work: [each member says in one sentence what they owned]. Status: the engine and all four " +
  "parallel versions work, all planned experiments ran, including the 64-core runs this month, and the report " +
  "draft exists. What is left is mostly delivery: your feedback, the video, and a final check. One research " +
  "question we may still run: does a different rule work on different kinds of stocks? Our first pass says no; the " +
  "proper test needs a nested CSCV, which is the part that would need EuroHPC.");

// ---------------------------------------------------------------- 14. lessons and EuroHPC
s = pres.addSlide({ masterName: "PLAIN" });
s.addText("Lessons so far, the EuroHPC plan, and questions", { placeholder: "title" });
bullets(s, [
  [B("Measure before blaming: "), T("the network was a wrong path, not slow hardware.")],
  [B("Split each phase its own way: "), T("backtests balanced by run time, the CSCV by number of strategies.")],
  [B("Read the compiler: "), T("one OpenACC loop mapping cost 38×.")],
  [B("Test the claims: "), T("crypto built from today's survivors turns −47% into +3,142%; on survivorship-free " +
    "data no rule significantly beats simply holding the market.")],
], 0.5, 1.25, 4.4, 3.85, "Lesson bullets", 13);
s.addChart(pres.charts.BAR, [{
  name: "CPU node-hours",
  labels: ["weak scaling, 1–64 nodes", "porting, failed runs", "CSCV and network studies",
    "production runs", "strong scaling"],
  values: [190, 50, 50, 42, 21],
}], { x: 5.2, y: 1.15, w: 4.3, h: 3.35, barDir: "bar", catAxisOrientation: "maxMin", chartColors: [TEAL],
  barGapWidthPct: 50, showTitle: true, title: "MareNostrum 5 request: 353 CPU node-hours + margin = 400",
  titleFontSize: 11, showLegend: false, showValue: true, dataLabelColor: INK, dataLabelFontSize: 9,
  catAxisLabelFontSize: 9, valAxisLabelFontSize: 9, valAxisMinVal: 0, valAxisMaxVal: 220, ...AXES,
  objectName: "EuroHPC budget chart" });
s.addText("Plus 80 GPU node-hours, all derived from our measured throughput: wider stock universes, minute-level " +
  "crypto, and the nested CSCV.", { x: 5.2, y: 4.55, w: 4.3, h: 0.6, fontSize: 11, color: GRAY, margin: 0,
  valign: "top", isTextBox: true, objectName: "EuroHPC note" });
s.addNotes("Four lessons: measure before blaming the network; each phase needs its own way of splitting the work; " +
  "read the compiler's report; and test your claims, because survivorship bias turns a 47 percent loss into a " +
  "3,142 percent gain, and on honest data no rule significantly beats simply holding the market. The scale-up plan for " +
  "MareNostrum 5: wider stock universes, minute-level crypto and the nested CSCV, with scaling to 64 nodes; 400 CPU " +
  "and 80 GPU node-hours, derived from the throughput we measured, mostly scaling studies. Thank you; we would " +
  "welcome feedback on what the final report and video should emphasise.");

// ---------------------------------------------------------------- write
(async () => {
  await pres.writeFile({ fileName: OUT });
  if (process.env.APPLY_THEME) {
    const { applyTheme } = require(process.env.APPLY_THEME);
    await applyTheme(OUT, THEME);
  }
  console.log("wrote", OUT);
})();
