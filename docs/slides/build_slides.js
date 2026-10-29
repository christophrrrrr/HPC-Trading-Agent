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
  ["Data", "US stocks 2000–2026 (648 names) · 10 crypto pairs, hourly · seeded synthetic market"],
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
card(s, 5.8, 1.25, 3.7, 3.7, "Result card");
stat(s, "0.80", "probability that the best single stock × strategy in-sample is below the median out of sample",
  6.1, 1.35, 3.2, "PBO");
stat(s, "1.53 → 0.33", "Sharpe ratio of the best backtest: in-sample → out of sample (−78%, like live studies)",
  6.1, 2.55, 3.2, "Haircut");
s.addText("No selection agent beats buy-and-hold beyond the noise (block bootstrap)", { x: 6.1, y: 3.95, w: 3.2,
  h: 0.8, fontSize: 12, italic: true, color: C.text2, margin: 0, valign: "top", isTextBox: true, objectName: "Takeaway" });
s.addNotes("Every strategy has parameters. Test enough combinations and one always looks great in-sample. " +
  "CSCV measures how often the in-sample winner is below median out of sample: the PBO. Our pipeline: data, a " +
  "sweep of 4.6 billion bar updates, CSCV over 918 thousand candidates, and walk-forward agents. On US stocks, " +
  "picking the best stock-strategy pair is overfit 80% of the time, and the best backtest keeps only a fifth of " +
  "its Sharpe ratio, in line with published live-vs-backtest studies.");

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
  ["OpenACC", "tested", "2.6× slower than CUDA"],
  ["UCX", "no", "picked a 50× slower network path"],
  ["perf / LIKWID", "no", "blocked → timers, STREAM, Nsight"],
], { x: 5.45, y: 1.2, w: 4.05, colW: [1.15, 0.65, 2.25], fontSize: 11, color: C.text1, valign: "middle",
  border: { type: "solid", pt: 0.5, color: K.lt2 }, rowH: 0.42, margin: [0.03, 0.06, 0.03, 0.06], objectName: "Technology matrix" });
s.addNotes("One per-variant kernel, validated bit for bit against a NumPy reference, runs inside three CPU layers: " +
  "MPI ranks that fetch variants dynamically, OpenMP threads, and the kernel. The CSCV is distributed with a custom " +
  "MPI reduction. On the GPU each thread backtests one variant on one asset. The table is our technology matrix: " +
  "OpenMP, MPI and CUDA are in the final version; OpenACC works but is slower; UCX and perf did not work here.");

// ---------------------------------------------------------------- 4. performance & scaling
pres.addSection({ title: "Performance and scaling" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Performance and scaling" });
s.addText("29× on 32 cores, then 24× more on one GPU", { placeholder: "title" });
const threads = ["1", "2", "4", "8", "16", "32"];
s.addChart(pres.charts.LINE, [
  { name: "ideal", labels: threads, values: [1, 2, 4, 8, 16, 32] },
  { name: "julia, dynamic", labels: threads, values: [1.00, 2.00, 3.97, 7.88, 15.41, 29.13] },
  { name: "haskell, dynamic", labels: threads, values: [1.00, 2.00, 3.94, 7.74, 15.20, 29.49] },
  { name: "julia, static (default)", labels: threads, values: [1.00, 1.95, 3.02, 5.27, 9.25, 13.68] },
], { x: 0.5, y: 1.15, w: 5.6, h: 3.85, chartColors: [K.accent4, K.accent2, K.dk2, K.accent3],
  lineSize: 2, lineDataSymbol: "circle", lineDataSymbolSize: 6,
  showTitle: true, title: "OpenMP speedup over the serial engine", titleFontSize: 12, titleColor: K.dk1, titleFontFace: "+mn-lt",
  showLegend: true, legendPos: "b", legendFontSize: 10, legendFontFace: "+mn-lt", legendColor: K.dk1,
  catAxisTitle: "threads (= cores)", showCatAxisTitle: true, catAxisTitleFontSize: 10, catAxisTitleColor: K.accent4,
  valAxisTitle: "speedup", showValAxisTitle: true, valAxisTitleFontSize: 10, valAxisTitleColor: K.accent4,
  catAxisLabelColor: K.accent4, valAxisLabelColor: K.accent4, catAxisLabelFontSize: 10, valAxisLabelFontSize: 10,
  catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", valAxisMaxVal: 32, valAxisMajorUnit: 8,
  valGridLine: { color: K.lt2, size: 0.75 }, catGridLine: { style: "none" }, objectName: "Strong scaling chart" });
stat(s, "29×", "on 32 cores, 91–92% efficiency; static scheduling stalls at 14× (load imbalance)", 6.5, 1.15, 3.0, "OMP");
stat(s, "27×", "distributed CSCV with MPI: 134 s → 5 s; two nodes as fast as one", 6.5, 2.45, 3.0, "MPI");
stat(s, "0.08 s", "whole sweep on one GPU incl. transfers: 24× the 32-core CPU, same PBO", 6.5, 3.75, 3.0, "GPU");
s.addNotes("Strong scaling on both nodes: 29 times on 32 cores with dynamic scheduling. The red line is the default " +
  "static schedule: strategies differ 26 times in cost, so some threads get all the expensive ones. MPI matches " +
  "OpenMP inside a node and lets the CSCV run distributed: 134 seconds down to 5. On one GPU the whole sweep " +
  "takes 0.08 seconds including data transfers, 24 times the optimised 32-core CPU, with identical PBO even " +
  "in single precision.");

// ---------------------------------------------------------------- 5. bottlenecks & optimization
pres.addSection({ title: "Bottlenecks and optimization" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Bottlenecks and optimization" });
s.addText("Bottlenecks → fixes: 242 s down to 0.08 s", { placeholder: "title" });
s.addChart(pres.charts.BAR, [{
  name: "time per sweep (s)",
  labels: ["serial, naive kernel", "32 cores, static", "32 cores, dynamic", "+ asset-major layout", "+ O(1) windows", "GPU, CUDA float32"],
  values: [242.5, 17.7, 8.30, 7.35, 1.86, 0.077],
}], { x: 0.5, y: 1.15, w: 5.4, h: 3.85, barDir: "bar", catAxisOrientation: "maxMin", valAxisLogScaleBase: 10,
  valAxisMinVal: 0.01, valAxisMaxVal: 1000, chartColors: [K.dk2], barGapWidthPct: 60,
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0##", dataLabelFontSize: 10,
  dataLabelColor: K.dk1, dataLabelFontFace: "+mn-lt",
  showTitle: true, title: "Time per sweep, seconds (log scale)", titleFontSize: 12, titleColor: K.dk1, titleFontFace: "+mn-lt",
  showLegend: false, catAxisLabelColor: K.dk1, valAxisLabelColor: K.accent4, catAxisLabelFontSize: 10,
  valAxisLabelFontSize: 10, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
  valGridLine: { color: K.lt2, size: 0.75 }, catGridLine: { style: "none" }, objectName: "Optimization ladder chart" });
const fixes = [
  ["Load imbalance", "strategy costs differ 26× → dynamic scheduling: 2.2× at 32 threads"],
  ["Compute, not memory", "kernel needs ≤ 9 of 90 GB/s (STREAM) → O(1) rolling windows: 4.5×"],
  ["Network path", "default UCX: 23 MB/s → OpenMPI TCP on the fast subnet: 1.17 GB/s"],
];
fixes.forEach(([h, d], i) => {
  const y = 1.2 + i * 1.27;
  card(s, 6.2, y, 3.3, 1.1, `Fix ${i + 1} card`);
  badge(s, i + 1, 6.35, y + 0.14, `Fix ${i + 1}`);
  s.addText(h, { x: 6.9, y: y + 0.12, w: 2.5, h: 0.35, fontSize: 14, bold: true, color: C.text1, margin: 0,
    isTextBox: true, objectName: `Fix ${i + 1} title` });
  s.addText(d, { x: 6.9, y: y + 0.47, w: 2.5, h: 0.58, fontSize: 11, color: C.text2, margin: 0, valign: "top",
    isTextBox: true, objectName: `Fix ${i + 1} text` });
});
s.addNotes("Three bottlenecks, each with evidence. One: load imbalance, measured as per-thread busy time; dynamic " +
  "scheduling fixed it. Two: no hardware counters on the cluster, so we compared the bandwidth the kernel needs " +
  "with STREAM: 9 of 90 gigabytes per second, so it is compute-bound, and the fix was algorithmic, running sums " +
  "instead of recomputing every window. Three: MPI was slow because UCX chose a 50 times slower network path; " +
  "pinning TCP to the fast subnet fixed it. Together: from 242 seconds serial to 0.08 seconds on one GPU.");

// ---------------------------------------------------------------- 6. lessons & EuroHPC
pres.addSection({ title: "Lessons and EuroHPC" });
s = pres.addSlide({ masterName: "CLOSING_DARK", sectionTitle: "Lessons and EuroHPC" });
s.addText("What we learned, and the EuroHPC plan", { placeholder: "title" });
const lessons = [
  ["Measure before blaming", "the network was a wrong path, not slow hardware"],
  ["Two phases, two decompositions", "the sweep balances time, the CSCV balances counts"],
  ["Read the compiler", "one OpenACC loop mapping cost 36×"],
  ["Test the claims", "bootstrap: selection hurts in every case, never significantly"],
];
lessons.forEach(([h, d], i) => {
  const y = 1.25 + i * 0.95;
  badge(s, i + 1, 0.5, y + 0.03, `Lesson ${i + 1}`);
  s.addText(h, { x: 1.1, y, w: 4.0, h: 0.35, fontSize: 16, bold: true, color: C.background1, margin: 0,
    isTextBox: true, objectName: `Lesson ${i + 1} title` });
  s.addText(d, { x: 1.1, y: y + 0.35, w: 4.0, h: 0.45, fontSize: 12, color: C.background2, margin: 0, valign: "top",
    isTextBox: true, objectName: `Lesson ${i + 1} text` });
});
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 5.6, y: 1.25, w: 3.9, h: 3.7, rectRadius: 0.1, fill: { color: C.text2 },
  line: { color: C.text2 }, objectName: "EuroHPC card" });
s.addText("MareNostrum 5", { x: 5.85, y: 1.4, w: 3.4, h: 0.4, fontSize: 18, bold: true, color: C.background1, margin: 0,
  isTextBox: true, objectName: "EuroHPC title" });
stat(s, "800 + 80", "CPU (GPP) + GPU (ACC) node-hours, sized from our measured throughput", 5.85, 1.85, 3.4, "Request", true);
s.addText([
  { text: "survivorship-free top-1000 US stocks", options: { bullet: true, breakLine: true } },
  { text: "minute-level crypto: 1.2·10⁹ bars", options: { bullet: true, breakLine: true } },
  { text: "10⁴ variants, 480 sensitivity configurations", options: { bullet: true } },
], { x: 5.85, y: 3.25, w: 3.45, h: 1.5, fontSize: 12, color: C.background2, margin: 0, valign: "top", paraSpaceAfter: 4,
  isTextBox: true, objectName: "EuroHPC scope" });
s.addNotes("Lessons: measure before blaming the network; a two-phase pipeline needs two data decompositions; " +
  "read the compiler's mapping report, one OpenACC directive cost 36 times; and test your claims: selecting on " +
  "backtests hurt in every case, but no single difference is significant. On MareNostrum 5 we would run " +
  "survivorship-free equities, minute-level crypto and much larger grids: 800 CPU and 80 GPU node-hours, " +
  "estimated from the throughput we measured. Thank you.");

// ---------------------------------------------------------------- write
(async () => {
  await pres.writeFile({ fileName: OUT });
  if (process.env.APPLY_THEME) {
    const { applyTheme } = require(process.env.APPLY_THEME);
    await applyTheme(OUT, THEME);
  }
  console.log("wrote", OUT);
})();
