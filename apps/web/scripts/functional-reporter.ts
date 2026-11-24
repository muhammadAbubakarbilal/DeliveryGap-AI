import fs from "node:fs";
import path from "node:path";
import type { Reporter, TestCase, TestResult, TestStep } from "@playwright/test/reporter";

export default class FunctionalReporter implements Reporter {
  private actions = new Map<string, {action: string; location: TestStep["location"]; failed: boolean}[]>();
  private results: object[] = [];
  onStepEnd(test: TestCase, _result: TestResult, step: TestStep) {
    if (step.category !== "pw:api" || !/click|fill|check|select|press|navigate|download|upload/i.test(step.title)) return;
    const rows = this.actions.get(test.id) ?? [];
    // Filled values can contain credentials or source text; record the action and
    // source location without copying any entered values into this evidence log.
    rows.push({action: /^fill\b/i.test(step.title) ? "Fill [value omitted]" : step.title,
      location: step.location, failed: !!step.error});
    this.actions.set(test.id, rows);
  }
  onTestEnd(test: TestCase, result: TestResult) {
    this.results.push({scenario: test.title, file: test.location.file, status: result.status,
      errors: result.errors.map(error => error.message), actions: this.actions.get(test.id) ?? [],
      meaning: "Actions are exercised interactions. Business acceptance is established by the scenario assertions, never by clicking alone."});
  }
  onEnd() {
    const directory = path.resolve(__dirname, "../../../.cache");
    fs.mkdirSync(directory, {recursive: true});
    fs.writeFileSync(path.join(directory, "functional-actions.json"), JSON.stringify(this.results, null, 2));
  }
}
