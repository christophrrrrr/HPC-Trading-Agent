// Progress presentation, 24 Nov 2026: ~10 minutes, 16 slides, in the order of the professor's brief
// (problem, workload and why HPC; planned solution and technologies; what ran on SciTech; measurements;
// problems, division of work and plan). Visual first: diagrams, charts and figures on the slides, the
// explanations in the speaker notes. Plain white style, one accent colour (teal), red for contrast.
//   NODE_PATH=.tools/slides/node_modules node docs/slides/build_progress.js
// Optional: APPLY_THEME=<path to apply_theme.js>, as for build_slides.js.
// Figures: docs/figures (report figures; slides_*.png from tools/plot_slides.py).
// Every number comes from the report (docs/report/main.tex) and the result files it cites.

const fs = require("fs");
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
// teal + red pass the categorical checks (dataviz validator); navy is structure / single series only
const INK = K.dk1, NAVY = K.dk2, TEAL = K.accent1, RED = K.accent2, GRAY = K.accent3, LIGHT = K.lt2, WHITE = K.lt1;
const LINE = "C9D1D9";
const OUT = path.join(__dirname, "Group06_Progress_Presentation.pptx");
const FIG = (n) => path.join(__dirname, "..", "figures", `${n}.png`);
const ratio = (n) => { const b = fs.readFileSync(FIG(n)); return b.readUInt32BE(16) / b.readUInt32BE(20); };

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10 x 5.625 in
pres.author = "Group 06";
pres.title = "Is the Best Trading Strategy Just Luck?";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };

pres.defineSlideMaster({
  title: "PLAIN",
  background: { color: WHITE },
  margin: [0.4, 0.5, 0.5, 0.5],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9.0, h: 0.7, fontSize: 26, bold: true,
      color: INK, valign: "middle", margin: 0 }, text: "" } },
    { line: { x: 0.5, y: 1.0, w: 9.0, h: 0, line: { color: TEAL, width: 1.5 } } },
  ],
  slideNumber: { x: 9.0, y: 5.25, w: 0.5, h: 0.25, fontSize: 10, color: GRAY, align: "right" },
});

// ---------------------------------------------------------------- drawing helpers
let s;
let nObj = 0;
const id = (n) => `${n} ${++nObj}`;
function rect(x, y, w, h, fill, line = fill, extra = {}) {
  s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: fill }, line: { color: line, width: 1 }, ...extra,
    objectName: id("box") });
}
function text(t, x, y, w, h, o = {}) {
  s.addText(t, { x, y, w, h, fontSize: 12, color: INK, margin: 0, valign: "middle", isTextBox: true,
    objectName: id("text"), ...o });
}
function arrow(x, y, w, h, color = GRAY, width = 1.5) {
  const flipH = w < 0, flipV = h < 0;
  s.addShape(pres.shapes.LINE, { x: flipH ? x + w : x, y: flipV ? y + h : y, w: Math.abs(w), h: Math.abs(h), flipH, flipV,
    line: { color, width, endArrowType: "triangle" }, objectName: id("arrow") });
}
function image(name, x, y, w, alt, h) {
  const r = ratio(name);
  s.addImage({ path: FIG(name), x, y, w: h ? h * r : w, h: h || w / r, altText: alt, objectName: alt });
}
function tile(big, label, x, y, w, color = TEAL, size = 30) {
  text(big, x, y, w, 0.55, { fontSize: size, bold: true, color, valign: "bottom" });
  text(label, x, y + 0.58, w, 0.3, { fontSize: 11, color: GRAY, valign: "top" });
}
const HEAD = (t) => ({ text: t, options: { bold: true, color: WHITE, fill: { color: NAVY } } });
const TABLE = { color: INK, valign: "middle", border: { type: "solid", pt: 0.5, color: "D5DCE3" },
  margin: [0.03, 0.08, 0.03, 0.08] };
const AXES = { titleFontFace: "+mn-lt", titleColor: INK, catAxisLabelColor: INK, valAxisLabelColor: GRAY,
  catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", valGridLine: { color: LIGHT, size: 0.75 },
  catGridLine: { style: "none" } };
const slide = (title) => { s = pres.addSlide({ masterName: "PLAIN" }); if (title) s.addText(title, { placeholder: "title" }); };

// ---------------------------------------------------------------- 1. title
slide();
text("Is the Best Trading Strategy Just Luck?", 0.5, 1.2, 9.0, 0.9, { fontSize: 38, bold: true, valign: "bottom" });
text("Backtesting 918 trading rules on 26 years of stocks and 8 years of crypto, in parallel on the SciTech " +
  "cluster, to measure how often the winning strategy is overfit", 0.5, 2.2, 8.6, 0.8, { fontSize: 18, color: TEAL,
  valign: "top" });
text([
  { text: "Group 06 · progress review, 24 November 2026", options: { bold: true, breakLine: true } },
  { text: "Hernán Chacón Villaverde · Jad El Aawar · Adrià Fijo Garriga · Alex Antonio Garcia Perdriau · " +
    "Nicolás González Erales · Christoph Rintz" },
], 0.5, 3.9, 9.0, 0.9, { fontSize: 13, color: GRAY, valign: "top" });
s.addNotes("Our project asks a question every trader faces: when you test many trading strategies and one looks " +
  "great, is it skill or luck? We test 918 trading rules on 26 years of stocks and on crypto, and measure how often " +
  "the winner is overfit. That needs a lot of compute, which is the HPC part. Ten minutes in the order you asked " +
  "for: the problem and why it needs HPC, our design and technologies, what ran on SciTech, measurements, then " +
  "problems, division of work and the plan.");

// ---------------------------------------------------------------- 2. a trading rule and its backtest
slide("A trading rule, and its backtest");
image("slides_trading_rule", 0.5, 1.2, 9.0, "Trading rule and backtest on JPM");
s.addNotes("What is a trading rule? A recipe that turns past prices into buy and sell decisions. Here a classic " +
  "trend rule on JP Morgan, 2018 to 2021: own the stock while the 50-day moving average is above the 200-day " +
  "average, hold cash otherwise. Left: the signals; the shaded periods are when the rule is invested. Right: the " +
  "backtest, replaying the rule on history: growth of one dollar, against simply buying and holding. We score " +
  "each backtest by its Sharpe ratio, return per unit of risk. Here the rule loses to buy-and-hold, 0.34 against " +
  "0.54: it sold after the 2020 crash and bought back late. Every rule has parameters, the two window lengths " +
  "here, and five families of such rules with their parameters give us 918 rules.");

// ---------------------------------------------------------------- 3. the luck problem
slide("Test enough strategies and one always looks great");
image("slides_luck", 0.5, 1.15, 9.0, "918 random strategies, best one in and out of sample");
text([
  { text: "On our real US stock data: ", options: { color: GRAY } },
  { text: "1.43", options: { bold: true, color: TEAL, fontSize: 20 } },
  { text: "  →  ", options: { color: GRAY, fontSize: 20 } },
  { text: "0.20", options: { bold: true, color: RED, fontSize: 20 } },
  { text: "   Sharpe ratio of the best backtest, in the years it was picked on → the years after", options: { color: GRAY } },
], 0.5, 4.75, 9.0, 0.42, { fontSize: 12 });
s.addNotes("Why picking the best backtest is dangerous. These are 918 strategies with no edge at all: their " +
  "returns are random numbers. Pick the one with the best Sharpe ratio over the first two and a half years and it " +
  "looks excellent, 1.73. Over the next years the same strategy earns nothing, minus 0.18. It was not skill, it " +
  "was the luckiest of 918. The right panel shows the same thing as a distribution: the winner sits at the edge, " +
  "and afterwards it falls back to the middle. Real data behaves the same way: on our US stock data the best " +
  "backtest has a Sharpe ratio of 1.43 in the years it was picked on, and 0.20 in the years after.");

// ---------------------------------------------------------------- 4. CSCV / PBO
slide("Measuring it: 12,870 ways to split the history");
text("26 years cut into 16 blocks", 1.25, 1.15, 3.7, 0.3, { fontSize: 11, color: GRAY, align: "center" });
const splits = [["split 1", "1111111100000000"], ["split 2", "1010101010101010"], ["split 3", "1100110011001100"],
  ["split 12,870", "0000000011111111"]];
splits.forEach(([lab, m], r) => {
  const y = r < 3 ? 1.5 + r * 0.42 : 2.95;
  text(lab, 0.5, y, 0.72, 0.3, { fontSize: 10, color: GRAY });
  for (let b = 0; b < 16; b++) rect(1.25 + b * 0.232, y, 0.2, 0.3, m[b] === "1" ? TEAL : LINE);
});
text("⋮", 1.25, 2.68, 3.7, 0.25, { fontSize: 14, color: GRAY, align: "center" });
rect(1.25, 3.45, 0.2, 0.2, TEAL);
text("pick the best strategy here", 1.5, 3.42, 1.7, 0.26, { fontSize: 10 });
rect(3.2, 3.45, 0.2, 0.2, LINE);
text("test it here", 3.45, 3.42, 1.3, 0.26, { fontSize: 10 });
rect(0.5, 3.95, 2.0, 0.85, LIGHT);
text("where does the winner rank on the test blocks?", 0.6, 3.97, 1.8, 0.8, { fontSize: 11, align: "center" });
arrow(2.55, 4.375, 0.4, 0);
rect(3.0, 3.95, 1.95, 0.85, NAVY);
text([{ text: "PBO", options: { bold: true, fontSize: 16, breakLine: true } },
  { text: "share of splits in the bottom half", options: { fontSize: 10 } }], 3.05, 3.97, 1.85, 0.8,
{ color: WHITE, align: "center" });
// lambda = logit of the in-sample winner's out-of-sample rank, 12,870 splits, US stocks
// (results/real/us_eodhd_pit_top500/julia_25819/cscv_*_splits.csv), as in build_slides.js
const lamBins = ["-3", "", "-2", "", "-1", "", "0", "", "1", "", "2", "", "3", "", "4", "",
  "5", "", "6", "", "7"];
s.addChart(pres.charts.BAR, [
  { name: "best stock × rule: PBO 0.46", labels: lamBins,
    values: [28, 287, 200, 1449, 267, 3695, 78, 438, 9, 3426, 23, 128, 0, 0, 413, 967, 186, 366, 617, 284, 9] },
  { name: "best rule portfolio: PBO 0.13", labels: lamBins,
    values: [2, 13, 52, 79, 499, 976, 1033, 1160, 4277, 3347, 966, 376, 85, 5, 0, 0, 0, 0, 0, 0, 0] },
], { x: 5.2, y: 1.15, w: 4.3, h: 3.95, barDir: "col", barGrouping: "clustered", barGapWidthPct: 20,
  chartColors: [RED, TEAL], showTitle: true, title: "US stocks: winner's rank on the test blocks, 12,870 splits",
  titleFontSize: 11, showLegend: true, legendPos: "b", legendFontSize: 10, legendFontFace: "+mn-lt", legendColor: INK,
  catAxisTitle: "← bottom half (overfit)       top half →", showCatAxisTitle: true,
  catAxisTitleFontSize: 10, catAxisTitleColor: GRAY, catAxisLabelFontSize: 8, valAxisLabelFontSize: 8,
  catAxisLabelFrequency: 2, ...AXES, objectName: "CSCV histogram" });
s.addNotes("To turn skill or luck into a number we use combinatorially symmetric cross-validation, CSCV. Cut the " +
  "history into 16 blocks. Pick the best strategy on 8 of them, in teal, and test it on the other 8, in gray. " +
  "There are 12,870 ways to choose the 8 blocks, so 12,870 splits. For each split we ask where the winner ranks " +
  "on the test blocks. The probability of backtest overfitting, PBO, is the share of splits where it ends up in " +
  "the bottom half; 0.5 would be a coin flip. On US stocks: picking the single best stock and rule pair, red, " +
  "PBO 0.46, almost a coin flip. Picking the best portfolio of rules, teal, 0.13.");

// ---------------------------------------------------------------- 5. workload and why HPC
slide("The workload, and why it needs HPC");
const yx = (yr) => 0.5 + (yr - 2000) / 26 * 4.2;
rect(yx(2000), 1.3, yx(2026) - yx(2000), 0.36, TEAL);
text("US stocks · 2,090 names incl. delisted · daily", yx(2000) + 0.1, 1.3, 4.0, 0.36, { fontSize: 11, color: WHITE });
rect(yx(2018), 1.76, yx(2026) - yx(2018), 0.36, NAVY);
text("crypto · 94 pairs · hourly", 0.5, 1.76, yx(2018) - 0.6, 0.36, { fontSize: 11, align: "right" });
[2000, 2010, 2020, 2026].forEach((yr) => text(String(yr), yx(yr) - 0.3, 2.16, 0.6, 0.22,
  { fontSize: 9, color: GRAY, align: "center" }));
rect(0.5, 2.5, 4.2, 0.36, LINE);
text("synthetic market · 1,000 assets × 5,040 days · seeded", 0.6, 2.5, 4.0, 0.36, { fontSize: 11 });
const mult = (y, items, result, sub) => {
  let x = 0.5;
  items.forEach((t, i) => {
    rect(x, y, 0.72, 0.62, LIGHT);
    text(t, x, y, 0.72, 0.62, { fontSize: 11, align: "center", bold: true });
    x += 0.72;
    text(i < items.length - 1 ? "×" : "=", x, y, 0.2, 0.62, { fontSize: 16, color: GRAY, align: "center" });
    x += 0.2;
  });
  rect(x, y, 4.7 - x, 0.62, TEAL);
  text([{ text: result, options: { bold: true, breakLine: true } }, { text: sub, options: { fontSize: 10 } }],
    x + 0.05, y, 4.6 - x, 0.62, { fontSize: 12, color: WHITE, align: "center" });
};
mult(3.2, ["918\nrules", "1,000\nassets", "5,040\ndays"], "4.6·10⁹ updates", "242 s on one core");
mult(4.1, ["918k\nstrategies", "12,870\nsplits"], "1.2·10¹⁰ rank checks", "134 s on one core");
s.addChart(pres.charts.BAR, [{
  name: "splits",
  // values sit in the category labels: data labels on a log axis are misplaced by some renderers
  labels: ["8 blocks: 70", "10 blocks: 252", "12 blocks: 924", "14 blocks: 3,432", "16 blocks: 12,870",
    "18 blocks: 48,620", "20 blocks: 184,756"],
  values: [70, 252, 924, 3432, 12870, 48620, 184756],
}], { x: 5.1, y: 1.15, w: 4.4, h: 3.95, barDir: "bar", catAxisOrientation: "maxMin", valAxisLogScaleBase: 10,
  valAxisMinVal: 10, valAxisMaxVal: 1000000, chartColors: [TEAL], barGapWidthPct: 45, showTitle: true,
  title: "Splits grow combinatorially with the blocks (log scale)", titleFontSize: 11, showLegend: false,
  catAxisLabelFontSize: 10, valAxisLabelFontSize: 9, ...AXES, objectName: "Splits growth chart" });
s.addNotes("Three datasets, on a common timeline. Real US stocks over 26 years, survivorship-free: about 1,600 of " +
  "the 2,090 names were later delisted, and we keep them, because dropping them makes every strategy look better. " +
  "Hourly crypto since 2018. And a seeded synthetic market so every scaling job sees the same input. The work: " +
  "918 rules times 1,000 assets times 5,040 days is 4.6 billion price updates, 4 minutes on one core; the CSCV is " +
  "918 thousand strategies times 12,870 splits, another 2 minutes. One run alone is not HPC. The study needs " +
  "hundreds of runs: scaling ladders, three repetitions each, two markets, and the sensitivity to the number of " +
  "blocks, where the splits explode, right: 184 thousand at 20 blocks. In course terms, an ensemble of backtests, " +
  "task-parallel over rules and data-parallel over assets, followed by a reduction-heavy statistics phase.");

// ---------------------------------------------------------------- 6. design: pipeline and two decompositions
slide("Design: a pipeline with two parallel phases");
const stages = [["Data", "prices + who was in the index each day"], ["Backtests", "918 rules on every asset"],
  ["CSCV / PBO", "12,870 splits"], ["Tests", "Reality Check, SPA, bootstrap"], ["Agents", "pick, then trade forward"]];
stages.forEach(([h, d], i) => {
  const x = 0.5 + i * 1.84, eng = i === 1 || i === 2;
  rect(x, 1.2, 1.62, 0.9, eng ? TEAL : LIGHT);
  text([{ text: h, options: { bold: true, fontSize: 13, breakLine: true } }, { text: d, options: { fontSize: 10 } }],
    x + 0.08, 1.22, 1.46, 0.86, { color: eng ? WHITE : INK, align: "center" });
  if (i < 4) arrow(x + 1.64, 1.65, 0.18, 0);
});
// phase 1: rules of different cost handed out dynamically to threads
text("Backtests: rules handed out one at a time", 0.5, 2.35, 4.3, 0.3, { fontSize: 12, bold: true, color: TEAL });
const costs = [0.55, 0.15, 0.35, 0.9, 0.2, 0.6];
costs.forEach((c, i) => { rect(0.5 + (0.9 - c) / 2, 2.78 + i * 0.33, c, 0.25, TEAL); });
text("cost differs 26×", 0.4, 4.78, 1.1, 0.22, { fontSize: 9, color: GRAY, align: "center" });
arrow(1.5, 3.6, 0.45, 0);
const lanes = [[0.9, 0.55, 0.6, 0.25], [0.45, 0.35, 0.9, 0.6], [0.6, 0.9, 0.25, 0.55], [0.25, 0.6, 0.55, 0.9]];
lanes.forEach((lane, r) => {
  const y = 2.8 + r * 0.5;
  text(`thread ${r + 1}`, 2.0, y, 0.6, 0.32, { fontSize: 9, color: GRAY });
  let x = 2.62;
  lane.forEach((c) => { rect(x, y, c - 0.03, 0.32, TEAL); x += c; });
});
s.addShape(pres.shapes.LINE, { x: 4.97, y: 2.75, w: 0, h: 2.0, line: { color: INK, width: 1, dashType: "dash" },
  objectName: "finish line" });
text("all finish together", 4.0, 4.78, 1.3, 0.22, { fontSize: 9, color: GRAY, align: "center" });
// phase 2: strategies split into equal shares, one reduction
text("CSCV: equal shares, then one reduction", 5.4, 2.35, 4.1, 0.3, { fontSize: 12, bold: true, color: NAVY });
text("918,000 strategies, 229,500 per rank", 5.4, 2.58, 4.1, 0.2, { fontSize: 9, color: GRAY, align: "center" });
for (let r = 0; r < 4; r++) {
  rect(5.4 + r * 1.03, 2.82, 1.0, 0.42, NAVY);
  text(`rank ${r}`, 5.4 + r * 1.03, 2.82, 1.0, 0.42, { fontSize: 10, color: WHITE, align: "center" });
  arrow(5.9 + r * 1.03, 3.27, 7.45 - (5.9 + r * 1.03), 0.52, GRAY, 1.2);
}
s.addShape(pres.shapes.OVAL, { x: 6.85, y: 3.8, w: 1.2, h: 0.5, fill: { color: LIGHT }, line: { color: NAVY, width: 1 },
  objectName: "allreduce" });
text("Allreduce", 6.85, 3.8, 1.2, 0.5, { fontSize: 11, bold: true, align: "center" });
arrow(7.45, 4.32, 0, 0.3, GRAY);
rect(6.95, 4.65, 1.0, 0.35, TEAL);
text("PBO", 6.95, 4.65, 1.0, 0.35, { fontSize: 11, bold: true, color: WHITE, align: "center" });
s.addNotes("The application is a pipeline. Python prepares the prices and which stocks were in the index on each " +
  "day. The C++ engine, in teal, runs the two heavy phases; then come statistical tests and agents that pick a " +
  "strategy from past backtests and trade it forward, like a trader would. The two heavy phases need different " +
  "ways of splitting the work. Backtests: rules differ 26 times in cost, so a fixed split leaves some threads with " +
  "all the expensive ones; we hand rules out one at a time, and all threads finish together. CSCV: every strategy " +
  "costs the same, so equal shares per MPI rank, and the result is one global reduction, an Allreduce, which gives " +
  "the PBO. The engine is checked bit for bit against a simple NumPy version, and we fixed the summation order, " +
  "so every parallel run gives the same results hash. The CSCV works on per-block sums, not full return series, " +
  "which is what makes it fit in memory and distribute with one reduction.");

// ---------------------------------------------------------------- 7. technologies on the two nodes
slide("Parallel technologies on SciTech's two nodes");
const node = (x, name, cpu, gpu) => {
  rect(x, 1.2, 3.9, 2.75, WHITE, NAVY);
  text([{ text: name, options: { bold: true } }, { text: `  ·  ${cpu}`, options: { color: GRAY } }],
    x + 0.13, 1.25, 3.7, 0.32, { fontSize: 12 });
  for (let r = 0; r < 2; r++) {
    const rx = x + 0.13 + r * 1.87;
    rect(rx, 1.62, 1.77, 1.6, LIGHT, NAVY);
    text("MPI rank", rx, 1.64, 1.77, 0.24, { fontSize: 9, color: NAVY, align: "center", bold: true });
    for (let i = 0; i < 16; i++) rect(rx + 0.29 + (i % 4) * 0.3, 1.92 + Math.floor(i / 4) * 0.3, 0.24, 0.24, TEAL);
  }
  rect(x + 0.13, 3.33, 3.64, 0.5, LIGHT, LINE);
  text([{ text: "GPU  ", options: { bold: true } }, { text: gpu }], x + 0.2, 3.33, 3.5, 0.5, { fontSize: 11 });
};
node(0.5, "julia", "2× EPYC 9745 (Zen 5c)", "RTX PRO 6000 Blackwell");
node(5.6, "haskell", "2× EPYC 9755 (Zen 5)", "2× RTX 6000 Ada");
s.addShape(pres.shapes.LINE, { x: 4.4, y: 2.42, w: 1.2, h: 0, line: { color: RED, width: 2.5 }, objectName: "ethernet" });
text("Ethernet", 4.4, 2.1, 1.2, 0.28, { fontSize: 11, bold: true, color: RED, align: "center" });
text("TCP, 1.17 GB/s", 4.4, 2.48, 1.2, 0.28, { fontSize: 9, color: GRAY, align: "center" });
rect(4.55, 3.06, 0.2, 0.2, TEAL);
text("= 1 core, 1 OpenMP thread", 4.42, 3.3, 1.26, 0.4, { fontSize: 8, color: GRAY, align: "center", valign: "top" });
const chips = [["OpenMP", "used", TEAL], ["MPI", "used", TEAL], ["CUDA", "used", TEAL], ["OpenACC", "tested", GRAY],
  ["UCX", "dropped", RED], ["parallel HDF5", "not needed", GRAY]];
chips.forEach(([n, st, c], i) => {
  const x = 0.5 + i * 1.52;
  rect(x, 4.25, 1.42, 0.62, st === "used" ? c : WHITE, c);
  text([{ text: n, options: { bold: true, breakLine: true } }, { text: st, options: { fontSize: 10 } }],
    x, 4.25, 1.42, 0.62, { fontSize: 12, align: "center", color: st === "used" ? WHITE : c });
});
s.addNotes("This is how the technologies map onto the hardware. SciTech has two different nodes, julia with Zen 5c " +
  "cores and haskell with Zen 5, joined by Ethernet. Inside a node, MPI ranks, and inside each rank OpenMP " +
  "threads, one per core, each teal square. Why each technology: OpenMP because the rules are independent and " +
  "share the price data; MPI to use the second node and because the CSCV ends in a global reduction; CUDA because " +
  "every rule-asset pair is an independent backtest, so one GPU thread each; OpenACC as the comparison, the same " +
  "kernel with directives, about twice as slow as CUDA. We dropped UCX, MPI's default network layer, because it " +
  "picked a 50 times slower path between the nodes; plain TCP on the fast subnet gives 1.17 GB/s. Parallel HDF5 " +
  "was not needed: the results are 0.3 GB.");

// ---------------------------------------------------------------- 8. what ran on SciTech
slide("What ran on SciTech: 95 Slurm jobs");
s.addChart(pres.charts.BAR, [{
  name: "jobs",
  labels: ["real-data runs", "tests", "MPI scaling", "builds", "OpenMP scaling", "cachegrind", "kernel bench",
    "GPU bench / profile", "baselines", "sensitivity", "MPI network probe", "reproduction check"],
  values: [20, 12, 12, 11, 10, 8, 5, 5, 5, 4, 2, 1],
}], { x: 0.5, y: 1.15, w: 3.9, h: 3.95, barDir: "bar", catAxisOrientation: "maxMin", chartColors: [TEAL],
  barGapWidthPct: 40, showTitle: true, title: "Slurm jobs by type", titleFontSize: 11, showLegend: false,
  showValue: true, dataLabelColor: INK, dataLabelFontSize: 9, valAxisHidden: true, catAxisLabelFontSize: 9,
  ...AXES, valGridLine: { style: "none" }, objectName: "Slurm job chart" });
rect(4.7, 1.2, 4.8, 1.55, LIGHT);
text([
  "#SBATCH --nodes=2 --ntasks-per-node=32 --cpus-per-task=2",
  "#SBATCH --time=01:00:00",
  "source env/scitech/mpi.sh        # TCP on the fast subnet",
  "export OMP_PLACES=cores OMP_PROC_BIND=close",
  "srun --mpi=pmix --cpu-bind=cores build/scitech/hpcta_mpi \\",
  "     --threads 32 --dist dynamic --cscv asset",
].map((t, i, a) => ({ text: t, options: { breakLine: i < a.length - 1 } })),
4.8, 1.25, 4.6, 1.45, { fontFace: "Consolas", fontSize: 8.5, valign: "top" });
s.addTable([
  [HEAD("Run, 16 Nov (jobs 30901, 30902, 30922)"), HEAD("Results hash"), HEAD("PBO")],
  ["julia · 1 rank × 64 threads", "f6ce32ca6fe1f43e", "0.2534"],
  ["julia · 64 ranks × 1 thread", "f6ce32ca6fe1f43e", "0.2534"],
  ["haskell · 4 ranks × 16 threads", "f6ce32ca6fe1f43e", "0.2534"],
  ["2 nodes · 2 ranks × 32 threads", "f6ce32ca6fe1f43e", "0.2534"],
  ["2 nodes · 64 ranks × 1 thread", "f6ce32ca6fe1f43e", "0.2534"],
], { x: 4.7, y: 2.95, w: 4.8, colW: [2.6, 1.55, 0.65], fontSize: 10, rowH: 0.34, ...TABLE,
  objectName: "Hash table" });
s.addNotes("Everything ran as Slurm jobs on SciTech, about 95 of them, by type on the left: real-data runs, tests, " +
  "scaling experiments, builds and profiling. Builds are jobs too, because the login node has a different CPU. " +
  "Top right is the core of the two-node job script: two nodes, 32 tasks each, TCP on the fast subnet, threads " +
  "pinned to cores. Bottom right is our evidence that the parallel versions are correct: 48 runs from three jobs " +
  "this month, on different nodes and with every split between MPI ranks and threads, all give the same results " +
  "hash and the same PBO. Every figure in the report maps to its job and command in REPRODUCE.md.");

// ---------------------------------------------------------------- 9. OpenMP
slide("OpenMP: 29× on 32 cores, 55× on 64");
image("omp_strong_scaling", 0.5, 1.15, 0, "OpenMP strong and weak scaling figure", 3.95);
tile("29×", "32 cores, dynamic schedule", 6.0, 1.35, 1.75);
tile("55×", "64 cores (one-day quota)", 7.85, 1.35, 1.75);
tile("14×", "32 cores, static schedule", 6.0, 2.85, 1.75, RED);
tile("87–93%", "weak-scaling efficiency", 7.85, 2.85, 1.75, NAVY);
s.addNotes("Speedup of the backtests against one core, on both nodes. With a dynamic schedule: 29 times on 32 " +
  "cores, 91 to 92 percent efficiency, and when we had 64 cores for a day, 55 times at 86 percent. The serial " +
  "fraction stays around 0.3 percent, so there is no growing overhead. The blue line is the default static " +
  "schedule: it stops at 14 times because rules differ 26 times in cost and some threads get all the expensive " +
  "ones. Weak scaling, more rules with more cores, holds 87 to 93 percent.");

// ---------------------------------------------------------------- 10. MPI and two nodes
slide("MPI: a second node adds its cores at no network cost");
image("node64", 0.5, 1.15, 9.0, "One node versus two nodes figure");
s.addNotes("The node question, which the temporary quota let us answer. Left: the OpenMP curve to 64 cores. Right: " +
  "backtest and CSCV times with one MPI rank per node. The same 32 cores split over two nodes, 16 plus 16, take " +
  "the same time as on one node: spreading fixed work over Ethernet costs nothing. With 32 plus 32 the backtests " +
  "take 4.35 seconds, the same as 64 cores on one node: the second node adds its cores. The distributed CSCV " +
  "drops from 134 seconds on one core to under 5 on 32, and only 0.13 seconds of that is communication.");

// ---------------------------------------------------------------- 11. GPU
slide("GPU: all backtests in 0.08 s");
image("gpu_sizes", 0.5, 1.15, 9.0, "CPU versus GPU over problem size figure");
[["0.077 s", "all backtests, float32, incl. transfers", TEAL], ["24×", "the optimized 32-core CPU", TEAL],
  ["3×", "in float64 (FP32 GPUs)", NAVY], ["1.8–2.6×", "OpenACC slower than CUDA", RED]].forEach(([v, l, c], i) => {
  text([{ text: v, options: { bold: true, fontSize: 20, color: c, breakLine: true } },
    { text: l, options: { fontSize: 10, color: GRAY } }], 0.5 + i * 2.27, 4.5, 2.2, 0.68, { valign: "top" });
});
s.addNotes("On one GPU each thread backtests one rule on one asset. Left: time over problem size; the GPU overtakes " +
  "the optimized CPU early. Right: the GPU's speedup over 32 CPU cores. At full size all backtests take 0.077 " +
  "seconds including transfers, 24 times the 32-core CPU and 3,100 times the naive serial engine. In double " +
  "precision the gain is only 3 times, because these GPUs are built for single precision; single precision changes " +
  "no overfitting result. OpenACC, directives only, is about twice as slow as CUDA.");

// ---------------------------------------------------------------- 12. optimization ladder
slide("Optimizations: 242 s → 1.86 s on the CPU");
s.addChart(pres.charts.BAR, [{
  name: "time (s)",
  // values sit in the category labels: data labels on a log axis are misplaced by some renderers
  labels: ["1 core, naive: 242.5 s", "32 cores, static: 17.5 s", "32 cores, dynamic: 8.1–8.3 s",
    "+ asset-major layout: 7.35 s", "+ O(1) windows: 1.86 s", "GPU, CUDA float32: 0.077 s"],
  values: [242.5, 17.5, 8.10, 7.35, 1.86, 0.077],
}], { x: 0.5, y: 1.15, w: 5.6, h: 3.95, barDir: "bar", catAxisOrientation: "maxMin", valAxisLogScaleBase: 10,
  valAxisMinVal: 0.01, valAxisMaxVal: 1000, chartColors: [NAVY], barGapWidthPct: 55,
  showTitle: true, title: "Time for all backtests, seconds (log scale)", titleFontSize: 12, showLegend: false,
  catAxisLabelFontSize: 11, valAxisLabelFontSize: 10, ...AXES, objectName: "Optimization ladder chart" });
// where a run spends its time (4 ranks x 8 threads, asset-level CSCV): julia_25500 r4t8 and julia_25570 run_asset
s.addChart(pres.charts.BAR, [
  { name: "backtests", labels: ["synthetic, naive kernel", "real stocks, O(1) kernel"], values: [8.83, 1.15] },
  { name: "CSCV", labels: ["synthetic, naive kernel", "real stocks, O(1) kernel"], values: [5.80, 3.17] },
  { name: "other", labels: ["synthetic, naive kernel", "real stocks, O(1) kernel"], values: [0.28, 0.35] },
], { x: 6.4, y: 1.15, w: 3.1, h: 3.95, barDir: "col", barGrouping: "stacked", chartColors: [TEAL, RED, LINE],
  barGapWidthPct: 50, showTitle: true, title: "Then the CSCV is the bottleneck (s, 32 cores)", titleFontSize: 11,
  showLegend: true, legendPos: "b", legendFontSize: 10, legendFontFace: "+mn-lt", legendColor: INK,
  catAxisLabelFontSize: 9, valAxisLabelFontSize: 9, ...AXES, objectName: "Time breakdown chart" });
s.addNotes("The optimization path, read top to bottom. 242 seconds on one core with the naive kernel; 17.5 on 32 " +
  "cores with the default schedule; 8 with dynamic scheduling; 7.35 with an asset-major data layout; 1.86 with " +
  "running sums instead of recomputing every moving window. That is 130 times on the CPU, and the GPU takes it to " +
  "0.077 seconds. The right chart shows the consequence: once the backtests are fast, the overfitting analysis, " +
  "the CSCV, is the bottleneck: with the fast kernel on real stocks it takes 71 percent of a run. That is why we " +
  "distributed it with MPI.");

// ---------------------------------------------------------------- 13. three bottlenecks, measured
slide("Three bottlenecks, each measured");
image("omp_thread_busy_p32", 0.5, 1.15, 0, "Per-thread busy time, static versus dynamic", 2.45);
image("stream_roofline", 6.15, 1.15, 0, "Bandwidth ceiling versus demand", 2.45);
s.addChart(pres.charts.BAR, [{
  name: "GB/s", labels: ["UCX default: 0.023 GB/s", "TCP on the fast subnet: 1.17 GB/s"], values: [0.023, 1.17],
}], { x: 0.5, y: 3.75, w: 9.0, h: 1.4, barDir: "bar", catAxisOrientation: "maxMin", chartColors: [RED],
  barGapWidthPct: 40, showTitle: true, title: "MPI bandwidth between the nodes (GB/s): the default took a 50× slower path",
  titleFontSize: 11, showLegend: false, catAxisLabelFontSize: 11, valAxisLabelFontSize: 9, valAxisMinVal: 0,
  valAxisMaxVal: 1.4, ...AXES, objectName: "Network bandwidth chart" });
s.addNotes("Three bottlenecks, each found by measurement, because the cluster blocks hardware counters. One, load " +
  "imbalance: per-thread busy time at 32 threads. With the static schedule the slowest thread works 2.25 times the " +
  "average; with dynamic scheduling 1.01. Two, memory or compute: we measured the memory bandwidth with STREAM, " +
  "90 GB/s at 32 threads, against what each kernel version would need at most: 9 to 42. The kernel is " +
  "compute-bound, so the fix was algorithmic, not memory tuning. Three, the network: MPI's default layer, UCX, " +
  "chose a path at 23 MB/s; forcing TCP on the fast subnet gives 1.17 GB/s, 50 times more.");

// ---------------------------------------------------------------- 14. problems and fixes
slide("Problems we hit, and what we changed");
const probs = [
  ["50×", "slower MPI network path (UCX)", "TCP on the fast subnet"],
  ["38×", "slower OpenACC: bad loop mapping", "loop mapping set by hand"],
  ["crash", "builds from the login node fail on the nodes", "every build is a Slurm job"],
  ["138%", "weak-scaling efficiency: a bug", "the silent cap is now an error"],
  ["0", "hardware counters available", "timers, STREAM, cachegrind, Nsight"],
  ["32", "cores in our quota (128 planned)", "redesigned; one-day raise to 64"],
];
probs.forEach(([big, what, fix], i) => {
  const x = 0.5 + (i % 2) * 4.65, y = 1.25 + Math.floor(i / 2) * 1.3;
  rect(x, y, 2.15, 1.1, LIGHT);
  text([{ text: big, options: { bold: true, fontSize: 22, color: RED, breakLine: true } },
    { text: what, options: { fontSize: 10.5 } }], x + 0.1, y + 0.05, 1.95, 1.0, { valign: "middle" });
  arrow(x + 2.2, y + 0.55, 0.3, 0, TEAL, 2);
  rect(x + 2.55, y, 1.8, 1.1, TEAL);
  text(fix, x + 2.62, y, 1.66, 1.1, { fontSize: 11.5, bold: true, color: WHITE, align: "center" });
});
s.addNotes("What went wrong, all dated in our journal, and what we changed. MPI's default network layer picked a " +
  "50 times slower path and crashed at 16 ranks per node; we forced TCP on the fast subnet. OpenACC first ran 38 " +
  "times slower; the compiler's report showed it put the wrong loops on the GPU's threads, so we set the mapping " +
  "by hand. Programs built on the login node crashed on the compute nodes, which have a different CPU, so every " +
  "build became a Slurm job. A bug made weak scaling look better than perfect, 138 percent, which is impossible, " +
  "so we caught it; an option silently capped the number of rules, and that is now an error. Hardware counters " +
  "are blocked, so we profiled with timers, STREAM, cachegrind and Nsight Systems. And the 32-core quota meant " +
  "redesigning the experiments; a one-day raise to 64 cores filled the gap.");

// ---------------------------------------------------------------- 15. division of work and plan
slide("Division of work, and the plan to 15 December");
// how we worked: everyone on everything, one shared account and repository for the jobs
text("All of us worked on the whole project", 0.5, 1.2, 4.3, 0.35, { fontSize: 13, bold: true });
const team = ["Hernán Chacón Villaverde", "Jad El Aawar", "Adrià Fijo Garriga", "Alex Antonio Garcia Perdriau",
  "Nicolás González Erales", "Christoph Rintz"];
const hubY = 2.95, hubX = 3.05;
team.forEach((n, i) => {
  const y = 1.7 + i * 0.44;
  rect(0.5, y, 2.25, 0.34, LIGHT);
  text(n, 0.58, y, 2.15, 0.34, { fontSize: 10 });
  arrow(2.75, y + 0.17, hubX - 2.75, hubY - (y + 0.17), GRAY, 1);
});
rect(hubX, hubY - 0.55, 1.65, 1.1, TEAL);
text([{ text: "one SciTech account", options: { bold: true, breakLine: true } },
  { text: "one Git repository", options: { bold: true, breakLine: true } },
  { text: "every build and job", options: { fontSize: 9.5 } }], hubX + 0.08, hubY - 0.55, 1.5, 1.1,
{ fontSize: 11, color: WHITE, align: "center" });
text("Ideas, design and every result discussed together in group meetings; all jobs ran from one account " +
  "so every result traces to one set of job logs.", 0.5, 4.4, 4.25, 0.55, { fontSize: 10, color: GRAY, valign: "top" });
const d0 = 5.0 + 1.55, dw = 9.45 - d0, day = (d) => d0 + (d / 21) * dw; // d = days after 24 Nov
rect(5.0, 1.2, 4.45, 0.5, TEAL);
text("done: engine, 4 parallel versions, all experiments incl. 64 cores, report draft", 5.08, 1.2, 4.3, 0.5,
  { fontSize: 10.5, color: WHITE, bold: true });
[["24 Nov", 0], ["1 Dec", 7], ["8 Dec", 14], ["15 Dec", 21]].forEach(([l, d]) => {
  text(l, day(d) - 0.35, 1.85, 0.7, 0.25, { fontSize: 9, color: GRAY, align: "center" });
  s.addShape(pres.shapes.LINE, { x: day(d), y: 2.12, w: 0, h: 2.15, line: { color: LINE, width: 0.75 },
    objectName: id("grid") });
});
const gantt = [["feedback", 0, 4, NAVY], ["rule × stock type (optional)", 1, 14, null], ["record the video", 7, 16, TEAL],
  ["final check, submit", 17, 21, RED]];
gantt.forEach(([l, a, b, c], i) => {
  const y = 2.25 + i * 0.47;
  text(l, 5.0, y, 1.5, 0.36, { fontSize: 10 });
  if (c) rect(day(a), y + 0.04, day(b) - day(a), 0.28, c);
  else rect(day(a), y + 0.04, day(b) - day(a), 0.28, WHITE, NAVY, { line: { color: NAVY, width: 1, dashType: "dash" } });
});
[[0, "progress review"], [21, "deadline"]].forEach(([d, l]) => {
  s.addShape(pres.shapes.DIAMOND, { x: day(d) - 0.1, y: 4.22, w: 0.2, h: 0.2, fill: { color: RED }, line: { color: RED },
    objectName: id("milestone") });
  text(l, day(d) - 0.7, 4.45, 1.4, 0.25, { fontSize: 9, color: GRAY, align: "center" });
});
s.addNotes("Division of work: we did not split the project into separate pieces. All six of us worked on " +
  "the whole of it: we met, talked through the question, the methods and every result, and everyone brought " +
  "ideas. For organisation, all the code lives in one Git repository and every build and Slurm job ran from one " +
  "SciTech account, so there is one set of job logs and every figure traces to one job. Status, top right: the engine " +
  "and all four parallel versions work, all planned experiments ran, including the 64-core runs this month, and " +
  "the report draft exists. The plan to the 15 December deadline: fold in today's feedback this week; record the " +
  "ten-minute final video in early December; then a final check that every submitted file opens, and make the " +
  "repository public. One optional research question, dashed: does a different rule work on different kinds of " +
  "stocks? Our first pass says no; the proper test needs a nested CSCV, which is the part that would need EuroHPC.");

// ---------------------------------------------------------------- 16. EuroHPC and questions
slide("From SciTech to MareNostrum 5 · questions?");
const big = 3.0, small = big / Math.sqrt(7168 / 32);
rect(0.5, 1.3, big, big, LIGHT, NAVY);
rect(0.5, 1.3 + big - small, small, small, TEAL);
arrow(1.3, 1.3 + big - small - 0.4, -0.6, 0.36, TEAL, 1.5);
text("SciTech share: 32 cores", 1.3, 1.3 + big - small - 0.62, 1.9, 0.3, { fontSize: 11, bold: true, color: TEAL });
text([{ text: "MareNostrum 5", options: { bold: true, breakLine: true } },
  { text: "64 nodes × 112 cores = 7,168 cores", options: { fontSize: 11, color: GRAY } }],
0.6, 1.4, 2.8, 0.6, { fontSize: 13, valign: "top" });
text("area ∝ cores", 0.5, 4.35, 3.0, 0.25, { fontSize: 9, color: GRAY, align: "center" });
s.addChart(pres.charts.BAR, [{
  name: "CPU node-hours",
  labels: ["weak scaling, 1–64 nodes", "porting, failed runs", "CSCV and network studies", "production runs",
    "strong scaling"],
  values: [190, 50, 50, 42, 21],
}], { x: 4.0, y: 1.15, w: 5.5, h: 3.5, barDir: "bar", catAxisOrientation: "maxMin", chartColors: [TEAL],
  barGapWidthPct: 45, showTitle: true, title: "Request: 353 CPU node-hours + 13% margin = 400, plus 80 GPU node-hours",
  titleFontSize: 11, showLegend: false, showValue: true, dataLabelColor: INK, dataLabelFontSize: 10,
  catAxisLabelFontSize: 10, valAxisLabelFontSize: 9, valAxisMinVal: 0, valAxisMaxVal: 220, ...AXES,
  objectName: "EuroHPC budget chart" });
text("wider stock universes · minute-level crypto · nested CSCV", 4.0, 4.75, 5.5, 0.35,
  { fontSize: 12, color: GRAY, align: "center" });
s.addNotes("Finally, the scale-up. The small teal square is our SciTech share, 32 cores; the large square is 64 " +
  "MareNostrum 5 general-purpose nodes, 7,168 cores, to scale. What we would run there: wider stock universes, " +
  "minute-level crypto, and the nested CSCV that tests whether a rule works on a given type of stock. The request " +
  "is 400 CPU and 80 GPU node-hours, derived from the throughput we measured; most of it is scaling studies up to " +
  "64 nodes, not production. Four lessons so far: measure before blaming the network; each phase needs its own " +
  "way of splitting the work; read the compiler's report; and test your claims, because survivorship bias turns " +
  "a 47 percent loss into a 3,142 percent gain. Thank you; we would welcome feedback on what the final report and " +
  "video should emphasise.");

// ---------------------------------------------------------------- write
(async () => {
  await pres.writeFile({ fileName: OUT });
  if (process.env.APPLY_THEME) {
    const { applyTheme } = require(process.env.APPLY_THEME);
    await applyTheme(OUT, THEME);
  }
  console.log("wrote", OUT);
})();
