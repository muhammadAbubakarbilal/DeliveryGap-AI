import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "../../..");
const read = name => JSON.parse(fs.readFileSync(path.join(root, ".cache", name), "utf8"));
const runs = [read("functional-actions-suite.json"), read("functional-actions-retest.json"), read("functional-actions-extra-first.json"), read("functional-actions.json")];
const scenarios = new Map();
for (const [index, run] of runs.entries()) {
  for (const result of run) {
    const prior = scenarios.get(result.scenario);
    const actions = result.actions.map(action => ({...action,
      action: /^fill\b/i.test(action.action) ? "Fill [value omitted]" : action.action}));
    scenarios.set(result.scenario, {
      scenario: result.scenario,
      file: path.relative(root, result.file).replaceAll("\\", "/"),
      finalObservedStatus: result.status,
      attempts: [...(prior?.attempts ?? []), {run: ["full suite", "focused retest", "additional controls", "additional controls retest"][index], status: result.status,
        errors: result.errors, actions}],
    });
  }
}
const rows = [...scenarios.values()];
const totals = rows.reduce((counts, row) => {
  counts[row.finalObservedStatus] = (counts[row.finalObservedStatus] ?? 0) + 1;
  return counts;
}, {});
const output = {meaning: "Latest observed status per scenario across the full run and focused retest. This is not a clean single full-suite run, exhaustive control coverage, or live-provider acceptance. Filled values are omitted.",
  totals, scenarios: rows};
fs.writeFileSync(path.join(root, "docs/functional-scenario-results.json"), JSON.stringify(output, null, 2) + "\n");
console.log(JSON.stringify(totals));
