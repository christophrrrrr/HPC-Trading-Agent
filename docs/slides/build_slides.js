// Final presentation (A8): 1 title + 5 content slides, ~5 minutes. Native charts, editable in PowerPoint.
//   cd .tools/slides && npm install pptxgenjs@3          (once; git-ignored)
//   NODE_PATH=.tools/slides/node_modules node docs/slides/build_slides.js
// Optional: APPLY_THEME=<path to apply_theme.js> writes the palette into the theme part (otherwise the
// deck keeps the hex colours below and PowerPoint's default theme palette for new shapes).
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
const OUT = path.join(__dirname, "Group06_Final_Presentation.pptx");

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10 x 5.625 in
pres.author = "Group 06";
pres.title = "How Overfit Is Your Backtest?";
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
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9.0, h: 0.7, fontSize: 30, bold: true,
      color: C.text1, valign: "middle", margin: 0 }, text: "" } },
    { text: { text: "Group 06 · How overfit is your backtest?", options: { x: 0.5, y: 5.2, w: 6, h: 0.3, fontSize: 10,
      color: K.accent4, margin: 0 } } },
  ],
  slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.3, fontSize: 10, color: K.accent4, align: "right" },
});
pres.defineSlideMaster({
  title: "CLOSING_DARK",
  background: { color: K.dk1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9.0, h: 0.7, fontSize: 30, bold: true,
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
  slide.addText(big, { x, y, w, h: 0.75, fontSize: 40, bold: true, color: dark ? C.accent1 : C.text2, margin: 0,
    valign: "bottom", isTextBox: true, objectName: name + " value" });
  slide.addText(label, { x, y: y + 0.78, w, h: 0.5, fontSize: 12, color: dark ? C.background2 : C.accent4, margin: 0,
    valign: "top", isTextBox: true, objectName: name + " label" });
}
function card(slide, x, y, w, h, name) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: C.background2 },
    line: { color: C.background2 }, objectName: name });
}

// ---------------------------------------------------------------- 1. title
pres.addSection({ title: "Title" });
let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Title" });
s.addText("How Overfit Is Your Backtest?", { placeholder: "title" });
s.addText("Parallel strategy sweeps and the Probability of Backtest Overfitting at scale", { placeholder: "body" });
s.addText([
  { text: "Group 06", options: { bold: true, color: C.background1, breakLine: true } },
  { text: "Hernán Chacón Villaverde · Jad El Aawar · Adrià Fijo Garriga ·", options: { breakLine: true } },
  { text: "Alex Antonio Garcia Perdriau · Nicolás González Erales · Christoph Rintz" },
], { x: 0.6, y: 3.75, w: 8.8, h: 1.0, fontSize: 14, color: C.background2, margin: 0, valign: "top", isTextBox: true,
  objectName: "Authors" });
s.addNotes("We built an HPC application that backtests large grids of trading strategies and measures how " +
  "overfit picking the best one is. Five minutes: the problem, how we parallelised it, how it scales, " +
  "what limited it and how we fixed that, and what we would do on MareNostrum 5.");

// ---------------------------------------------------------------- 2. problem & application
pres.addSection({ title: "Problem and application" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Problem and application" });
s.addText("Many trials make any backtest look good", { placeholder: "title" });
const steps = [
  ["Data", "US stocks 2000–2026 and crypto 2018–2026, survivorship-free (delisted names kept) · seeded synthetic market"],
  ["Sweep", "918 strategy variants × 1,000 assets × 5,040 bars = 4.6·10⁹ bar updates"],
  ["CSCV / PBO", "12,870 in/out-of-sample splits over 918,000 candidate strategies"],
  ["Agents", "walk-forward selection: best backtest, top-k, equal weight, online Hedge"],
];
steps.forEach(([h, d], i) => {
  const y = 1.25 + i * 0.95;
  badge(s, i + 1, 0.5, y + 0.05, `Step ${i + 1}`);
  s.addText(h, { x: 1.1, y, w: 4.2, h: 0.35, fontSize: 16, bold: true, color: C.text1, margin: 0, isTextBox: true,
    objectName: `Step ${i + 1} title` });
  s.addText(d, { x: 1.1, y: y + 0.35, w: 4.2, h: 0.5, fontSize: 12, color: C.accent4, margin: 0, valign: "top",
    isTextBox: true, objectName: `Step ${i + 1} text` });
});
// CSCV diagnostic (US stocks, 12,870 splits): histogram of lambda = logit of the IS-best's OOS rank;
// lambda <= 0 means the in-sample winner is below the OOS median (results/real/us_eodhd_pit_top500/julia_25819/cscv_*_splits.csv)
const lamBins = ["-3", "", "-2", "", "-1", "", "0", "", "1", "", "2", "", "3", "", "4", "",
  "5", "", "6", "", "7"];
s.addChart(pres.charts.BAR, [
  { name: "best stock × strategy: PBO 0.46 (0.15 if well sampled)", labels: lamBins,
    values: [28, 287, 200, 1449, 267, 3695, 78, 438, 9, 3426, 23, 128, 0, 0, 413, 967, 186, 366, 617, 284, 9] },
  { name: "best strategy portfolio: PBO 0.13", labels: lamBins,
    values: [2, 13, 52, 79, 499, 976, 1033, 1160, 4277, 3347, 966, 376, 85, 5, 0, 0, 0, 0, 0, 0, 0] },
], { x: 5.6, y: 1.15, w: 3.9, h: 3.0, barDir: "col", barGrouping: "clustered", barGapWidthPct: 20,
  chartColors: [K.accent3, K.accent2], showTitle: true, title: "Where the in-sample winner ranks OOS",
  titleFontSize: 11, titleColor: K.dk1, titleFontFace: "+mn-lt", showLegend: true, legendPos: "b", legendFontSize: 9,
  legendFontFace: "+mn-lt", legendColor: K.dk1, catAxisTitle: "λ = where the in-sample winner lands out of sample; PBO = share left of 0",
  showCatAxisTitle: true, catAxisTitleFontSize: 9, catAxisTitleColor: K.accent4, catAxisLabelColor: K.accent4,
  valAxisLabelColor: K.accent4, catAxisLabelFontSize: 8, valAxisLabelFontSize: 8, catAxisLabelFontFace: "+mn-lt",
  valAxisLabelFontFace: "+mn-lt", catAxisLabelFrequency: 2, valGridLine: { color: K.lt2, size: 0.75 },
  catGridLine: { style: "none" }, objectName: "CSCV lambda histogram" });
s.addText([
  { text: "1.43 → 0.20  ", options: { bold: true, fontSize: 18, color: C.text2 } },
  { text: "best backtest's Sharpe, in-sample → out of sample (−86%; live-vs-backtest studies: −73%)",
    options: { fontSize: 12, color: C.accent4 } },
], { x: 5.6, y: 4.25, w: 3.9, h: 0.75, margin: 0, valign: "top", isTextBox: true, objectName: "Haircut" });
s.addNotes("Every strategy has parameters. Test enough combinations and one always looks great in-sample. " +
  "In HPC terms: an ensemble of independent backtests, task-parallel over variants and data-parallel over assets, " +
  "feeding a reduction-heavy analysis; the metric is throughput and time-to-decision, not FLOPS. " +
  "CSCV splits the history 12,870 ways and asks where the in-sample winner ranks out of sample: left of zero " +
  "means below the median, and that share is the PBO. Our pipeline: data, a sweep of 4.6 billion bar updates, " +
  "CSCV over 918 thousand candidates, and walk-forward agents. On US stocks, picking the best stock-strategy " +
  "pair is overfit 46% of the time (red), and much of that is noise: stocks that are in the universe for " +
  "only a few days produce absurd in-sample Sharpe ratios. Restricting to well-sampled stocks gives 0.15. " +
  "Picking the best strategy portfolio: 13% (teal). The best backtest keeps a seventh of its Sharpe ratio, in " +
  "line with published live-vs-backtest studies.");

// ---------------------------------------------------------------- 3. architecture & technologies
pres.addSection({ title: "HPC architecture" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "HPC architecture" });
s.addText("One kernel, four parallel engines", { placeholder: "title" });
const box = (x, y, w, h, fill, title, sub, name, tc) => {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.1, fill: { color: fill }, line: { color: fill },
    objectName: name });
  s.addText([{ text: title, options: { bold: true, fontSize: 14, breakLine: true } }, { text: sub, options: { fontSize: 11 } }],
    { x: x + 0.15, y: y + 0.08, w: w - 0.3, h: 0.62, color: tc, margin: 0, valign: "top", isTextBox: true,
      objectName: name + " text" });
};
box(0.5, 1.2, 4.6, 2.75, C.text2, "MPI ranks (1–2 nodes)", "dynamic variant dispenser · custom Allreduce for CSCV · Alltoallv rebalance",
  "MPI box", C.background1);
box(0.75, 2.0, 4.1, 1.75, C.accent2, "OpenMP threads", "schedule(dynamic,1), pinned to cores", "OpenMP box", C.background1);
box(1.0, 2.8, 3.6, 0.8, C.background1, "Per-variant kernel", "O(1) rolling windows, bit-checked vs NumPy", "Kernel box", C.text1);
box(0.5, 4.1, 4.6, 0.85, C.accent1, "GPU: CUDA and OpenACC", "one thread per (variant, asset), float32 or float64", "GPU box", C.text1);
s.addTable([
  [{ text: "Technology", options: { bold: true, color: C.background1, fill: { color: C.text1 } } },
   { text: "Final", options: { bold: true, color: C.background1, fill: { color: C.text1 } } },
   { text: "Main observation", options: { bold: true, color: C.background1, fill: { color: C.text1 } } }],
  ["OpenMP", "yes", "29× on 32 cores; schedule matters 2.2×"],
  ["MPI", "yes", "2 nodes; CSCV 134 s → 5 s"],
  ["CUDA", "yes", "24× the 32-core CPU (float32)"],
  ["OpenACC", "tested", "1.8–2.6× slower than CUDA"],
  ["UCX", "no", "picked a 50× slower network path"],
  ["perf / LIKWID / ncu", "no", "counters blocked → timers, STREAM"],
], { x: 5.45, y: 1.2, w: 4.05, colW: [1.15, 0.65, 2.25], fontSize: 11, color: C.text1, valign: "middle",
  border: { type: "solid", pt: 0.5, color: K.lt2 }, rowH: 0.42, margin: [0.03, 0.06, 0.03, 0.06], objectName: "Technology matrix" });
s.addNotes("One per-variant kernel, validated bit for bit against a NumPy reference, runs inside three CPU layers: " +
  "MPI ranks that fetch variants dynamically, OpenMP threads, and the kernel. The CSCV is distributed with a custom " +
  "MPI reduction. On the GPU each thread backtests one variant on one asset. The table is our technology matrix: " +
  "OpenMP, MPI and CUDA are in the final version; OpenACC works but is slower; UCX and perf did not work here.");

// ---------------------------------------------------------------- 4. performance & scaling
pres.addSection({ title: "Performance and scaling" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Performance and scaling" });
s.addText("29× on 32 cores, 130× with a better algorithm, 24× more on a GPU", { placeholder: "title" });
const threads = ["1", "2", "4", "8", "16", "32"];
s.addChart(pres.charts.LINE, [
  { name: "ideal", labels: threads, values: [1, 2, 4, 8, 16, 32] },
  { name: "node A (Zen 5c), dynamic", labels: threads, values: [1.00, 2.00, 3.97, 7.88, 15.41, 29.13] },
  { name: "node B (Zen 5), dynamic", labels: threads, values: [1.00, 2.00, 3.94, 7.74, 15.20, 29.49] },
  { name: "node A, static (default)", labels: threads, values: [1.00, 1.95, 3.02, 5.27, 9.25, 13.68] },
], { x: 0.5, y: 1.15, w: 5.6, h: 3.85, chartColors: [K.accent4, K.accent2, K.dk2, K.accent3],
  lineSize: 2, lineDataSymbol: "circle", lineDataSymbolSize: 6,
  showTitle: true, title: "OpenMP speedup over the serial engine, two SciTech nodes", titleFontSize: 12, titleColor: K.dk1, titleFontFace: "+mn-lt",
  showLegend: true, legendPos: "b", legendFontSize: 10, legendFontFace: "+mn-lt", legendColor: K.dk1,
  catAxisTitle: "threads (= cores)", showCatAxisTitle: true, catAxisTitleFontSize: 10, catAxisTitleColor: K.accent4,
  valAxisTitle: "speedup", showValAxisTitle: true, valAxisTitleFontSize: 10, valAxisTitleColor: K.accent4,
  catAxisLabelColor: K.accent4, valAxisLabelColor: K.accent4, catAxisLabelFontSize: 10, valAxisLabelFontSize: 10,
  catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", valAxisMinVal: 0, valAxisMaxVal: 48,
  valAxisMajorUnit: 8,
  valGridLine: { color: K.lt2, size: 0.75 }, catGridLine: { style: "none" }, objectName: "Strong scaling chart" });
stat(s, "29×", "on 32 cores, 91–92% efficiency; 55× on 64 cores (one-day limit); static scheduling stalls at 14×", 6.5, 1.15, 3.0, "OMP");
stat(s, "27×", "distributed CSCV with MPI: 134 s → 5 s; 32+32 cores on two nodes as fast as 64 on one (sweep 4.4 s)", 6.5, 2.45, 3.0, "MPI");
stat(s, "0.08 s", "whole sweep on one GPU incl. transfers: 24× the 32-core CPU, same PBO", 6.5, 3.75, 3.0, "GPU");
s.addNotes("Strong scaling on both nodes: 29 times on 32 cores with dynamic scheduling. The red line is the default " +
  "static schedule: strategies differ 26 times in cost, so some threads get all the expensive ones. MPI matches " +
  "OpenMP inside a node and lets the CSCV run distributed: 134 seconds down to 5. With a one-day 128-CPU limit we " +
  "also ran 64 cores: 55 times on one node, and 32 plus 32 cores on two nodes is as fast as 64 on one, so the " +
  "network costs nothing for this phase. On one GPU the whole sweep " +
  "takes 0.08 seconds including data transfers, 24 times the optimised 32-core CPU, with identical PBO even " +
  "in single precision.");

// ---------------------------------------------------------------- 5. bottlenecks & optimization
pres.addSection({ title: "Bottlenecks and optimization" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Bottlenecks and optimization" });
s.addText("Bottlenecks → fixes: 242 s down to 0.08 s", { placeholder: "title" });
s.addChart(pres.charts.BAR, [{
  name: "time per sweep (s)",
  // values sit in the category labels: data labels on a log axis are misplaced by some renderers
  labels: ["serial, naive: 242.5 s", "32 cores, static: 17.5 s", "32 cores, dynamic: 8.1–8.3 s",
    "+ asset-major layout: 7.35 s", "+ O(1) windows: 1.86 s", "GPU, CUDA float32: 0.077 s"],
  values: [242.5, 17.5, 8.10, 7.35, 1.86, 0.077],
}], { x: 0.5, y: 1.15, w: 5.4, h: 3.85, barDir: "bar", catAxisOrientation: "maxMin", valAxisLogScaleBase: 10,
  valAxisMinVal: 0.01, valAxisMaxVal: 1000, chartColors: [K.dk2], barGapWidthPct: 60,
  showTitle: true, title: "Time per sweep, seconds (log scale)", titleFontSize: 12, titleColor: K.dk1, titleFontFace: "+mn-lt",
  showLegend: false, catAxisLabelColor: K.dk1, valAxisLabelColor: K.accent4, catAxisLabelFontSize: 10,
  valAxisLabelFontSize: 10, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
  valGridLine: { color: K.lt2, size: 0.75 }, catGridLine: { style: "none" }, objectName: "Optimization ladder chart" });
const fixes = [
  ["Load imbalance", "strategy costs differ 26× → dynamic scheduling: 2.2× at 32 threads"],
  ["Compute, not memory", "kernel needs ≤ 9 of 90 GB/s (STREAM) → layout + O(1) windows: 4.5×"],
  ["Network path", "default UCX: 23 MB/s → OpenMPI TCP on the fast subnet: 1.17 GB/s"],
];
fixes.forEach(([h, d], i) => {
  const y = 1.15 + i * 0.78;
  badge(s, i + 1, 6.2, y + 0.02, `Fix ${i + 1}`);
  s.addText(h, { x: 6.75, y, w: 2.75, h: 0.28, fontSize: 13, bold: true, color: C.text1, margin: 0,
    isTextBox: true, objectName: `Fix ${i + 1} title` });
  s.addText(d, { x: 6.75, y: y + 0.28, w: 2.75, h: 0.45, fontSize: 11, color: C.text2, margin: 0, valign: "top",
    isTextBox: true, objectName: `Fix ${i + 1} text` });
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
s.addNotes("Three bottlenecks, each with evidence. One: load imbalance, measured as per-thread busy time; dynamic " +
  "scheduling fixed it. Two: no hardware counters on the cluster, so we compared the bandwidth the kernel needs " +
  "with STREAM: 9 of 90 gigabytes per second, so it is compute-bound, and the fix was algorithmic, running sums " +
  "instead of recomputing every window. Three: MPI was slow because UCX chose a 50 times slower network path; " +
  "pinning TCP to the fast subnet fixed it. Together: from 242 seconds serial to 0.08 seconds on one GPU. " +
  "And the bottleneck moves: once the sweep is fast, the overfitting analysis itself, the CSCV, takes 71% of a " +
  "run. That is why we distributed it with MPI, and its cost grows linearly with the number of splits.");

// ---------------------------------------------------------------- 6. lessons & EuroHPC
pres.addSection({ title: "Lessons and EuroHPC" });
s = pres.addSlide({ masterName: "CLOSING_DARK", sectionTitle: "Lessons and EuroHPC" });
s.addText("What we learned, and the EuroHPC plan", { placeholder: "title" });
const lessons = [
  ["Measure before blaming", "the network was a wrong path, not slow hardware"],
  ["Decompose per phase", "the sweep balances time, the CSCV balances counts"],
  ["Read the compiler", "one OpenACC loop mapping cost 38×"],
  ["Test the claims", "survivorship-free data: no rule beats buy-and-hold in mean return; survivors-only crypto: −47% → +3,142%"],
];
lessons.forEach(([h, d], i) => {
  const y = 1.2 + i * 0.95;
  badge(s, i + 1, 0.5, y + 0.02, `Lesson ${i + 1}`);
  s.addText(h, { x: 1.05, y, w: 2.45, h: 0.3, fontSize: 13, bold: true, color: C.background1, margin: 0,
    isTextBox: true, objectName: `Lesson ${i + 1} title` });
  s.addText(d, { x: 1.05, y: y + 0.3, w: 2.45, h: 0.55, fontSize: 11, color: C.background2, margin: 0, valign: "top",
    isTextBox: true, objectName: `Lesson ${i + 1} text` });
});
// EuroHPC request, CPU (GPP) node-hours by work package, derived in the report's budget table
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
  { text: "scaling studies are most of it", options: { bullet: true } },
], { x: 7.2, y: 3.15, w: 2.2, h: 1.7, fontSize: 11, color: C.background2, margin: 0, valign: "top", paraSpaceAfter: 4,
  isTextBox: true, objectName: "EuroHPC scope" });
s.addNotes("Lessons: measure before blaming the network; a two-phase pipeline needs two data decompositions; " +
  "read the compiler's mapping report, one OpenACC directive cost 38 times; and test your claims: on " +
  "survivorship-free data a Reality Check over all 918 variants finds none that beats buy-and-hold in mean return, and the " +
  "same crypto universe built from today's survivors turns a 47% loss into a 3,142% gain. Does this need HPC? " +
  "The production runs fit one node in minutes; the cluster let us run the whole optimisation loop and the " +
  "sensitivity sweeps in hours, and the split count of the statistics grows combinatorially. That is what the " +
  "MareNostrum 5 request is for: wider equity universes, minute-level crypto, larger grids, and scaling to " +
  "64 nodes: 400 CPU and 80 GPU node-hours, derived from the throughput we measured; the chart shows that " +
  "scaling studies, not production, are most of it. Thank you.");

// ---------------------------------------------------------------- write
(async () => {
  await pres.writeFile({ fileName: OUT });
  if (process.env.APPLY_THEME) {
    const { applyTheme } = require(process.env.APPLY_THEME);
    await applyTheme(OUT, THEME);
  }
  console.log("wrote", OUT);
})();
