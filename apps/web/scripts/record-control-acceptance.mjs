import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "../../..");
const read = file => JSON.parse(fs.readFileSync(path.join(root, file), "utf8"));
const inventory = read("docs/functional-control-inventory.json");
const results = read("docs/functional-scenario-results.json");
for (const [name, status, error] of [
  ["one arbitrary project completes", "failed", "Fixture selected a retrieved test artifact; the unchanged scope-citation locator could not find a scope link."],
  ["source upload parses", "timedOut", "Seeded project had moved beyond page one; setup now uses the existing project search."],
]) {
  const scenario = results.scenarios.find(row => row.scenario.startsWith(name));
  if (scenario && !scenario.attempts.some(attempt => attempt.run === "continuation-interrupted-regression")) {
    scenario.attempts.push({run: "continuation-interrupted-regression", status, errors: [error], actions: [], evidence: "../.cache/continuation-interrupted-regression/", note: "Run interrupted after these failures; no completed reporter output. Final regression below determines latest status."});
  }
}
for (const control of inventory.controls) {
  control.status = "NOT TESTED";
  control.evidence = "No individual passing scenario mapped; source presence and route rendering do not establish behavior.";
  delete control.acceptance;
  delete control.failurePathAcceptance;
}
for (const file of ["continuation-actions-first.json", "continuation-actions-second.json", "continuation-actions-finance-first.json", "continuation-actions-finance-and-faults.json", "continuation-actions-parsing-first.json", "continuation-actions-parsing.json", "continuation-actions-regression.json", "continuation-actions-evaluation-cancel.json", "continuation-actions-ux-retest.json", "critical-actions-first.json", "critical-actions-second.json", "critical-actions-third.json", "critical-actions-final.json"].filter(file => fs.existsSync(path.join(root, ".cache", file)))) {
  for (const row of read(`.cache/${file}`)) {
    let scenario = results.scenarios.find(item => item.scenario === row.scenario);
    if (!scenario) {
      scenario = {scenario: row.scenario, file: path.relative(root, row.file).replaceAll("\\", "/"), attempts: []};
      results.scenarios.push(scenario);
    }
    if (!scenario.attempts.some(attempt => attempt.run === file)) scenario.attempts.push({run: file, status: row.status, errors: row.errors, actions: row.actions});
    scenario.finalObservedStatus = row.status;
  }
}
results.totals = results.scenarios.reduce((counts, row) => ({...counts, [row.finalObservedStatus]: (counts[row.finalObservedStatus] ?? 0) + 1}), {});
fs.writeFileSync(path.join(root, "docs/functional-scenario-results.json"), JSON.stringify(results, null, 2) + "\n");

function cover(file, tokens, scenarioName, observed) {
  const scenario = results.scenarios.find(row => row.scenario.includes(scenarioName));
  if (!scenario || scenario.finalObservedStatus !== "passed") { console.warn(`No passing evidence for ${scenarioName}`); return; }
  for (const token of tokens) {
    const controls = inventory.controls.filter(row => row.file.endsWith(file) && row.source.includes(token));
    if (!controls.length) { console.warn(`Unmapped: ${file}: ${token}`); continue; }
    for (const control of controls) {
      control.status = "PASS";
      control.priority = "high-impact action or input";
      control.acceptance = {action: token, intendedPurpose: `Perform ${token} in the named workflow`, scenario: scenario.scenario,
        observed, evidence: `functional-scenario-results.json: ${scenario.scenario}`, testFile: scenario.file,
        scope: "Observed scenario only; browser uses disposable SQLite and controlled providers. Not universal validation or live-provider acceptance."};
      control.evidence = control.acceptance.evidence;
    }
  }
}

cover("admin/users/page.tsx", ["Add person", "Create account", 'name="display_name"', 'name="email"', 'maxLength={256} required autoComplete="new-password"'], "direct account creation", "Account persisted, could sign in, and had zero project memberships.");
cover("admin/users/page.tsx", ["Save password", "toggle(user)", "setResetUser(user)", 'required minLength={12} maxLength={256} autoComplete="new-password"'], "signup approval, password reset", "Enable permitted sign-in; reset changed credentials; disable rejected sign-in. No project access was granted by account activation.");
cover("clients/page.tsx", ["Save client", "setEditing(row)", "New client"], "direct account creation", "Client creation and name revision persisted after reload.");
cover("projects/[id]/page.tsx", ["Save project owner", 'name="owner_id"', "Remove", 'aria-label={`Role for', "Save changes", 'name="status"'], "owner transfer membership removal", "Owner transferred to active lead and back; membership role updated then removed; archive blocked draft creation while preserving the baseline; restore persisted.");
cover("projects/[id]/page.tsx", ["Add member", 'name="role"', 'name="email"', "Revoke external AI consent"], "authenticated project setup", "Membership and settings survived reload; AI consent enable/revoke state changed visibly.");
cover("projects/page.tsx", ['"Create project"'], "project creation retries a lost response", "A retried lost response did not duplicate the project. This maps the form submit only, not the empty-state opener.");
cover("delivery-planning.tsx", ["Save project plan", 'name={name}'], "manual decisions financial revisions", "Recorded rates produced cost 320, billable 800 and margin 580; unknown estimates remained unknown after clearing and reload.");
cover("delivery-planning.tsx", ["Save milestone", "Edit milestone", "Create task", "Save task", "Edit task", 'name="depends_on_id"', 'name="priority"', 'name="milestone_id"'], "milestone edits task dependency", "Milestone completion and task dependency persisted. Cyclic dependency was rejected without changing saved tasks.");
cover("change-impact.tsx", ["Save assessment revision", "Save commercial assessment", 'name="notes"', 'name="estimated_hours"', 'name="approved_change_fee"', 'name="assumptions"'], "manual decisions financial revisions", "Two impact revisions persisted; 8 hours at cost 40/bill 100 with fee 900 produced 320/800/580; clearing hours/fee persisted as unknown.");
cover("change-impact.tsx", ["Generate AI impact interpretation", "Generate AI explanation"], "scope, impact, and commercial", "Provider fixture explanations persisted separately from deterministic financial and dependency data.");
cover("manual-change.tsx", ["Save manual proposal", 'name="request"', 'name="rationale"'], "manual decisions financial revisions", "Source-cited manual conflict proposal saved; clarification and dismissal persisted without approving scope.");
cover("analysis-workspace.tsx", ["Dismiss proposal", "Request clarification"], "manual decisions financial revisions", "Reviewer decisions were saved and displayed after reload; decision is not a scope approval.");
cover("analysis-workspace.tsx", ["Confirm proposal"], "one arbitrary project completes", "Confirmed proposal persisted through the cross-feature journey.");
cover("grounded-analysis.tsx", ["Queue change analysis"], "queued change analysis saves", "Grounded findings and operation provenance persisted for review.");
cover("grounded-analysis.tsx", ["Retry failed analysis"], "failed analysis retry preserves", "Retry reused its idempotency key across a lost response.");
cover("grounded-analysis.tsx", ["Cancel analysis"], "provider failures retry", "Running provider fixture paused, cancellation saved, worker resumed, and no analysis output was committed.");
cover("requirement-extraction.tsx", ["Extract drafts"], "background extraction creates", "Exact cited drafts saved for human review.");
cover("requirement-extraction.tsx", ["Retry failed extra"], "failed extraction retry preserves", "Retry reused its idempotency key across a lost response.");
cover("requirement-extraction.tsx", ["Cancel extraction"], "provider failures retry", "Running extraction cancelled; resuming the fixture did not add requirement drafts.");
cover("requirements-workspace.tsx", ["Request revision", "Create revision", "/reject`"], "negative requirement delivery", "Quality needs-revision decision and rejected requirement revision persisted; baseline stayed unchanged.");
cover("requirements-workspace.tsx", ["Create draft", "Save draft", "/approve`", "Publish baseline"], "scope, impact, and commercial", "Source-backed requirement and revisions saved, approved and frozen in a baseline.");
cover("requirements-workspace.tsx", ["Analyze Requirement Quality", "Accept finding"], "requirement quality review and AI executive", "Provider quality proposal and accepted human review persisted; requirement content was not silently changed.");
cover("requirements-workspace.tsx", ["Dismiss finding"], "one arbitrary project completes", "Quality proposal dismissed before requirement approval and baseline publication.");
cover("requirements-workspace.tsx", ["Retry quality analysis"], "provider failures retry", "Injected provider failure retried the same operation to success with exactly two attempts.");
cover("requirements-workspace.tsx", ["Split into drafts", "Remove this child", "Add another child requirement", "Create merged draft", "Create split drafts"], "split removes the chosen child", "Chosen child removed with remaining field values intact; split/merge saved and reloaded without changing baseline content.");
cover("evidence-workspace.tsx", ["Save artifact", "Revise</button>", "Cancel revision", "View recent history", "Link evidence", 'name="executed_at"', 'name="environment"', 'name="accept"'], "evidence revisions invalidate", "Cancelling edit wrote no revision; committed revision made accepted link stale; original history and frozen report were preserved.");
cover("evidence-workspace.tsx", [">Accept</button>"], "evidence revisions invalidate", "Reacceptance explicitly recorded artifact revision 2; old report bytes stayed unchanged.");
cover("evidence-workspace.tsx", ["/traceability/links/bulk-review"], "CSV partial import validates", "Both bulk accept/reject controls exercised; persisted decisions changed coverage filter results correctly.");
cover("evidence-workspace.tsx", [">Reject</button>"], "evidence revisions invalidate", "Individual rejection persisted after artifact reacceptance; frozen report bytes remained unchanged.");
cover("analysis-workspace.tsx", ["Replay synthetic fixture"], "scope, impact, and commercial", "Explicit synthetic replay saved reviewable proposals; no live inference claimed.");
cover("experiment-comparison.tsx", ["!confirmed || !catalog"], "evaluation lab persists", "Confirmed synthetic comparison completed and persisted with fixture provenance.");
cover("experiment-comparison.tsx", ["Cancel experiment"], "running evaluation cancels", "Running evaluation cancelled and remained cancelled after reload; no classification quality result published.");
cover("delivery-intelligence.tsx", ["Analyze Delivery", "Confirm finding"], "promise-to-delivery analysis uses", "Provider draft and confirmed human review persisted across reload.");
cover("delivery-intelligence.tsx", ["Save evidence"], "one arbitrary project completes", "Recorded failed test became an accepted contradiction, which remained authoritative.");
cover("delivery-intelligence.tsx", ["Reject finding", "Request more evidence"], "negative requirement delivery", "Separate runs saved rejected and request-more-evidence decisions without task execution.");
cover("evidence-discovery.tsx", ["Discover evidence with AI"], "semantic evidence discovery persists", "Cited proposal persisted and required human review.");
cover("evidence-discovery.tsx", ["Retry discovery"], "provider failures retry", "Injected failure retried to success on the same operation with two attempts.");
cover("github-evidence.tsx", ["Update connection"], "milestone edits task dependency", "Repository and replacement credential fingerprint persisted; replaced token was rejected before any external request.");
cover("github-evidence.tsx", ["Sync evidence"], "invalid upload and GitHub credentials", "Mismatched token rejected before external request; missing token disabled synchronization; outsider access rejected.");
cover("imports-reports.tsx", ["Preview CSV", "Confirm import"], "CSV partial import validates", "Preview wrote no records; rejected partial commit without consent; one valid row imported with explicit consent; invalid row remained rejected.");
cover("imports-reports.tsx", ["Generate executive report", "Preview revision"], "requirement quality review and AI executive", "Frozen AI report persisted with provenance, preview and download.");
cover("project-risks.tsx", ["Refresh risks"], "one arbitrary project completes", "Repeated refresh did not duplicate risks.");
cover("project-risks.tsx", ["Acknowledge", "Resolve", "decide(risk, \"dismissed\")", "Reopen"], "source versions preserve originals", "Each risk review state persisted after reload and matched the API.");
cover("project-risks.tsx", ["Generate AI interpretation"], "silent risk interpretation reloads", "Provider explanation did not change the deterministic risk or human review state.");
cover("recovery-copilot.tsx", ["Draft recovery plan", ">Approve</button>", "Execute approved task"], "recovery copilot waits", "Provider proposal required approval and reload before single task execution.");
cover("recovery-copilot.tsx", [">Reject</button>"], "negative requirement delivery", "Rejected recovery persisted, execution control disappeared, and task count remained zero.");
cover("scenario-analysis.tsx", ["Run scenario"], "parsing retry preserves", "Resolve blocker, remove deliverable and add capacity simulations persisted; task records remained identical.");
cover("scenario-analysis.tsx", ["Generate AI explanation"], "scenario explanation is provider-backed", "Provider explanation persisted without changing saved simulation values.");
cover("evaluation-review.tsx", ["Create dataset from baseline", "Add human-labeled case", "Freeze reviewed dataset version", "Save annotation", "Freeze reviewed evaluation snapshot", "Compare snapshots"], "project-authored evaluation cases", "Cases, annotations and snapshots persisted; comparison preserved run selection; adding a case created revision 2 while retaining frozen revision 1.");
cover("project-assistant.tsx", ["Ask AI"], "project assistant answers from retrieved", "Retrieved citation-backed answer and inspector provenance survived reload.");
cover("source-workspace.tsx", ["Upload source"], "source upload parses", "Uploaded original was parsed and its downloaded bytes matched exactly.");
cover("source-workspace.tsx", ["Add a new version"], "source versions preserve originals", "New source version persisted; switching back retained original text and original download bytes.");
cover("source-workspace.tsx", ["Retry parsing"], "parsing retry preserves", "Retry of malformed PDF source recorded another failed parse attempt, retained original bytes, and did not fabricate parsed content.");

// These fields were operated individually and their specific persisted effects asserted.
cover("delivery-planning.tsx", ['name="client_id"', 'name="start_date"', 'name="target_date"', 'name="title" required maxLength={300}', 'name="status" defaultValue={task?', 'name="assigned_to"', 'name="estimated_days"', 'name="due_date" type="date" defaultValue={task?', 'name="acceptance_criteria"'], "critical controls: client assignment", "Client and dates persisted; assignee, in_review status, four-day duration, task due date and acceptance criteria matched API records. Stale financial save returned 409; lead client removal and downgraded user's stale form returned 403. Admin removal succeeded. DG-05 fixed and retested.");
cover("requirement-evidence-picker.tsx", ['name={`${namePrefix}source_version_id`}', 'name={`${namePrefix}source_span_id`}', 'name={`${namePrefix}source_quote`}', "Next passages", "Previous passages"], "critical controls: exact citations", "Selected passage 26 on page two, returned to page one without losing the citation. Invented quote rejected with zero drafts added; exact original quote and version persisted.");
cover("requirements-workspace.tsx", ['name="title"', 'name="kind"', 'setQualitySelected({})', 'checked={Boolean(qualitySelected[requirement.id])}', 'checked={selected[requirement.id] === version.id}'], "critical controls: exact citations", "Saved non-functional requirement title/type matched. Selected two baseline revisions, deselected one, published exactly the retained revision and preserved original baseline. Cleared both quality selections, selected one, and persisted a quality run with requirements_count=1.");
cover("imports-reports.tsx", ['value={kind}', 'CSV file<input', 'id="report-baseline"', "Customize report findings (optional)", 'selectedRunIds.includes(run.id)', 'classifications.includes(value)', 'reviewStatuses.includes(value)', "Preview snapshot", "Inspect import"], "critical controls: report filters", "Switched baselines and retained only the original baseline's selected run. Saved snapshot filters and finding IDs matched the selected confirmed CONFLICT; excluded pending proposal absent from preview and CSV. Test import persisted canonical pass status/environment and retained immutable report. Other classification/review-state options are not individually established by this check.");

// Failure-path PASS does not establish successful external synchronization.
for (const control of inventory.controls.filter(row => row.file.endsWith("github-evidence.tsx") && row.source.includes("Sync evidence"))) {
  control.failurePathAcceptance = control.acceptance;
  control.status = "BLOCKED";
  control.evidence = "Failure path passed; successful live synchronization blocked: no test repository/token supplied or configured in environment.";
}
for (const control of inventory.controls) {
  if (control.file.endsWith("grounded-analysis.tsx") && control.source.includes("Queue change analysis")) {
    control.liveProviderAcceptance = {status: "FAIL", retest: "BLOCKED", observed: "Original decomposition HTTP 503 after retries; continuation decomposition succeeded, classification HTTP 429 quota_exhausted.", evidence: "../artifacts/evaluation/live-scope-a17f9ebc714b44569df6b36bfed435f4.json"};
  }
  if (control.file.endsWith("recovery-copilot.tsx") && control.source.includes("Draft recovery plan")) {
    control.liveProviderAcceptance = {status: "FAIL", retest: "BLOCKED", observed: "Historical gateway validation_failed caused fallback; independent continuation HTTP 429 quota_exhausted. No live AI plan accepted.", evidence: "../artifacts/evaluation/live-recovery-f767c8bbbf044eb19246a10531fb01e0.json"};
  }
}
inventory.acceptanceSummary = {
  date: "2026-10-29", unit: "source declarations; PASS applies only to the documented scenario",
  counts: inventory.controls.reduce((counts, row) => ({...counts, [row.status]: (counts[row.status] ?? 0) + 1}), {}),
  liveProviderLimit: "Fixture-backed AI control passes do not establish live AI quality. Scope and recovery live checks are quota-blocked; historical recovery finish reason is unavailable.",
};
fs.writeFileSync(path.join(root, "docs/functional-control-inventory.json"), JSON.stringify(inventory, null, 2) + "\n");
console.log(JSON.stringify({scenarios: results.totals, controls: inventory.acceptanceSummary.counts}));
