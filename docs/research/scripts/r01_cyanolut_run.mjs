// R-01: run CyanoLUT's own analysis functions on given readings, outside the browser.
// CyanoLUT is MIT, © 2026 Alberto Areta (github.com/alareta/CyanoLUT). Its code is NOT copied
// here: the functions are read at run time from a local clone, then called with the DOM stubbed.
//
// Usage: node r01_cyanolut_run.mjs <path to CyanoLUT/index.html> < input.json > output.json
// input:  {"mean_0_255": [...]}   8-bit medians, in CyanoLUT step order (negative gray 0 → 255)
// output: {"lut": [...256 ints], "dnorm": [...], "homogenized": [...]}
import { readFileSync } from "node:fs";
import vm from "node:vm";

const html = readFileSync(process.argv[2], "utf8");
const input = JSON.parse(readFileSync(0, "utf8"));

function extract(name) {
  const start = html.indexOf(`function ${name}(`);
  if (start < 0) throw new Error(`function ${name} not found`);
  let depth = 0;
  for (let i = html.indexOf("{", start); i < html.length; i++) {
    if (html[i] === "{") depth++;
    else if (html[i] === "}" && --depth === 0) return html.slice(start, i + 1);
  }
  throw new Error(`unbalanced ${name}`);
}

const names = [
  "stepWeights", "pava", "pchip", "prefilter", "prefilterOn", "homogenizeDensities",
  "pchipSmoothFn", "densitiesWithDiscard", "effectiveDensities", "correctionLUT",
];
// Default UI state: homogenize (PAVA + PCHIP) on, prefilter off, invert off, nothing discarded.
const toggles = { a_smooth: true, a_prefilter: false, a_invert: false };
const context = {
  Math, Set,
  document: { getElementById: (id) => ({ checked: toggles[id] ?? false }) },
  discarded: new Set(),
};
const rows = input.mean_0_255.map((mean, idx) => {
  const refl = mean / 255;
  return { idx, mean, refl, D: -Math.log10(Math.max(refl, 0.002)) };
});
const dmin = Math.min(...rows.map((r) => r.D));
rows.forEach((r) => (r.Dnorm = r.D - dmin));
context.measured = { n: rows.length, rows };
vm.createContext(context);
vm.runInContext(names.map(extract).join("\n") + "\nvar __out = { lut: correctionLUT(), " +
  "homogenized: effectiveDensities() };", context);
process.stdout.write(JSON.stringify({
  lut: context.__out.lut, dnorm: rows.map((r) => r.Dnorm), homogenized: context.__out.homogenized,
}) + "\n");
