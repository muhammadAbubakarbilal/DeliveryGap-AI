import { expect, test, type Page } from "@playwright/test";
import { access, mkdir, rename, writeFile } from "node:fs/promises";
import path from "node:path";
import { randomUUID } from "node:crypto";

type JsonRecord = Record<string, unknown>;
type Project = { id: string; name: string };
type Source = { version_id: string };
type Span = { id: string; text: string };
type Spans = { items: Span[] };
type Requirement = { id: string; versions: { id: string }[] };
type Baseline = { id: string };
type Artifact = { id: string };
type Task = { id: string };

type ProviderFault = {
  id: string;
  action: "fail" | "pause";
  marker: string;
  claimed: string;
  release: string;
  done: string;
};

const providerFaultDirectory = path.resolve(
  __dirname,
  "../../../.cache/playwright-provider-faults",
  process.env.PLAYWRIGHT_RUN_ID ?? "local",
);

function providerFault(kind: string, action: ProviderFault["action"]): ProviderFault {
  const id = randomUUID();
  const marker = path.join(providerFaultDirectory, `${id}.json`);
  const stem = path.join(providerFaultDirectory, id);
  return {
    id,
    action,
    marker,
    claimed: `${stem}.claimed`,
    release: `${stem}.release`,
    done: `${stem}.done`,
  };
}

async function pathExists(target: string) {
  try {
    await access(target);
    return true;
  } catch {
    return false;
  }
}

async function injectProviderFault(fault: ProviderFault, kind: string) {
  await mkdir(providerFaultDirectory, { recursive: true });
  const temporary = `${fault.marker}.tmp`;
  await writeFile(temporary, JSON.stringify({ id: fault.id, kind, action: fault.action }), {
    flag: "wx",
  });
  await rename(temporary, fault.marker);
}

async function retireProviderFault(fault: ProviderFault) {
  if (fault.action === "pause" && await pathExists(fault.claimed) && !await pathExists(fault.done)) {
    await writeFile(fault.release, "release");
    await expect.poll(() => pathExists(fault.done), { timeout: 10_000 }).toBe(true);
    return;
  }
  try {
    await writeFile(fault.claimed, "retired", { flag: "wx" });
  } catch (error) {
    if (!(error instanceof Error) || !("code" in error) || error.code !== "EEXIST") throw error;
  }
}

test("lifecycle controls archive and restore clients tasks and milestones and complete projects", async ({page}) => {
  test.setTimeout(120_000);
  await signIn(page);
  const {project} = await createProject(page, "Lifecycle browser acceptance", false);
  const client = await write<{id: string}>(page, "/api/v1/clients", "POST", {
    name: "Lifecycle browser client",
    contact_email: "",
    notes: "Synthetic browser test record",
  });

  await page.goto("/clients");
  await expect(page.getByRole("heading", {name: "Lifecycle browser client", exact: true})).toBeVisible();
  page.once("dialog", dialog => dialog.accept());
  const clientCard = page.locator("section.panel").filter({has: page.getByRole("heading", {name: "Lifecycle browser client", exact: true})});
  await clientCard.getByRole("button", {name: "Move to previous clients", exact: true}).click();
  await page.getByRole("navigation", {name: "Client lifecycle views"}).getByRole("button", {name: "Previous clients", exact: true}).click();
  await expect(page.getByRole("heading", {name: "Lifecycle browser client", exact: true})).toBeVisible();
  await clientCard.getByRole("button", {name: "Restore client", exact: true}).click();
  await page.getByRole("navigation", {name: "Client lifecycle views"}).getByRole("button", {name: "Current clients", exact: true}).click();
  await expect(page.getByRole("heading", {name: "Lifecycle browser client", exact: true})).toBeVisible();
  expect((await read<{id: string; archived: boolean}[]>(page, "/api/v1/clients")).find(row => row.id === client.id)).toMatchObject({archived: false});

  await page.goto(`/projects/${project.id}/tasks`);
  await page.getByRole("button", {name: "Add milestone", exact: true}).click();
  await page.getByLabel("Milestone title", {exact: true}).fill("Lifecycle browser milestone");
  await page.getByRole("button", {name: "Save milestone", exact: true}).click();
  await page.getByRole("button", {name: "Edit milestone", exact: true}).click();
  await page.getByRole("combobox", {name: "Milestone status", exact: true}).selectOption("completed");
  await page.getByRole("button", {name: "Save milestone", exact: true}).click();
  await page.getByRole("button", {name: "Completed", exact: true}).first().click();
  await expect(page.getByRole("heading", {name: "Lifecycle browser milestone", exact: true})).toBeVisible();
  await page.getByRole("button", {name: "Archive milestone", exact: true}).click();
  await page.getByRole("button", {name: "Archived", exact: true}).first().click();
  await expect(page.getByRole("button", {name: "Restore milestone", exact: true})).toBeVisible();
  await page.getByRole("button", {name: "Restore milestone", exact: true}).click();
  await page.getByRole("button", {name: "Completed", exact: true}).first().click();
  await expect(page.getByRole("heading", {name: "Lifecycle browser milestone", exact: true})).toBeVisible();

  await page.getByRole("button", {name: "Create task", exact: true}).click();
  await page.getByLabel("Task title", {exact: true}).fill("Lifecycle browser task");
  await page.getByRole("button", {name: "Save task", exact: true}).click();
  await page.getByRole("button", {name: "Edit task", exact: true}).click();
  await page.getByRole("combobox", {name: "Status", exact: true}).selectOption("done");
  await page.getByRole("button", {name: "Save task", exact: true}).click();
  await page.getByRole("button", {name: "Completed", exact: true}).last().click();
  await expect(page.getByRole("heading", {name: "Lifecycle browser task", exact: true})).toBeVisible();
  await page.getByRole("button", {name: "Archive task", exact: true}).click();
  await page.getByRole("button", {name: "Archived", exact: true}).last().click();
  await page.getByRole("button", {name: "Restore task", exact: true}).click();
  await page.getByRole("button", {name: "Completed", exact: true}).last().click();
  await expect(page.getByRole("heading", {name: "Lifecycle browser task", exact: true})).toBeVisible();

  await page.goto(`/projects/${project.id}`);
  await page.getByRole("button", {name: "Settings", exact: true}).click();
  await page.getByRole("combobox", {name: "Lifecycle status", exact: true}).selectOption("completed");
  await page.getByRole("button", {name: "Save changes", exact: true}).click();
  await expect(page.locator(".page-heading .badge-group .badge:not(.demo)")).toHaveText("Completed");
  await page.goto("/projects");
  await page.getByRole("button", {name: "Completed", exact: true}).click();
  const projectCard = page.getByRole("link").filter({
    has: page.getByRole("heading", {name: "Lifecycle browser acceptance", exact: true}),
  });
  await expect(projectCard).toBeVisible();
  await projectCard.click();
  await page.getByRole("button", {name: "Settings", exact: true}).click();
  await page.getByRole("combobox", {name: "Lifecycle status", exact: true}).selectOption("active");
  await page.getByRole("button", {name: "Save changes", exact: true}).click();
  await expect(page.locator(".page-heading .badge-group .badge:not(.demo)")).toHaveText("Active");
});

test("critical controls: report filters and test imports preserve selected evidence", async ({page}) => {
  test.setTimeout(120_000);
  await signIn(page);
  const {project, base, baseline, requirementVersionId} = await createProject(page, "Critical report controls", false);
  const quote = "Checkout accepts USD payments only and shows a clear confirmation.";
  const run = await write<{id: string; findings: {id: string}[]}>(page, `${base}/manual-analysis`, "POST", {baseline_id: baseline.id, input_text: "Add EUR", classification: "CONFLICT", summary: "Included conflict proposal", requirement_version_id: requirementVersionId, evidence_quote: quote});
  await write(page, `${base}/findings/${run.findings[0].id}/decision`, "POST", {decision: "confirmed", expected_status: "pending", expected_revision: 1});
  await write(page, `${base}/manual-analysis`, "POST", {baseline_id: baseline.id, input_text: "Clarify checkout", classification: "AMBIGUOUS", summary: "Excluded pending proposal"});
  const secondBaseline = await write<Baseline>(page, `${base}/baselines`, "POST", {requirement_version_ids: [requirementVersionId]});
  await page.goto(`/projects/${project.id}/evidence`);
  await page.getByRole("combobox", {name: "Approved scope version", exact: true}).selectOption(baseline.id);
  await page.getByText("Customize report findings (optional)", {exact: true}).click();
  const included = page.getByLabel("Include review", {exact: true});
  await expect(included).toHaveCount(2);
  await included.nth(1).check();
  await page.getByRole("group", {name: "Finding classifications", exact: true}).getByLabel("Conflicts with agreed scope", {exact: true}).check();
  await page.getByRole("group", {name: "Review states", exact: true}).getByLabel("Confirmed by reviewer", {exact: true}).check();
  await page.getByRole("combobox", {name: "Approved scope version", exact: true}).selectOption(secondBaseline.id);
  await expect(included).toHaveCount(0);
  await page.getByRole("combobox", {name: "Approved scope version", exact: true}).selectOption(baseline.id);
  await expect(included.nth(1)).toBeChecked();
  await page.getByRole("button", {name: "Generate executive report", exact: true}).click();
  await expect(page.getByRole("button", {name: "Preview revision 1", exact: true})).toBeVisible({timeout: 20_000});
  const reports = await read<{id: string}[]>(page, `${base}/reports`);
  const report = await read<{baseline_id: string; filters: JsonRecord; findings: {id: string}[]}>(page, `${base}/reports/${reports[0].id}`);
  expect(report.baseline_id).toBe(baseline.id);
  expect(report.filters).toEqual({run_ids: [run.id], classifications: ["CONFLICT"], review_statuses: ["confirmed"]});
  expect(report.findings.map(row => row.id)).toEqual([run.findings[0].id]);
  await page.getByRole("button", {name: "Preview revision 1", exact: true}).click();
  await expect(page.locator("pre")).toContainText("Included conflict proposal");
  await expect(page.locator("pre")).not.toContainText("Excluded pending proposal");
  const csvDownload = await page.request.get(`${base}/reports/${reports[0].id}/download?format=csv`);
  expect(csvDownload.status()).toBe(200);
  expect(await csvDownload.text()).toContain("Included conflict proposal");
  await page.getByText("Import delivery evidence (optional)", {exact: true}).click();
  await page.getByRole("combobox", {name: "CSV kind", exact: true}).selectOption("test");
  const csv = "test_id,name,result,executed_at,environment,requirement_id\nCRIT-TEST,Selected imported test,passed,2026-10-29T10:00:00Z,isolated,REQ-001\n";
  await page.getByLabel("CSV file", {exact: true}).setInputFiles({name: "critical.csv", mimeType: "text/csv", buffer: Buffer.from(csv)});
  await page.getByRole("button", {name: "Preview CSV", exact: true}).click();
  await expect(page.getByText("1 valid rows; 0 rejected rows.", {exact: true})).toBeVisible();
  expect(await read<JsonRecord[]>(page, `${base}/artifacts`)).toHaveLength(0);
  await page.getByRole("button", {name: "Confirm import", exact: true}).click();
  await expect(page.getByText(/Accepted: 1; rejected: 0; changed: 1; unchanged: 0/)).toBeVisible({timeout: 20_000});
  await page.reload();
  await page.locator("details.delivery-tool-disclosure").filter({hasText: "Import and report activity"}).locator("summary").click();
  await page.getByRole("button", {name: "Inspect import", exact: true}).click();
  await expect(page.getByText("1 valid rows; 0 rejected rows.", {exact: true})).toBeVisible();
  // CSV import normalizes the accepted alias "passed" to canonical "pass".
  expect((await read<JsonRecord[]>(page, `${base}/artifacts`))[0]).toMatchObject({kind: "test", external_id: "CRIT-TEST", status: "pass", environment: "isolated"});
  expect(await read<JsonRecord>(page, `${base}/reports/${reports[0].id}`)).toEqual(report);
});

test("portfolio assistant is explicitly granted and distinguishes deterministic counts from AI consent", async ({page}) => {
  await signIn(page);
  const {project} = await createProject(page, "Assistant scope distinction");
  await page.getByText("Tools", { exact: true }).click();
  await expect(page.getByRole("link", {name: "Project AI", exact: true})).toBeVisible();
  await expect(page.getByRole("link", {name: "Portfolio AI", exact: true})).toBeVisible();
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", {name: "Platform overview", exact: true})).toBeVisible();
  await expect(page.getByRole("region", {name: "Portfolio metrics"})).toBeVisible();
  await page.getByText("Filter projects", {exact: true}).click();
  await page.getByLabel("Project lifecycle").selectOption("completed");
  await page.getByText("View matching projects", {exact: true}).click();
  await expect(page.getByRole("heading", {name: "Projects", exact: true})).toBeVisible();

  await page.goto("/assistant");
  await expect(page.getByRole("heading", {name: "Project AI", exact: true})).toBeVisible();
  await expect(page.getByText(/Each conversation is limited to that project/)).toBeVisible();
  await page.goto(`/projects/${project.id}/assistant`);
  await expect(page.getByRole("heading", {name: "Project AI Assistant", exact: true})).toBeVisible();
  await expect(page.getByText(/limited to this project/)).toBeVisible();

  await page.goto("/management-assistant");
  await expect(page.getByRole("heading", {name: "Portfolio AI Assistant", exact: true})).toBeVisible();
  await expect(page.getByRole("radio", {name: /All projects/})).toBeChecked();
  await expect(page.getByRole("heading", {name: "Ask anything about delivery", exact: true})).toBeVisible();
  await expect(page.locator(".management-scope-card")).toHaveCount(3);
  await expect(page.locator(".management-scope-card").first()).toHaveCSS("display", "grid");
  await expect(page.locator(".management-scope-card input[type=radio]").first()).toHaveCSS("width", "18px");
  await page.setViewportSize({width: 390, height: 844});
  const mobileColumns = await page.locator(".management-scope-options").evaluate(element => getComputedStyle(element).gridTemplateColumns.split(" ").length);
  expect(mobileColumns).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.setViewportSize({width: 1280, height: 900});
  await expect(page.getByText(/Portfolio counts are calculated directly/)).toBeVisible();
  await page.getByLabel("Your question", {exact: true}).fill("What should be reviewed?");
  await expect(page.getByRole("button", {name: "Ask AI", exact: true})).toBeEnabled();

  await page.getByRole("button", {name: "Sign out", exact: true}).click();
  await page.goto("/login");
  await page.getByLabel("Email address").fill("reviewer@example.com");
  await page.getByLabel("Password", {exact: true}).fill("smoke-only-password");
  await page.getByRole("button", {name: "Sign in", exact: true}).click();
  await expect(page).toHaveURL(/\/projects(?:\/)?$/);
  await page.getByText("Tools", { exact: true }).click();
  await expect(page.getByRole("link", {name: "Project AI", exact: true})).toBeVisible();
  await page.goto("/assistant");
  await expect(page.getByRole("heading", {name: "Project AI", exact: true})).toBeVisible();
  await expect(page.getByRole("heading", {name: "Ask a management question", exact: true})).toHaveCount(0);
  await page.goto("/management-assistant");
  await expect(page.getByRole("heading", {name: "Portfolio AI access required", exact: true})).toBeVisible();
});

test("super admin completes a multi-project management conversation and reopens its evidence", async ({page}) => {
  test.setTimeout(180_000);
  await signIn(page);
  const before = await read<JsonRecord>(page, "/api/v1/management/dashboard?status=active");
  const alpha = await createProject(page, "Portfolio journey Alpha");
  const beta = await createProject(page, "Portfolio journey Beta");
  const after = await read<JsonRecord>(page, "/api/v1/management/dashboard?status=active");
  const [alphaDashboard, betaDashboard] = await Promise.all([
    read<JsonRecord>(page, `/api/v1/management/dashboard?project_id=${alpha.project.id}`),
    read<JsonRecord>(page, `/api/v1/management/dashboard?project_id=${beta.project.id}`),
  ]);

  expect(after.total_projects).toBe((before.total_projects as number) + 2);
  expect((after.metrics as JsonRecord).total_projects).toBe(
    Number((before.metrics as JsonRecord).total_projects) + 2,
  );
  expect((alphaDashboard.projects as JsonRecord[]).map(project => project.id)).toEqual([alpha.project.id]);
  expect((betaDashboard.projects as JsonRecord[]).map(project => project.id)).toEqual([beta.project.id]);

  await page.goto("/dashboard");
  await expect(page.getByRole("heading", {name: "Platform overview", exact: true})).toBeVisible();
  await page.getByText("Filter projects", {exact: true}).click();
  await page.getByLabel("Project lifecycle").selectOption("active");
  await expect(
    page.getByRole("region", {name: "Portfolio metrics"})
      .locator(".management-metric")
      .filter({hasText: "Projects in view"})
      .locator("strong"),
  ).toHaveText(String(after.total_projects));
  const projectFilter = page.getByRole("combobox", {name: "Project", exact: true});
  await projectFilter.selectOption({label: "Portfolio journey Beta"});
  await expect(projectFilter).toHaveValue(beta.project.id);
  await expect(
    page.getByRole("region", {name: "Portfolio metrics"})
      .locator(".management-metric")
      .filter({hasText: "Projects in view"})
      .locator("strong"),
  ).toHaveText("1");

  await page.goto("/management-assistant");
  await page.getByRole("radio", {name: /Selected projects/}).check();
  await page.getByRole("checkbox", {name: /Portfolio journey Alpha/}).check();
  await page.getByRole("checkbox", {name: /Portfolio journey Beta/}).check();
  await page.getByLabel("Your question", {exact: true}).fill(
    "Which active projects need my attention, and why?",
  );
  await page.getByRole("button", {name: "Ask AI", exact: true}).click();

  const answer = page.locator(".management-answer");
  await expect(answer).toContainText("succeeded", {timeout: 30_000});
  await expect(answer).toContainText("Deterministic summary of recorded project metrics");
  await expect(answer).toContainText("Portfolio journey Alpha");
  await expect(answer).toContainText("Portfolio journey Beta");
  await expect(
    answer.getByRole("link", {name: /Portfolio journey Alpha.*Recorded portfolio summary/}).first(),
  ).toBeVisible();

  await page.getByLabel("Your question", {exact: true}).fill("Why is the first one at risk?");
  await page.getByRole("button", {name: "Ask AI", exact: true}).click();
  await expect(answer).toContainText("Projects examined: Portfolio journey Alpha", {timeout: 30_000});

  await page.reload();
  await expect(page.getByRole("navigation", {name: "Messages in this conversation"})).toContainText(
    "Which active projects need my attention, and why?",
  );
  await expect(page.getByRole("navigation", {name: "Messages in this conversation"})).toContainText(
    "Why is the first one at risk?",
  );

  await page.getByLabel("Your question", {exact: true}).fill(
    "Compare delivery risks and pending scope decisions across the selected projects.",
  );
  await page.getByRole("button", {name: "Ask AI", exact: true}).click();
  await expect(answer.getByRole("table")).toContainText("Portfolio journey Alpha", {timeout: 30_000});
  await expect(answer.getByRole("table")).toContainText("Portfolio journey Beta");

  await page.getByRole("radio", {name: /One project/}).check();
  await page.locator(".management-single-project select").selectOption(alpha.project.id);
  await page.getByLabel("Your question", {exact: true}).fill("Give me the recorded status.");
  await page.getByRole("button", {name: "Ask AI", exact: true}).click();
  await expect(answer).toContainText("Projects examined: Portfolio journey Alpha", {timeout: 30_000});
  await expect(answer).toContainText("1 of 1 projects examined in detail");

  await page.getByRole("button", {name: "New conversation", exact: true}).click();
  await expect(page.getByRole("heading", {name: "No investigations yet", exact: true})).toBeVisible();
  await expect(page.getByRole("navigation", {name: "Messages in this conversation"})).toHaveCount(0);

  await page.setViewportSize({width: 390, height: 844});
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test("latest portfolio investigation appears below the composer with sanitized provider failure", async ({page}) => {
  await signIn(page);
  const projectId = "00000000-0000-4000-8000-000000000001";
  const operationId = "00000000-0000-4000-8000-000000000002";
  const conversationId = "00000000-0000-4000-8000-000000000003";
  await page.route("**/api/v1/management-assistant/projects**", route =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        items: [{id: projectId, name: "ShopFlow", status: "active", external_ai_consent: true}],
        max_projects_per_query: 20,
        total: 1,
        consented_total: 1,
      }),
    }),
  );
  await page.route("**/api/v1/management-assistant/conversations", route =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify([{
        id: conversationId,
        title: "How many active projects do we have?",
        scope: "all",
        project_ids: [projectId],
        project_count: 1,
        created_at: "2026-01-01T12:00:00Z",
        updated_at: "2026-01-01T12:00:00Z",
        turn_count: 1,
      }]),
    }),
  );
  await page.route(`**/api/v1/management-assistant/conversations/${conversationId}`, route =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        conversation: {
          id: conversationId,
          title: "How many active projects do we have?",
          scope: "all",
          project_ids: [projectId],
          project_count: 1,
          created_at: "2026-01-01T12:00:00Z",
          updated_at: "2026-01-01T12:00:00Z",
          turn_count: 1,
        },
        messages: [{
          id: operationId,
          conversation_id: conversationId,
          question: "How many active projects do we have?",
          scope: "all",
          status: "failed",
          error: "Portfolio assistant provider is unavailable",
          created_at: "2026-01-01T12:00:00Z",
          result: {
            scope: "all",
            projects_examined: [{id: projectId, name: "ShopFlow"}],
            failure: {
              category: "configuration_failed",
              retryable: false,
              message: "AI provider returned HTTP 400; check plan, quota and configuration",
            },
          },
        }],
      }),
    }),
  );
  await page.route(`**/api/v1/management-assistant/investigations/${operationId}/inspector`, route =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        operation_id: operationId,
        status: "failed",
        provider: "gemini",
        model: "gemini-2.5-flash",
        provider_attempts: [],
        failure_category: "configuration_failed",
      }),
    }),
  );

  await page.goto("/management-assistant");
  await expect(page.getByRole("heading", {name: "Investigation", exact: true})).toBeVisible();
  await expect(page.getByRole("alert").filter({hasText: "HTTP 400"})).toBeVisible();
  const contentOrder = await page.evaluate(() => {
    const composer = document.querySelector(".management-question-panel");
    const answer = document.querySelector('[aria-labelledby="management-answer-heading"]');
    return Boolean(
      composer &&
      answer &&
      document.querySelector('[aria-label="Messages in this conversation"]') &&
      (composer.compareDocumentPosition(answer) & Node.DOCUMENT_POSITION_FOLLOWING)
    );
  });
  expect(contentOrder).toBe(true);
});

test("new portfolio answer scrolls into view while remaining after the question panel", async ({page}) => {
  await signIn(page);
  const projectId = "00000000-0000-4000-8000-000000000011";
  const operationId = "00000000-0000-4000-8000-000000000012";
  const conversationId = "00000000-0000-4000-8000-000000000013";
  await page.route("**/api/v1/management-assistant/projects**", route =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        items: [{id: projectId, name: "ShopFlow", status: "active", external_ai_consent: true}],
        max_projects_per_query: 20,
        total: 1,
        consented_total: 1,
      }),
    }),
  );
  let conversationCreated = false;
  const conversation = {
    id: conversationId,
    title: "How many active projects do we have?",
    scope: "all",
    project_ids: [projectId],
    project_count: 1,
    created_at: "2026-01-01T12:00:00Z",
    updated_at: "2026-01-01T12:00:00Z",
    turn_count: 1,
  };
  await page.route("**/api/v1/management-assistant/conversations", route =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify(conversationCreated ? [conversation] : []),
    }),
  );
  await page.route(`**/api/v1/management-assistant/conversations/${conversationId}`, route =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        conversation,
        messages: [{
          id: operationId,
          conversation_id: conversationId,
          question: "How many active projects do we have?",
          scope: "all",
          status: "succeeded",
          error: null,
          created_at: "2026-01-01T12:00:00Z",
          result: {
            scope: "all",
            coverage: {total_projects: 1, projects_examined: 1, complete: true, omitted_project_count: 0},
            provider: "deterministic",
            answer: {
              executive_summary: {
                text: "One active project is recorded.",
                citations: [{
                  project_id: "portfolio",
                  project_name: "Authorized portfolio",
                  title: "Live portfolio status counts",
                  quote: "Recorded active projects: 1; total authorized projects: 1.",
                  href: "/dashboard",
                  source_kind: "aggregate",
                }],
              },
              findings: [],
              uncertainties: [],
              recommended_actions: [],
              follow_up_questions: [],
            },
          },
        }],
      }),
    }),
  );
  await page.route("**/api/v1/management-assistant/investigations", route => {
    if (route.request().method() === "POST") {
      conversationCreated = true;
      return route.fulfill({
        contentType: "application/json",
        body: JSON.stringify({
          id: operationId,
          conversation_id: conversationId,
          kind: "management_assistant",
          status: "queued",
          result: null,
          error: null,
          attempts: 0,
          created_at: "2026-01-01T12:00:00Z",
        }),
      });
    }
    return route.continue();
  });
  await page.route(`**/api/v1/management-assistant/investigations/${operationId}`, route =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        id: operationId,
        conversation_id: conversationId,
        kind: "management_assistant",
        status: "succeeded",
        error: null,
        attempts: 1,
        created_at: "2026-01-01T12:00:00Z",
        result: {
          scope: "all",
          coverage: {total_projects: 1, projects_examined: 1, complete: true, omitted_project_count: 0},
          provider: "deterministic",
          projects_examined: [{id: projectId, name: "ShopFlow"}],
          answer: {
            executive_summary: {
              text: "One active project is recorded.",
              citations: [{
                project_id: projectId,
                project_name: "ShopFlow",
                title: "Recorded portfolio summary",
                quote: "status active",
                href: `/projects/${projectId}`,
              }],
            },
            findings: [],
            uncertainties: [],
            recommended_actions: [],
            follow_up_questions: [],
          },
        },
      }),
    }),
  );
  await page.route(`**/api/v1/management-assistant/investigations/${operationId}/inspector`, route =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        operation_id: operationId,
        status: "succeeded",
        provider: "gemini",
        model: "gemini-2.5-flash",
        provider_attempts: [],
      }),
    }),
  );

  await page.goto("/management-assistant");
  await page.getByLabel("Your question").fill("How many active projects do we have?");
  await page.getByRole("button", {name: "Ask AI", exact: true}).click();
  const answer = page.locator('[aria-labelledby="management-answer-heading"]');
  await expect(answer).toContainText("One active project is recorded.");
  await expect.poll(async () => answer.evaluate(element => element.getBoundingClientRect().top)).toBeLessThan(200);
});

test("portfolio fallback clearly distinguishes recorded metrics from AI interpretation", async ({page}) => {
  await signIn(page);
  const projectId = "00000000-0000-4000-8000-000000000021";
  const operationId = "00000000-0000-4000-8000-000000000022";
  const conversationId = "00000000-0000-4000-8000-000000000023";
  await page.route("**/api/v1/management-assistant/projects**", route =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        items: [{id: projectId, name: "ShopFlow", status: "active", external_ai_consent: true}],
        max_projects_per_query: 20,
        total: 1,
        consented_total: 1,
      }),
    }),
  );
  const historyItem = {
    id: operationId,
    conversation_id: conversationId,
    question: "Across all authorized projects, what should I be concerned about today?",
    scope: "all",
    status: "succeeded",
    error: null,
    created_at: "2026-01-01T12:00:00Z",
    result: {
      scope: "all",
      citation_validation: "passed_exact_quote_and_project_scope_fallback",
      coverage: {total_projects: 1, projects_examined: 1, complete: true, omitted_project_count: 0},
      message: "The AI narrative could not be verified against its project sources. This answer uses recorded project metrics only.",
      projects_examined: [{id: projectId, name: "ShopFlow"}],
      answer: {
        executive_summary: {
          text: "Recorded project metrics are summarized below.",
          citations: [{
            project_id: projectId,
            project_name: "ShopFlow",
            title: "Recorded portfolio summary",
            quote: "status active; open risks 0; overdue planned tasks 1",
            href: `/projects/${projectId}`,
          }],
        },
        findings: [{
          text: "ShopFlow: status active; 0 open risks; 1 overdue planned task; 0 pending change decisions.",
          citations: [{
            project_id: projectId,
            project_name: "ShopFlow",
            title: "Recorded portfolio summary",
            quote: "status active; open risks 0; overdue planned tasks 1",
            href: `/projects/${projectId}`,
          }],
        }],
        uncertainties: ["This summary does not infer project health."],
        recommended_actions: ["Review overdue planned tasks with project owners and check recorded blockers where available."],
        follow_up_questions: [],
      },
    },
  };
  const conversation = {
    id: conversationId,
    title: "Across all authorized projects, what should I be concerned about today?",
    scope: "all",
    project_ids: [projectId],
    project_count: 1,
    created_at: "2026-01-01T12:00:00Z",
    updated_at: "2026-01-01T12:00:00Z",
    turn_count: 1,
  };
  await page.route("**/api/v1/management-assistant/conversations", route =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify([conversation]),
    }),
  );
  await page.route(`**/api/v1/management-assistant/conversations/${conversationId}`, route =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({conversation, messages: [historyItem]}),
    }),
  );
  await page.route(`**/api/v1/management-assistant/investigations/${operationId}/inspector`, route =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        operation_id: operationId,
        status: "succeeded",
        provider: "gemini",
        model: "gemini-2.5-flash",
        provider_attempts: [{attempt: 1, status: 200, failure_category: "validation_failed"}],
        citation_validation: "passed_exact_quote_and_project_scope_fallback",
      }),
    }),
  );

  await page.goto("/management-assistant");
  const answer = page.locator('[aria-labelledby="management-answer-heading"]');
  await expect(answer.locator(".management-fallback-note")).toContainText("recorded project metrics only");
  await expect(answer.getByText("Deterministic summary of recorded project metrics", {exact: true})).toBeVisible();
  await expect(answer.getByRole("alert")).toHaveCount(0);
  const projectCitations = answer.getByRole("link", {name: "ShopFlow · Recorded portfolio summary"});
  await expect(projectCitations).toHaveCount(2);
  await expect(projectCitations.first()).toHaveAttribute("href", `/projects/${projectId}`);
  await expect(answer).toContainText("Review overdue planned tasks with project owners and check recorded blockers where available");
});

test("critical controls: client assignment financial concurrency and contributor permissions", async ({page, browser, baseURL}) => {
  test.setTimeout(120_000);
  await signIn(page);
  const {project, base} = await createProject(page, "Critical planning controls");
  const client = await write<{id: string}>(page, "/api/v1/clients", "POST", {name: "Private acceptance client", contact_email: "", notes: "Isolated"});
  await write(page, `${base}/members`, "POST", {email: "reviewer@example.com", role: "lead"});
  const members = await read<{user_id: string; email: string}[]>(page, `${base}/members`);
  const lead = members.find(row => row.email === "reviewer@example.com")!;
  await page.goto(`/projects/${project.id}/tasks`);
  await page.getByRole("combobox", {name: "Client", exact: true}).selectOption(client.id);
  await page.getByLabel("Start date", {exact: true}).fill("2026-11-01");
  await page.getByLabel("Target date", {exact: true}).fill("2026-11-15");
  await page.locator("details").filter({hasText:"Financial assumptions"}).locator("summary").click();
  await page.getByLabel("Project budget", {exact: true}).fill("1250.25");
  await page.getByRole("button", {name: "Save project plan", exact: true}).click();
  await expect(page.getByRole("status")).toContainText("Saved to project records");
  const saved = await read<JsonRecord>(page, `${base}/plan`);
  expect(saved).toMatchObject({client_id: client.id, start_date: "2026-11-01", target_date: "2026-11-15", budget_amount: "1250.25"});
  const second = await page.context().newPage();
  await second.goto(`/projects/${project.id}/tasks`);
  await second.locator("details").filter({hasText:"Financial assumptions"}).locator("summary").click();
  await expect(second.getByLabel("Project budget", {exact: true})).toHaveValue("1250.25");
  await page.locator("details").filter({hasText:"Financial assumptions"}).locator("summary").click();
  await page.getByLabel("Project budget", {exact: true}).fill("1400.50");
  await page.getByRole("button", {name: "Save project plan", exact: true}).click();
  await expect.poll(async () => (await read<JsonRecord>(page, `${base}/plan`)).budget_amount).toBe("1400.50");
  await second.getByLabel("Project budget", {exact: true}).fill("900.00");
  await second.getByRole("button", {name: "Save project plan", exact: true}).click();
  await expect(second.locator("main").getByRole("alert")).toContainText("Project plan changed");
  expect((await read<JsonRecord>(page, `${base}/plan`)).budget_amount).toBe("1400.50");
  await second.close();
  await page.getByRole("button", {name: "Create task", exact: true}).click();
  await page.getByLabel("Task title", {exact: true}).fill("Assigned acceptance task");
  await page.getByRole("textbox", {name: "Description", exact: true}).fill("Persist assignment and acceptance criteria");
  await page.getByRole("combobox", {name: "Assignee", exact: true}).selectOption(lead.user_id);
  await page.getByRole("combobox", {name: "Status", exact: true}).selectOption("in_review");
  await page.getByLabel("Estimated duration (days)", {exact: true}).fill("4");
  await page.getByLabel("Due date", {exact: true}).fill("2026-11-10");
  await page.getByLabel("Acceptance criteria", {exact: true}).fill("Approval remains a separate decision");
  await page.getByRole("button", {name: "Save task", exact: true}).click();
  await expect(page.getByRole("heading", {name: "Assigned acceptance task"})).toBeVisible();
  const tasks = await read<JsonRecord[]>(page, `${base}/tasks`);
  expect(tasks[0]).toMatchObject({assigned_to: lead.user_id, status: "in_review", estimated_days: 4, due_date: "2026-11-10", acceptance_criteria: "Approval remains a separate decision"});
  const context = await browser.newContext({baseURL});
  try {
    const other = await context.newPage();
    await other.goto("/login");
    await other.getByLabel("Email address").fill("reviewer@example.com");
    await other.getByLabel("Password", {exact: true}).fill("smoke-only-password");
    await other.getByRole("button", {name: "Sign in", exact: true}).click();
    await expect(other.getByRole("heading", {name: "Projects", exact: true})).toBeVisible();
    await other.goto(`/projects/${project.id}/tasks`);
    await expect(other.getByRole("combobox", {name: "Client", exact: true})).toBeDisabled();
    const session = await read<{csrf_token: string}>(other, "/api/v1/auth/me");
    const current = await read<JsonRecord>(other, `${base}/plan`);
    const {project_id: _projectId, ...input} = current;
    void _projectId;
    const forbidden = await other.request.put(`${base}/plan`, {data: {...input, client_id: null}, headers: {"x-csrf-token": session.csrf_token, origin: baseURL!}});
    expect(forbidden.status(), "A lead cannot remove the admin-owned client association").toBe(403);
    expect((await read<JsonRecord>(page, `${base}/plan`)).client_id).toBe(client.id);
    const adminSession = await read<{csrf_token: string}>(page, "/api/v1/auth/me");
    expect((await page.request.patch(`${base}/members/${lead.user_id}`, {data: {role: "reviewer"}, headers: {"x-csrf-token": adminSession.csrf_token, origin: baseURL!}})).status()).toBe(204);
    await other.locator("details").filter({hasText:"Financial assumptions"}).locator("summary").click();
    await other.getByLabel("Project budget", {exact: true}).fill("1.00");
    const staleSave = other.waitForResponse(response => response.url().endsWith(`${base}/plan`) && response.request().method() === "PUT");
    await other.getByRole("button", {name: "Save project plan", exact: true}).click();
    expect((await staleSave).status()).toBe(403);
    expect((await read<JsonRecord>(page, `${base}/plan`)).budget_amount).toBe("1400.50");
    await other.reload();
    await expect(other.getByRole("button", {name: "Create task", exact: true})).toHaveCount(0);
    const denied = await other.request.post(`${base}/tasks`, {data: {title: "Forbidden task", estimated_days: 1}, headers: {"x-csrf-token": session.csrf_token, origin: baseURL!, "Idempotency-Key": crypto.randomUUID()}});
    expect(denied.status()).toBe(403);
    expect(await read<JsonRecord[]>(page, `${base}/tasks`)).toEqual(tasks);
  } finally { await context.close(); }
  await page.reload();
  await page.locator("details").filter({hasText:"Financial assumptions"}).locator("summary").click();
  await page.getByRole("combobox", {name: "Client", exact: true}).selectOption("");
  await page.getByRole("button", {name: "Save project plan", exact: true}).click();
  await expect.poll(async () => (await read<JsonRecord>(page, `${base}/plan`)).client_id).toBeNull();
});

test("critical controls: exact citations pagination and baseline selection preserve approved scope", async ({page}) => {
  test.setTimeout(120_000);
  await signIn(page);
  const {project, base, baseline, requirementVersionId} = await createProject(page, "Critical citation controls");
  const originalBaseline = (await read<JsonRecord[]>(page, `${base}/baselines`))[0];
  const lines = Array.from({length: 27}, (_, i) => `Obligation ${i + 1}: preserve exact source evidence.\n`);
  const source = await write<Source>(page, `${base}/documents/manual`, "POST", {title: "Long acceptance source", text: lines.join("")});
  await expect.poll(async () => (await read<{total: number}>(page, `${base}/versions/${source.version_id}/spans`)).total).toBe(27);
  await page.goto(`/projects/${project.id}/requirements`);
  await page.getByRole("button", {name: "Create draft", exact: true}).click();
  await page.getByRole("textbox", {name: "Title", exact: true}).fill("Nonfunctional evidence retention");
  await page.getByRole("textbox", {name: "Requirement", exact: true}).fill("Retain evidence exactly as supplied.");
  await page.getByRole("combobox", {name: "Requirement type", exact: true}).selectOption("non_functional");
  await page.getByLabel("Acceptance criteria", {exact: true}).fill("Original quote remains byte-exact");
  await page.getByRole("combobox", {name: "Document version", exact: true}).selectOption(source.version_id);
  await page.getByRole("button", {name: "Next passages", exact: true}).click();
  const passagePicker = page.getByRole("combobox", {name: "Source passage", exact: true});
  await passagePicker.selectOption({index: 1});
  const selectedSpanId = await passagePicker.inputValue();
  await expect(page.getByRole("textbox", {name: "Exact quote", exact: true})).toHaveValue(lines[25]);
  await page.getByRole("button", {name: "Previous passages", exact: true}).click();
  await expect(page.getByRole("textbox", {name: "Exact quote", exact: true})).toHaveValue(lines[25]);
  await page.getByRole("textbox", {name: "Exact quote", exact: true}).fill("This quote is absent from the original.");
  await page.getByRole("button", {name: "Save draft", exact: true}).click();
  await expect(page.locator("main").getByRole("alert")).toContainText("Source quote must align");
  expect((await read<{total: number}>(page, `${base}/requirements`)).total).toBe(1);
  await page.getByRole("textbox", {name: "Exact quote", exact: true}).fill(lines[25]);
  await page.getByRole("button", {name: "Save draft", exact: true}).click();
  await expect(page.getByText(/v1 · Nonfunctional evidence retention · draft/)).toBeVisible();
  const requirement = (await read<{items: (Requirement & {versions: (JsonRecord & {id: string})[]})[]}>(page, `${base}/requirements`)).items.find(row => row.versions[0].title === "Nonfunctional evidence retention")!;
  expect(requirement.versions[0]).toMatchObject({
    kind: "non_functional",
    source_quote: lines[25],
    source_version_id: source.version_id,
    source_span_id: selectedSpanId,
  });
  await page.getByRole("button", {name: "Approve", exact: true}).click();
  const selection = page.getByLabel("Include this revision in the next approved scope version");
  await selection.nth(0).check();
  await selection.nth(1).check();
  await selection.nth(0).uncheck();
  const selectedVersion = await selection.nth(1).evaluate(input => input.closest("details")?.querySelector("summary")?.textContent);
  expect(selectedVersion).toBeTruthy();
  await page.getByRole("button", {name: "Publish approved scope", exact: true}).click();
  await expect(page.getByText("Approved scope published.", {exact: true})).toBeVisible();
  const baselines = await read<{id: string; items: {requirement_version_id: string}[]}[]>(page, `${base}/baselines`);
  expect(baselines).toHaveLength(2);
  expect(baselines.find(row => row.id !== baseline.id)?.items.map(row => row.requirement_version_id)).toEqual([selectedVersion!.includes("Nonfunctional") ? requirement.versions[0].id : requirementVersionId]);
  expect(baselines.find(row => row.id === baseline.id)).toEqual(originalBaseline);
  await page.getByText("Specialist tool: requirement quality checks", { exact: true }).click();
  const checks = page.getByLabel("Select for quality analysis", {exact: true});
  await checks.nth(0).check();
  await checks.nth(1).check();
  await page.getByRole("button", {name: "Clear selection", exact: true}).click();
  await expect(checks.nth(0)).not.toBeChecked();
  await expect(checks.nth(1)).not.toBeChecked();
  await checks.nth(0).check();
  await page.getByRole("button", {name: "Analyze 1 selected", exact: true}).click();
  await expect.poll(async () => (await read<{requirements_count: number; status: string}[]>(page, `${base}/requirement-quality`))[0]?.status).toBe("succeeded");
  expect((await read<{requirements_count: number}[]>(page, `${base}/requirement-quality`))[0].requirements_count).toBe(1);
});

test("critical controls: delayed passage responses stay scoped to the current source and page", async ({page}) => {
  test.setTimeout(120_000);
  await signIn(page);
  const {project, base} = await createProject(page, "Delayed citation controls", false);
  const firstText = Array.from({length: 27}, (_, i) => `Obligation ${i + 1}: preserve the first source.\n`).join("");
  const replacementText = Array.from({length: 27}, (_, i) => `Replacement obligation ${i + 1}: preserve the new source.\n`).join("");
  const firstSource = await write<Source>(page, `${base}/documents/manual`, "POST", {
    title: "First delayed source",
    text: firstText,
  });
  const replacementSource = await write<Source>(page, `${base}/documents/manual`, "POST", {
    title: "Replacement delayed source",
    text: replacementText,
  });
  await expect.poll(async () => (await read<{total: number}>(page, `${base}/versions/${firstSource.version_id}/spans`)).total).toBe(27);
  await expect.poll(async () => (await read<{total: number}>(page, `${base}/versions/${replacementSource.version_id}/spans`)).total).toBe(27);

  const makeGate = () => {
    let markStarted!: () => void;
    let release!: () => void;
    const started = new Promise<void>(resolve => { markStarted = resolve; });
    const held = new Promise<void>(resolve => { release = resolve; });
    return {started, held, markStarted, release};
  };
  const gates = new Map([
    [`${firstSource.version_id}:2`, makeGate()],
    [`${replacementSource.version_id}:1`, makeGate()],
    [`${replacementSource.version_id}:2`, makeGate()],
  ]);
  await page.route("**/api/v1/projects/**/versions/**/spans**", async route => {
    const requestUrl = new URL(route.request().url());
    const versionId = requestUrl.pathname.split("/").at(-2);
    const requestPage = requestUrl.searchParams.get("page");
    const gate = requestPage && versionId
      ? gates.get(`${versionId}:${requestPage}`)
      : undefined;
    if (gate) {
      gate.markStarted();
      await gate.held;
    }
    await route.continue();
  });

  await page.goto(`/projects/${project.id}/requirements`);
  await page.getByRole("button", {name: "Create draft", exact: true}).click();
  const versionPicker = page.getByRole("combobox", {name: "Document version", exact: true});
  const passagePicker = page.getByRole("combobox", {name: "Source passage", exact: true});
  await versionPicker.selectOption(firstSource.version_id);
  await expect(passagePicker.getByRole("option", {name: /Obligation 1: preserve the first source/})).toHaveCount(1);

  await page.getByRole("button", {name: "Next passages", exact: true}).click();
  await gates.get(`${firstSource.version_id}:2`)!.started;
  await expect(page.getByText("Loading passages for page 2…", {exact: true})).toBeVisible();
  await expect(passagePicker).toBeDisabled();
  await expect(passagePicker.locator("option")).toHaveCount(1);

  await versionPicker.selectOption(replacementSource.version_id);
  await gates.get(`${replacementSource.version_id}:1`)!.started;
  await expect(passagePicker).toHaveValue("");
  await expect(page.getByText("Loading passages for page 1…", {exact: true})).toBeVisible();
  await expect(passagePicker).toBeDisabled();
  await expect(passagePicker.locator("option")).toHaveCount(1);
  gates.get(`${replacementSource.version_id}:1`)!.release();
  await expect(passagePicker.getByRole("option", {name: /Replacement obligation 1: preserve the new source/})).toHaveCount(1);
  await expect(passagePicker).toBeEnabled();
  gates.get(`${firstSource.version_id}:2`)!.release();
  await expect(passagePicker.getByRole("option", {name: /Replacement obligation 1: preserve the new source/})).toHaveCount(1);

  await page.getByRole("button", {name: "Next passages", exact: true}).click();
  await gates.get(`${replacementSource.version_id}:2`)!.started;
  await expect(page.getByText("Loading passages for page 2…", {exact: true})).toBeVisible();
  await expect(passagePicker).toBeDisabled();
  await expect(passagePicker.locator("option")).toHaveCount(1);

  await page.getByRole("button", {name: "Previous passages", exact: true}).click();
  await expect(passagePicker).toBeEnabled();
  await expect(passagePicker.getByRole("option", {name: /Replacement obligation 1: preserve the new source/})).toHaveCount(1);
  gates.get(`${replacementSource.version_id}:2`)!.release();
  await expect(page.getByRole("button", {name: "Previous passages", exact: true})).toBeDisabled();
  await expect(passagePicker.getByRole("option", {name: /Replacement obligation 1: preserve the new source/})).toHaveCount(1);
  await expect(passagePicker.getByRole("option", {name: /Replacement obligation 26: preserve the new source/})).toHaveCount(0);
});

test("continuation: running evaluation cancels without publishing comparison results", async ({page}) => {
  test.setTimeout(120_000);
  const fault = providerFault("evaluation", "pause");
  await signIn(page);
  const {project, base} = await createProject(page, "Control acceptance evaluation cancellation");
  try {
    await page.goto(`/projects/${project.id}/analysis`);
    await page.getByText("Specialist tools", { exact: true }).click();
    await page.getByRole("button", {name: "Advanced: AI Evaluation Lab", exact: true}).click();
    await page.getByLabel("Evaluation dataset").selectOption("clinic-v1");
    await page.getByLabel(/I authorize sending the selected versioned synthetic evaluation fixture/).check();
    await injectProviderFault(fault, "evaluation");
    await page.getByRole("button", {name: "Run retrieval comparison", exact: true}).click();
    await expect.poll(async () => (await read<{status: string}[]>(page, `${base}/operations?kind=evaluation`))[0]?.status).toBe("running");
    await page.getByRole("button", {name: "Cancel experiment", exact: true}).click();
    await expect.poll(async () => (await read<{status: string}[]>(page, `${base}/operations?kind=evaluation`))[0]?.status).toBe("cancelled");
    await retireProviderFault(fault);
    await page.reload();
    await page.getByText("Specialist tools", { exact: true }).click();
    await page.getByRole("button", {name: "Advanced: AI Evaluation Lab", exact: true}).click();
    await expect(page.getByRole("heading", {name: /Experiment · Cancelled/i})).toBeVisible();
    const operations = await read<{status: string; result: JsonRecord | null}[]>(page, `${base}/operations?kind=evaluation`);
    expect(operations).toHaveLength(1);
    expect(operations[0].status).toBe("cancelled");
    expect(operations[0].result?.classification_quality).toBeFalsy();
  } finally { await retireProviderFault(fault); }
});

test("continuation: parsing retry preserves invalid originals and simulations never modify tasks", async ({page}) => {
  test.setTimeout(120_000);
  await signIn(page);
  const {project, base} = await createProject(page, "Control acceptance parsing and simulation");
  await page.goto(`/projects/${project.id}/documents`);
  await page.getByLabel("Document title", {exact: true}).fill("Malformed PDF source");
  const bytes = Buffer.from("%PDF-1.7\ninvalid object\n%%EOF");
  await page.getByLabel("Source file").setInputFiles({name: "invalid.pdf", mimeType: "application/pdf", buffer: bytes});
  await page.getByRole("button", {name: "Upload source", exact: true}).click();
  await page.getByRole("link", {name: "Malformed PDF source", exact: true}).click();
  await expect(page.getByRole("button", {name: "Retry parsing", exact: true})).toBeVisible({timeout: 20_000});
  const version = await page.getByRole("combobox", {name: "Version", exact: true}).inputValue();
  const initial = await read<{attempts: unknown[]}>(page, `${base}/versions/${version}/job`);
  await page.getByRole("button", {name: "Retry parsing", exact: true}).click();
  await expect.poll(async () => (await read<{attempts: unknown[]}>(page, `${base}/versions/${version}/job`)).attempts.length).toBe(initial.attempts.length + 1);
  await expect(page.getByRole("button", {name: "Retry parsing", exact: true})).toBeVisible();
  expect(await (await page.request.get((await page.getByRole("link", {name: "Download original"}).getAttribute("href"))!)).body()).toEqual(bytes);
  const task = await write<Task>(page, `${base}/tasks`, "POST", {title: "Blocked review task", estimated_days: 5, status: "blocked"});
  const original = await read<JsonRecord[]>(page, `${base}/tasks`);
  await page.goto(`/projects/${project.id}/scenarios`);
  const scenarios: Record<string, string> = {resolve_blocker: "Resolve a blocker", remove_task: "Remove a deliverable", add_capacity: "Add team capacity"};
  for (const [scenario, label] of Object.entries(scenarios)) {
    await page.getByRole("combobox", {name: "Scenario", exact: true}).selectOption(scenario);
    if (scenario !== "add_capacity") await page.getByRole("combobox", {name: "Task", exact: true}).selectOption(task.id);
    await page.getByLabel("Scenario change (days)", {exact: true}).fill("2");
    await page.getByRole("button", {name: "Run scenario", exact: true}).click();
    await expect(page.locator("article").filter({hasText: label})).toBeVisible();
  }
  await page.reload();
  await expect(page.locator("article")).toHaveCount(3);
  expect(await read<JsonRecord[]>(page, `${base}/tasks`)).toEqual(original);
});

test("continuation: provider failures retry and running AI operations cancel without saved outputs", async ({page}) => {
  test.setTimeout(150_000);
  let fault: ProviderFault | null = null;
  async function inject(kind: string, action: "fail" | "pause") {
    fault = providerFault(kind, action);
    await injectProviderFault(fault, kind);
  }
  async function releaseCurrentFault() {
    if (fault) await retireProviderFault(fault);
  }
  await signIn(page);
  const {project, base, baseline} = await createProject(page, "Control acceptance operation failures");
  try {
    await page.goto(`/projects/${project.id}/requirements`);
    await inject("quality", "fail");
    await page.getByText("Specialist tool: requirement quality checks", { exact: true }).click();
    await page.getByRole("button", {name: "Analyze Requirement Quality", exact: true}).click();
    await expect(page.getByRole("button", {name: "Retry quality analysis", exact: true})).toBeVisible({timeout: 20_000});
    await page.getByRole("button", {name: "Retry quality analysis", exact: true}).click();
    await expect(page.getByText("The requirement does not specify an observable acceptance check.", {exact: true})).toBeVisible({timeout: 20_000});
    await releaseCurrentFault();
    const quality = await read<{status: string; attempts: number}[]>(page, `${base}/operations?kind=requirement_quality`);
    expect(quality).toHaveLength(1);
    expect(quality[0]).toMatchObject({status: "succeeded", attempts: 2});
    await write(page, `${base}/artifacts`, "POST", {kind: "test", external_id: "RETRY-CHECK", title: "Checkout test", description: "USD checkout rejected", status: "failed"});
    await page.goto(`/projects/${project.id}/delivery-intelligence`);
    await inject("discovery", "fail");
    await page.getByRole("button", {name: "Discover evidence with AI", exact: true}).click();
    await expect(page.getByRole("button", {name: "Retry discovery", exact: true})).toBeVisible({timeout: 20_000});
    await page.getByRole("button", {name: "Retry discovery", exact: true}).click();
    await expect(page.getByText("Evidence search · Completed", {exact: true})).toBeVisible({timeout: 20_000});
    await releaseCurrentFault();
    const discovery = await read<{status: string; attempts: number}[]>(page, `${base}/operations?kind=evidence_discovery`);
    expect(discovery).toHaveLength(1);
    expect(discovery[0]).toMatchObject({status: "succeeded", attempts: 2});
    const source = await write<Source>(page, `${base}/documents/manual`, "POST", {title: "Cancellation scope", text: "Checkout accepts USD payments only."});
    await expect.poll(async () => (await read<Spans>(page, `${base}/versions/${source.version_id}/spans`)).items.length).toBe(1);
    await page.goto(`/projects/${project.id}/requirements`);
    await page.locator("details#collect-requirements > summary").click();
    await page.getByLabel("Source for extraction").selectOption(source.version_id);
    await inject("extraction", "pause");
    await page.getByRole("button", {name: "Extract drafts", exact: true}).click();
    await expect.poll(async () => (await read<{status: string}[]>(page, `${base}/operations?kind=extraction`))[0]?.status).toBe("running");
    await page.getByRole("button", {name: "Cancel extraction", exact: true}).click();
    await expect.poll(async () => (await read<{status: string}[]>(page, `${base}/operations?kind=extraction`))[0]?.status).toBe("cancelled");
    await releaseCurrentFault();
    await page.goto(`/projects/${project.id}/analysis`);
    await page.getByRole("combobox", {name: "Approved scope version", exact: true}).selectOption(baseline.id);
    await page.getByLabel("Change request", {exact: true}).fill("Add EUR and GBP checkout.");
    await inject("analysis", "pause");
    await page.getByRole("button", {name: "Queue change analysis", exact: true}).click();
    await expect.poll(async () => (await read<{status: string}[]>(page, `${base}/operations?kind=analysis`))[0]?.status).toBe("running");
    await page.getByRole("button", {name: "Cancel analysis", exact: true}).click();
    await expect.poll(async () => (await read<{status: string}[]>(page, `${base}/operations?kind=analysis`))[0]?.status).toBe("cancelled");
    await releaseCurrentFault();
    await page.reload();
    expect((await read<{total: number}>(page, `${base}/requirements`)).total).toBe(1);
    expect(await read<JsonRecord[]>(page, `${base}/analysis`)).toHaveLength(0);
  } finally {
    await releaseCurrentFault();
  }
});

test("continuation: evidence revisions invalidate acceptance and frozen reports stay unchanged", async ({page}) => {
  test.setTimeout(120_000);
  await signIn(page);
  const {project, base, baseline} = await createProject(page, "Control acceptance evidence revisions");
  await page.goto(`/projects/${project.id}/evidence`);
  await page.locator("details.delivery-tool-disclosure > summary").filter({hasText: "Record delivery evidence"}).click();
  await page.getByRole("combobox", {name: "Kind", exact: true}).selectOption("test");
  await page.getByLabel("External identifier", {exact: true}).fill("CHECK-REVISION");
  await page.getByLabel("Title", {exact: true}).fill("Reviewed checkout test");
  await page.getByLabel("Description", {exact: true}).fill("USD confirmation verified");
  await page.getByLabel("Status or test result", {exact: true}).fill("passed");
  await page.getByLabel("Execution time", {exact: true}).fill("2026-10-28T10:00");
  await page.getByLabel("Test environment", {exact: true}).fill("isolated Chromium");
  await page.getByRole("button", {name: "Save artifact", exact: true}).click();
  await expect(page.getByText("Saved.", {exact: true})).toBeVisible();
  const evidenceLibrary = page.locator("details.delivery-tool-disclosure").filter({hasText: "Saved evidence library"});
  if (!(await evidenceLibrary.evaluate(element => (element as HTMLDetailsElement).open))) {
    await evidenceLibrary.locator(":scope > summary").click();
  }
  const artifact = (await read<{id: string; revision: number}[]>(page, `${base}/artifacts`))[0];
  await page.getByLabel("Approved scope version").selectOption(baseline.id);
  await page.getByRole("combobox", {name: "Artifact on current page", exact: true}).selectOption(artifact.id);
  await page.getByLabel("Accept this link when saving").check();
  await page.getByRole("button", {name: "Link evidence", exact: true}).click();
  await expect(page.getByText(/Reviewed checkout test · accepted · inspected revision 1/)).toBeVisible();
  await page.getByRole("button", {name: "Generate executive report", exact: true}).click();
  const download = page.getByRole("link", {name: "Download CSV", exact: true}).first();
  await expect(download).toBeVisible({timeout: 20_000});
  const href = (await download.getAttribute("href"))!;
  const snapshot = await (await page.request.get(href)).body();
  await page.getByText("CHECK-REVISION · Reviewed checkout test · passed", {exact: true}).click();
  await page.getByRole("button", {name: "Revise", exact: true}).click();
  await page.getByLabel("Status or test result", {exact: true}).fill("failed");
  await page.getByRole("button", {name: "Cancel revision", exact: true}).click();
  expect((await read<{revision: number}[]>(page, `${base}/artifacts`))[0].revision).toBe(1);
  await page.getByRole("button", {name: "Revise", exact: true}).click();
  await page.getByLabel("Status or test result", {exact: true}).fill("failed");
  await page.getByRole("button", {name: "Save artifact", exact: true}).click();
  await expect(page.getByText(/Evidence changed — review again/)).toBeVisible();
  await page.getByRole("button", {name: "View recent history", exact: true}).click();
  await expect(page.getByText(/v1: Reviewed checkout test · passed/)).toBeVisible();
  await page.getByRole("combobox", {name: "Evidence coverage", exact: true}).selectOption("stale");
  await expect(page.getByText(/Evidence changed — review again/)).toBeVisible();
  await page.getByRole("button", {name: "Accept", exact: true}).click();
  await page.getByRole("combobox", {name: "Evidence coverage", exact: true}).selectOption("current");
  await expect(page.getByText(/Reviewed checkout test · accepted · inspected revision 2/)).toBeVisible();
  await page.getByRole("button", {name: "Reject", exact: true}).click();
  await page.getByRole("combobox", {name: "Evidence coverage", exact: true}).selectOption("missing");
  await expect(page.getByText(/Reviewed checkout test · rejected/)).toBeVisible();
  await page.reload();
  expect(await (await page.request.get(href)).body()).toEqual(snapshot);
  expect((await read<{revision: number; status: string}[]>(page, `${base}/artifacts`))[0]).toMatchObject({revision: 2, status: "failed"});
});

test("continuation: milestone edits task dependency cycles and GitHub updates enforce boundaries", async ({page}) => {
  test.setTimeout(120_000);
  await signIn(page);
  const {project, base} = await createProject(page, "Control acceptance task dependencies");
  await page.goto(`/projects/${project.id}/tasks`);
  await page.getByRole("button", {name: "Add milestone", exact: true}).click();
  await page.getByLabel("Milestone title", {exact: true}).fill("Acceptance checkpoint");
  await page.getByRole("button", {name: "Save milestone", exact: true}).click();
  await page.getByRole("button", {name: "Edit milestone", exact: true}).click();
  await page.getByRole("combobox", {name: "Milestone status", exact: true}).selectOption("completed");
  await page.getByRole("button", {name: "Save milestone", exact: true}).click();
  await expect.poll(async () => (
    await read<{status: string}[]>(page, `${base}/milestones?view=all`)
  )[0]?.status).toBe("completed");
  await expect(page.getByText("No active milestones. Add a delivery checkpoint to organize tasks.")).toBeVisible();
  await page.getByRole("navigation", {name: "Milestone lifecycle views"}).getByRole("button", {name: "Completed", exact: true}).click();
  await expect(page.locator(".source-row").filter({hasText: "Acceptance checkpoint"})).toContainText("completed");
  for (const title of ["First task", "Dependent task"]) {
    await page.getByRole("button", {name: "Create task", exact: true}).click();
    await page.getByLabel("Task title", {exact: true}).fill(title);
    await page.getByRole("combobox", {name: "Priority", exact: true}).selectOption("high");
    await page.getByRole("combobox", {name: "Milestone", exact: true}).selectOption({label: "Acceptance checkpoint"});
    if (title === "Dependent task") await page.getByRole("combobox", {name: "Depends on", exact: true}).selectOption({label: "First task"});
    await page.getByRole("button", {name: "Save task", exact: true}).click();
    await expect(page.getByRole("heading", {name: title, exact: true})).toBeVisible();
  }
  await page.locator(".source-row").filter({has: page.getByRole("heading", {name: "First task", exact: true})}).getByRole("button", {name: "Edit task"}).click();
  await page.getByRole("combobox", {name: "Depends on", exact: true}).selectOption({label: "Dependent task"});
  await page.getByRole("button", {name: "Save task", exact: true}).click();
  await expect(page.locator('main [role="alert"]')).toContainText(/cycl/i);
  await page.getByRole("button", {name: "Cancel", exact: true}).click();
  await page.reload();
  const tasks = await read<{id: string; title: string; depends_on_id: string | null}[]>(page, `${base}/tasks`);
  const first = tasks.find(row => row.title === "First task")!;
  expect(first.depends_on_id).toBeNull();
  expect(tasks.find(row => row.title === "Dependent task")!.depends_on_id).toBe(first.id);
  await page.goto(`/projects/${project.id}/github`);
  await page.getByLabel("Owner", {exact: true}).fill("synthetic");
  await page.getByLabel("Repository", {exact: true}).fill("first");
  await page.getByLabel("Personal access token", {exact: true}).fill("synthetic-original-token");
  await page.getByRole("button", {name: "Save connection", exact: true}).click();
  await expect(page.getByLabel("Personal access token", {exact: true})).toHaveValue("");
  await page.getByLabel("Repository", {exact: true}).fill("updated");
  await page.getByLabel("Personal access token", {exact: true}).fill("synthetic-replacement-token");
  await page.getByRole("button", {name: "Update connection", exact: true}).click();
  await expect(page.getByLabel("Personal access token", {exact: true})).toHaveValue("");
  await page.reload();
  await expect(page.getByLabel("Repository", {exact: true})).toHaveValue("updated");
  await page.getByLabel("Personal access token", {exact: true}).fill("synthetic-original-token");
  await page.getByRole("button", {name: "Sync evidence", exact: true}).click();
  await expect(page.locator('main [role="alert"]')).toContainText(/token/i);
});

test("continuation: direct account creation and client edits persist without granting project access", async ({page}) => {
  await signIn(page);
  await page.goto("/admin/users");
  await page.getByRole("button", {name: "Add person", exact: true}).click();
  await page.getByLabel("Full name", {exact: true}).fill("Isolated account");
  await page.getByLabel("Email", {exact: true}).fill("control-acceptance@example.com");
  await page.getByLabel("Initial password", {exact: false}).fill("synthetic-account-password");
  await page.getByRole("button", {name: "Create account", exact: true}).click();
  await expect(page.getByRole("row").filter({hasText: "control-acceptance@example.com"})).toContainText("Active");
  await page.goto("/clients");
  await page.getByRole("button", {name: "New client", exact: true}).click();
  await page.getByLabel("Client name", {exact: true}).fill("Control client");
  await page.getByRole("button", {name: "Save client", exact: true}).click();
  await page.getByRole("button", {name: "Edit Control client", exact: true}).click();
  await page.getByLabel("Client name", {exact: true}).fill("Reviewed control client");
  await page.getByRole("button", {name: "Save client", exact: true}).click();
  await page.reload();
  await expect(page.getByRole("heading", {name: "Reviewed control client", exact: true})).toBeVisible();
  await page.getByRole("button", {name: "Sign out", exact: true}).click();
  await page.getByLabel("Email address").fill("control-acceptance@example.com");
  await page.getByLabel("Password", {exact: true}).fill("synthetic-account-password");
  await page.getByRole("button", {name: "Sign in", exact: true}).click();
  await expect(page).toHaveURL(/\/projects$/);
  expect((await read<{total: number}>(page, "/api/v1/projects")).total).toBe(0);
});

test("continuation: owner transfer membership removal and archive preserve project records", async ({page}) => {
  await signIn(page);
  const {project, base, baseline} = await createProject(page, "Control acceptance access");
  await page.goto(`/projects/${project.id}`);
  await page.getByRole("button", {name: "Members", exact: true}).click();
  await page.locator('input[name="email"]').fill("reviewer@example.com");
  await page.locator('select[name="role"]').selectOption("lead");
  await page.getByRole("button", {name: "Add member", exact: true}).click();
  const member = page.getByRole("row").filter({hasText: "reviewer@example.com"});
  await expect(member).toBeVisible();
  const members = await read<{user_id: string; email: string}[]>(page, `${base}/members`);
  const reviewerId = members.find(row => row.email === "reviewer@example.com")!.user_id;
  await page.getByRole("button", {name: "Settings", exact: true}).click();
  await page.getByRole("combobox", {name: "Active project lead", exact: true}).selectOption(reviewerId);
  await page.getByRole("button", {name: "Save project owner", exact: true}).click();
  await expect.poll(async () => (await read<JsonRecord>(page, base)).owner_id).toBe(reviewerId);
  await page.reload();
  await page.getByRole("button", {name: "Settings", exact: true}).click();
  const me = await read<{user: {id: string}}>(page, "/api/v1/auth/me");
  await page.getByRole("combobox", {name: "Active project lead", exact: true}).selectOption(me.user.id);
  await page.getByRole("button", {name: "Save project owner", exact: true}).click();
  await expect.poll(async () => (await read<JsonRecord>(page, base)).owner_id).toBe(me.user.id);
  await page.getByRole("button", {name: "Members", exact: true}).click();
  await member.getByRole("combobox").selectOption("member");
  await expect.poll(async () => (await read<{user_id: string; role: string}[]>(page, `${base}/members`)).find(row => row.user_id === reviewerId)?.role).toBe("member");
  page.once("dialog", dialog => dialog.accept());
  await member.getByRole("button", {name: "Remove", exact: true}).click();
  await expect(member).toHaveCount(0);
  await page.getByRole("button", {name: "Settings", exact: true}).click();
  await page.getByRole("combobox", {name: "Lifecycle status", exact: true}).selectOption("archived");
  await page.getByRole("button", {name: "Save changes", exact: true}).click();
  await expect.poll(async () => (await read<JsonRecord>(page, base)).status).toBe("archived");
  await page.goto(`/projects/${project.id}/requirements`);
  await expect(page.getByRole("button", {name: "Create draft", exact: true})).toHaveCount(0);
  expect((await read<{id: string}[]>(page, `${base}/baselines`))[0].id).toBe(baseline.id);
  await page.goto(`/projects/${project.id}`);
  await page.getByRole("button", {name: "Settings", exact: true}).click();
  await page.getByRole("combobox", {name: "Lifecycle status", exact: true}).selectOption("active");
  await page.getByRole("button", {name: "Save changes", exact: true}).click();
  await expect.poll(async () => (await read<JsonRecord>(page, base)).status).toBe("active");
});

test("continuation: manual decisions financial revisions and unknown values persist", async ({page}) => {
  test.setTimeout(120_000);
  await signIn(page);
  const {project, baseline, requirementVersionId} = await createProject(page, "Control acceptance finance");
  await page.goto(`/projects/${project.id}/tasks`);
  await page.locator("details").filter({hasText:"Financial assumptions"}).locator("summary").click();
  for (const [label, value] of [["Project budget", "10000"], ["Internal hourly cost", "40"], ["Billing hourly rate", "100"], ["Approved change fees", "300"]]) {
    await page.getByLabel(label, {exact: true}).fill(value);
  }
  await page.getByRole("button", {name: "Save project plan", exact: true}).click();
  await expect(page.getByRole("status")).toContainText("Saved to project records");
  await page.reload();
  await expect(page.getByLabel("Project budget", {exact: true})).toHaveValue("10000.00");
  await page.goto(`/projects/${project.id}/analysis`);
  await page.getByRole("combobox", {name: "Approved scope for this proposal", exact: true}).selectOption(baseline.id);
  await page.getByLabel("Requested change", {exact: true}).fill("Add EUR checkout");
  await page.getByRole("combobox", {name: "Proposed classification", exact: true}).selectOption("CONFLICT");
  await page.getByRole("combobox", {name: "Cited approved requirement", exact: true}).selectOption(requirementVersionId);
  await page.getByLabel("Reasoning for this proposal", {exact: true}).fill("EUR conflicts with the approved USD-only condition.");
  await page.getByRole("button", {name: "Save manual proposal", exact: true}).click();
  await expect(page.getByText("Manual proposal saved for lead review.", {exact: true})).toBeVisible();
  await page.getByRole("button", {name: "Dismiss proposal", exact: true}).click();
  await expect(page.getByText("Dismissed by reviewer", {exact: true})).toBeVisible();
  await page.getByText("Delivery impact & manager assessment", {exact: true}).click();
  for (const note of ["Initial impact review", "Revised impact review"]) {
    await page.getByRole("textbox", {name: "Manager impact assessment", exact: true}).fill(note);
    await page.getByRole("button", {name: "Save assessment revision", exact: true}).click();
    await expect(page.getByRole("textbox", {name: "Manager impact assessment", exact: true})).toHaveValue(note);
    await expect(page.getByText(/Assessment history/)).toContainText(note.startsWith("Initial") ? "(1)" : "(2)");
  }
  await page.getByText("Commercial exposure", {exact: true}).click();
  await page.getByLabel("Estimated additional hours", {exact: true}).fill("8");
  await page.getByLabel("Approved change fee", {exact: true}).fill("900");
  await page.getByLabel("Calculation assumptions", {exact: true}).fill("Reviewed eight-hour estimate and approved fee.");
  await page.getByRole("button", {name: "Save commercial assessment", exact: true}).click();
  await expect(page.getByText(/Cost exposure: 320.*Billable exposure: 800.*Margin impact: 580/)).toBeVisible();
  await page.getByLabel("Estimated additional hours", {exact: true}).fill("");
  await page.getByLabel("Approved change fee", {exact: true}).fill("");
  await page.getByRole("button", {name: "Save commercial assessment", exact: true}).click();
  await expect(page.getByText("Missing inputs: estimated_hours", {exact: true})).toBeVisible();
  await page.reload();
  await expect(page.getByText("Dismissed by reviewer", {exact: true})).toBeVisible();
  await page.getByText("Delivery impact & manager assessment", {exact: true}).click();
  await page.getByText("Commercial exposure", {exact: true}).click();
  await expect(page.getByLabel("Estimated additional hours", {exact: true})).toHaveValue("");
  await expect(page.getByText("Missing inputs: estimated_hours", {exact: true})).toBeVisible();
});

test("continuation: negative requirement delivery and recovery decisions never execute work", async ({page}) => {
  test.setTimeout(120_000);
  await signIn(page);
  const {project, base} = await createProject(page, "Control acceptance negative decisions");
  await page.goto(`/projects/${project.id}/requirements`);
  await page.getByText("Specialist tool: requirement quality checks", { exact: true }).click();
  await page.getByRole("button", {name: "Analyze Requirement Quality", exact: true}).click();
  await page.getByRole("button", {name: "Request revision", exact: true}).click();
  await expect(page.getByText("medium · needs revision", {exact: true})).toBeVisible();
  await page.getByRole("button", {name: "Create revision", exact: true}).click();
  await page.getByLabel("Title", {exact: true}).fill("Rejected revision");
  await page.getByRole("button", {name: "Save draft", exact: true}).click();
  await expect(page.getByText("Draft saved for review.", {exact: true})).toBeVisible();
  await page.getByRole("button", {name: "Reject", exact: true}).click();
  await expect(page.getByText(/v2 · Rejected revision · rejected/)).toBeVisible();
  await page.reload();
  await expect(page.getByText(/v2 · Rejected revision · rejected/)).toBeVisible();
  await page.goto(`/projects/${project.id}/delivery-intelligence`);
  await page.getByRole("button", {name: "Analyze Delivery", exact: true}).click();
  await page.getByRole("button", {name: "Request more evidence", exact: true}).click();
  await expect(page.getByText("Review status: request more evidence", {exact: true})).toBeVisible();
  await page.getByRole("button", {name: "Analyze Delivery", exact: true}).click();
  await page.getByRole("button", {name: "Reject finding", exact: true}).click();
  await expect(page.getByText("Review status: rejected", {exact: true})).toBeVisible();
  await page.goto(`/projects/${project.id}/risks`);
  await page.getByRole("button", {name: "Refresh risks", exact: true}).click();
  await expect(page.getByRole("heading", {name: "Approved requirement has no accepted delivery evidence"})).toBeVisible();
  await page.goto(`/projects/${project.id}/recovery`);
  await page.getByRole("button", {name: "Draft recovery plan", exact: true}).click();
  await page.getByRole("button", {name: "Reject", exact: true}).click();
  await expect(page.getByText("rejected", {exact: true})).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", {name: "Execute approved task", exact: true})).toHaveCount(0);
  expect(await read<JsonRecord[]>(page, `${base}/tasks`)).toHaveLength(0);
  expect((await read<JsonRecord[]>(page, `${base}/recovery`))[0].status).toBe("rejected");
});

test("CSV partial import validates rows and bulk evidence decisions persist", async ({page}) => {
  test.setTimeout(120_000);
  await signIn(page);
  const {project, base, baseline} = await createProject(page, "Orchard import controls");
  await page.goto(`/projects/${project.id}/evidence`);
  await page.getByLabel("Approved scope version").selectOption(baseline.id);
  await page.getByText("Import delivery evidence (optional)", {exact: true}).click();
  const template = page.getByRole("link", {name: "Download task CSV template", exact: true});
  const response = await page.request.get((await template.getAttribute("href"))!);
  expect(response.ok()).toBeTruthy();
  expect(await response.text()).toContain("external_id");
  await page.getByText("Map custom CSV headers", {exact: true}).click();
  await page.getByLabel("CSV header for external_id", {exact: true}).fill("reference");
  const csv = "reference,title,description,status,requirement_id\nORCHARD-CSV-1,Imported checkout,USD checkout complete,done,REQ-001\n,Invalid task,Missing reference,done,REQ-001\n";
  await page.getByLabel("CSV file", {exact: true}).setInputFiles({name: "orchard.csv", mimeType: "text/csv", buffer: Buffer.from(csv)});
  await page.getByRole("button", {name: "Preview CSV", exact: true}).click();
  await expect(page.getByText("1 valid rows; 1 rejected rows.", {exact: true})).toBeVisible();
  expect(await read<JsonRecord[]>(page, `${base}/artifacts`)).toHaveLength(0);
  await page.getByRole("button", {name: "Confirm import", exact: true}).click();
  await expect(page.locator('#imports [role="alert"]')).toBeVisible();
  expect(await read<JsonRecord[]>(page, `${base}/artifacts`)).toHaveLength(0);
  await page.getByLabel("Import valid rows even if some rows are rejected").check();
  await page.getByRole("button", {name: "Confirm import", exact: true}).click();
  await expect(page.getByText(/Accepted: 1; rejected: 1; changed: 1; unchanged: 0/)).toBeVisible({timeout: 20_000});
  await page.reload();
  await page.getByLabel("Approved scope version").selectOption(baseline.id);
  await expect(page.getByText(/Imported checkout · proposed · inspected revision 1/)).toBeVisible();
  await page.getByLabel("Select for bulk review", {exact: true}).check();
  await page.getByRole("button", {name: "Accept selected links", exact: true}).click();
  await expect(page.getByText(/Imported checkout · accepted · inspected revision 1/)).toBeVisible();
  await page.getByRole("combobox", {name: "Evidence coverage", exact: true}).selectOption("current");
  await expect(page.getByText(/Imported checkout · accepted · inspected revision 1/)).toBeVisible();
  await page.getByLabel("Select for bulk review", {exact: true}).check();
  await page.getByRole("button", {name: "Reject selected links", exact: true}).click();
  await page.getByRole("combobox", {name: "Evidence coverage", exact: true}).selectOption("missing");
  await expect(page.getByText(/Imported checkout · rejected · inspected revision 1/)).toBeVisible();
  await page.reload();
  await page.getByLabel("Approved scope version").selectOption(baseline.id);
  await expect(page.getByText(/Imported checkout · rejected · inspected revision 1/)).toBeVisible();
  expect(await read<JsonRecord[]>(page, `${base}/artifacts`)).toHaveLength(1);
});

test("source versions preserve originals and risk decisions persist through every review state", async ({page}) => {
  test.setTimeout(120_000);
  await signIn(page);
  const {project, base} = await createProject(page, "Orchard version and review controls");
  await page.goto(`/projects/${project.id}/documents`);
  await page.locator(".source-list a").first().click();
  const originalVersion = await page.getByRole("combobox", {name: "Version", exact: true}).inputValue();
  const originalUrl = (await page.getByRole("link", {name: "Download original"}).getAttribute("href"))!;
  const originalBytes = await (await page.request.get(originalUrl)).body();
  await page.getByRole("button", {name: "Exact text", exact: true}).click();
  await expect(page.getByRole("button", {name: "Exact text", exact: true})).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", {name: "Reading layout", exact: true}).click();
  await page.getByRole("button", {name: "Add a new version", exact: true}).click();
  await page.getByRole("button", {name: "Close version upload", exact: true}).click();
  await expect(page.getByLabel("Document title", {exact: true})).toHaveCount(0);
  await page.getByRole("button", {name: "Add a new version", exact: true}).click();
  await page.getByLabel("Enter manual text instead").check();
  await page.getByLabel("Manually authored text").fill("Checkout accepts USD and EUR in the revised source.");
  await page.getByRole("button", {name: "Save manual source", exact: true}).click();
  await expect(page.getByText("Checkout accepts USD and EUR in the revised source.", {exact: true})).toBeVisible({timeout: 20_000});
  await page.reload();
  await page.getByRole("combobox", {name: "Version", exact: true}).selectOption(originalVersion);
  await expect(page.getByText("Checkout accepts USD payments only and shows a clear confirmation.", {exact: true})).toBeVisible();
  expect(await (await page.request.get(originalUrl)).body()).toEqual(originalBytes);
  await page.goto(`/projects/${project.id}/risks`);
  await page.getByRole("button", {name: "Refresh risks", exact: true}).click();
  const risk = page.locator("article").filter({hasText: "Approved requirement has no accepted delivery evidence"});
  await expect(risk).toBeVisible();
  for (const [button, state] of [["Acknowledge", "acknowledged"], ["Reopen", "open"], ["Resolve", "resolved"], ["Reopen", "open"], ["Dismiss", "dismissed"]]) {
    await risk.getByRole("button", {name: button, exact: true}).click();
    await expect(risk.locator(".badge")).toContainText(state);
    await page.reload();
    await expect(risk.locator(".badge")).toContainText(state);
    expect((await read<JsonRecord[]>(page, `${base}/risks`))[0].status).toBe(state);
  }
});

test("invalid upload and GitHub credentials fail safely and project access remains isolated", async ({ page }) => {
  await signIn(page);
  const {project, base} = await createProject(page, "Orchard failure boundaries");
  await page.goto(`/projects/${project.id}/documents`);
  await page.getByLabel("Document title", {exact: true}).fill("Rejected executable");
  await page.locator('input[type="file"]').setInputFiles({name: "unsupported.exe", mimeType: "application/octet-stream", buffer: Buffer.from("Not a source document")});
  await page.getByRole("button", {name: "Upload source", exact: true}).click();
  await expect(page.locator('main [role="alert"]')).toBeVisible();
  expect((await read<{total: number}>(page, `${base}/documents`)).total).toBe(1);
  await page.goto(`/projects/${project.id}/github`);
  await page.getByLabel("Owner", {exact: true}).fill("synthetic");
  await page.getByLabel("Repository", {exact: true}).fill("orchard");
  await page.getByLabel("Personal access token", {exact: true}).fill("synthetic-test-only-original");
  await page.getByRole("button", {name: "Save connection", exact: true}).click();
  await expect(page.getByRole("status")).toContainText("Repository connection saved");
  await expect(page.getByLabel("Personal access token", {exact: true})).toHaveValue("");
  await expect(page.getByRole("button", {name: "Sync evidence", exact: true})).toBeDisabled();
  // A mismatched token is rejected locally before any GitHub request.
  await page.getByLabel("Personal access token", {exact: true}).fill("synthetic-test-only-wrong");
  await page.getByRole("button", {name: "Sync evidence", exact: true}).click();
  await expect(page.locator('main [role="alert"]')).toContainText(/token/i);
  expect(await read<JsonRecord[]>(page, `${base}/artifacts`)).toHaveLength(0);
  await page.getByRole("button", {name: "Sign out", exact: true}).click();
  await page.getByLabel("Email address").fill("reviewer@example.com");
  await page.getByLabel("Password", {exact: true}).fill("smoke-only-password");
  await page.getByRole("button", {name: "Sign in", exact: true}).click();
  await expect(page).toHaveURL(/\/projects$/);
  for (const resource of ["", "/documents", "/requirements", "/analysis", "/tasks", "/risks", "/recovery", "/evaluation-datasets", "/github", "/reports", "/operations"]) {
    expect((await page.request.get(`${base}${resource}`)).status(), resource).toBe(404);
  }
  await page.goto(`/projects/${project.id}/github`);
  await expect(page.locator('main [role="alert"]').first()).toBeVisible();
  await expect(page.getByRole("button", {name: "Save connection", exact: true})).toBeDisabled();
  await expect(page.getByLabel("Repository", {exact: true})).toHaveValue("");
});

test("split removes the chosen child and merge preserves the original baseline", async ({ page }) => {
  await signIn(page);
  const {project, base, baseline} = await createProject(page, "Orchard requirement transformations");
  await page.goto(`/projects/${project.id}/requirements`);
  await page.getByRole("button", {name: "Split into drafts", exact: true}).click();
  await page.getByRole("button", {name: "Add another child requirement", exact: true}).click();
  const children = page.getByRole("group", {name: /Child draft/});
  for (let index = 0; index < 3; index += 1) {
    await children.nth(index).getByLabel("Title", {exact: true}).fill(["Remove this proposal", "Retain currency", "Retain confirmation"][index]);
    await children.nth(index).getByLabel("Requirement", {exact: true}).fill(["Removed proposal", "Checkout accepts USD payments only.", "Checkout shows a clear confirmation."][index]);
  }
  await children.nth(0).getByRole("button", {name: "Remove this child", exact: true}).click();
  await expect(children).toHaveCount(2);
  await expect(children.nth(0).getByLabel("Title", {exact: true})).toHaveValue("Retain currency");
  await expect(children.nth(1).getByLabel("Title", {exact: true})).toHaveValue("Retain confirmation");
  await page.getByRole("button", {name: "Create split drafts", exact: true}).click();
  await expect(page.getByText("Requirement split into source-grounded drafts.")).toBeVisible();
  const merge = page.getByLabel("Select for merge", {exact: true});
  await expect(merge).toHaveCount(2);
  await merge.nth(0).check();
  await merge.nth(1).check();
  await page.getByRole("button", {name: "Create merged draft", exact: true}).click();
  await page.getByRole("group", {name: "Child draft 1"}).getByLabel("Title", {exact: true}).fill("Combined reviewed scope");
  await page.getByRole("group", {name: "Child draft 1"}).getByLabel("Requirement", {exact: true}).fill("Checkout accepts USD payments only and shows a clear confirmation.");
  await page.getByRole("button", {name: "Create merged draft", exact: true}).first().click();
  await expect(page.getByText(/v1 · Combined reviewed scope · draft/)).toBeVisible();
  await page.reload();
  await expect(page.getByText(/v1 · Combined reviewed scope · draft/)).toBeVisible();
  expect((await read<{id: string; items: unknown[]}[]>(page, `${base}/baselines`))[0]).toMatchObject({ id: baseline.id, items: (baseline as unknown as {items: unknown[]}).items });
});

test("one arbitrary project completes the source-to-recovery-to-evaluation-to-report journey", async ({ page }) => {
  test.setTimeout(240_000);
  page.setDefaultTimeout(15_000);
  await signIn(page);
  await page.getByRole("button", {name: "New project", exact: true}).click();
  await page.getByLabel("Project name", {exact: true}).fill("Orchard currency delivery journey");
  await page.getByRole("button", {name: "Create project", exact: true}).click();
  await page.getByRole("link").filter({has: page.getByRole("heading", {name: "Orchard currency delivery journey", exact: true})}).click();
  await expect(page).toHaveURL(/\/projects\/[^/]+$/);
  const projectPath = new URL(page.url()).pathname;
  const base = `/api/v1${projectPath}`;
  await page.getByRole("button", {name: "Settings", exact: true}).click();
  await page.getByRole("button", {name: "Enable external AI processing", exact: true}).click();
  await expect(page.getByText("External AI processing is enabled for this project.")).toBeVisible();
  await page.goto(`${projectPath}/documents`);
  await page.getByLabel("Document title", {exact: true}).fill("Orchard scope");
  await page.locator('input[type="file"]').setInputFiles({name: "orchard.md", mimeType: "text/markdown", buffer: Buffer.from("Checkout accepts USD payments only.")});
  await page.getByRole("button", {name: "Upload source", exact: true}).click();
  await page.getByRole("link", {name: "Orchard scope", exact: true}).click();
  await expect(page.getByText("Checkout accepts USD payments only.", {exact: true})).toBeVisible();
  await page.goto(`${projectPath}/requirements`);
  const extractionDisclosure = page.locator("details#collect-requirements");
  if (!(await extractionDisclosure.evaluate(element => (element as HTMLDetailsElement).open))) {
    await extractionDisclosure.locator(":scope > summary").click();
  }
  await page.getByLabel("Source for extraction").selectOption({label: "Orchard scope · v1"});
  await page.getByRole("button", {name: "Extract drafts", exact: true}).click();
  await expect(page.getByText("1 drafts saved for review.", {exact: true})).toBeVisible();
  await page.getByText("Specialist tool: requirement quality checks", { exact: true }).click();
  await page.getByRole("button", {name: "Analyze Requirement Quality", exact: true}).click();
  await expect(page.getByText("The requirement does not specify an observable acceptance check.")).toBeVisible({timeout: 20_000});
  await page.getByRole("button", {name: "Dismiss finding", exact: true}).click();
  await page.getByRole("button", {name: "Approve", exact: true}).click();
  await page.getByLabel("Include this revision in the next approved scope version").check();
  await page.getByRole("button", {name: "Publish approved scope", exact: true}).click();
  await expect(page.getByText("Approved scope published.", {exact: true})).toBeVisible();
  const baselines = await read<{id: string; items: {requirement_version_id: string}[]}[]>(page, `${base}/baselines`);
  const baseline = baselines[0];
  await page.goto(`${projectPath}/analysis`);
  await page.getByRole("combobox", {name: "Approved scope version", exact: true}).selectOption(baseline.id);
  await page.getByLabel("Change request", {exact: true}).fill("Add EUR and GBP checkout.");
  await page.getByRole("button", {name: "Queue change analysis", exact: true}).click();
  await expect(page.getByText("Analyzed 1 atomic request(s).", {exact: true})).toBeVisible({timeout: 20_000});
  await page.getByRole("button", {name: "Confirm proposal", exact: true}).click();
  await expect(page.getByText("Confirmed by reviewer", {exact: true})).toBeVisible();
  await page.getByText("Delivery impact & manager assessment", {exact: true}).click();
  await page.getByRole("button", {name: "Generate AI impact interpretation", exact: true}).click();
  await expect(page.getByText("Synthetic AI interpretation of recorded task dependencies.")).toBeVisible({timeout: 20_000});
  await page.getByText("Commercial exposure", {exact: true}).click();
  await page.getByLabel("Estimated additional hours", {exact: true}).fill("8");
  await page.getByLabel("Approved change fee", {exact: true}).fill("900");
  await page.getByLabel("Calculation assumptions", {exact: true}).fill("Synthetic estimate; missing rates must remain unknown.");
  await page.getByRole("button", {name: "Save commercial assessment", exact: true}).click();
  await page.getByRole("button", {name: "Generate AI explanation", exact: true}).click();
  await expect(page.getByText("Synthetic AI explanation of the recorded deterministic values.", {exact: false})).toBeVisible({timeout: 20_000});
  await page.goto(`${projectPath}/delivery-intelligence`);
  await page.getByText("Record evidence here (optional)", {exact: true}).click();
  await page.getByRole("combobox", {name: "Evidence type", exact: true}).selectOption("test");
  await page.getByLabel("Task, pull request, or ticket reference", {exact: true}).fill("ORCHARD-TEST-1");
  await page.getByLabel("Title", {exact: true}).fill("Orchard USD acceptance");
  await page.getByLabel("Description", {exact: true}).fill("USD checkout rejected");
  await page.getByLabel("Status or test result", {exact: true}).fill("failed");
  await page.getByRole("button", {name: "Save evidence", exact: true}).click();
  await expect(page.getByText("Evidence saved.", {exact: true})).toBeVisible();
  await page.getByRole("button", {name: "Discover evidence with AI", exact: true}).click();
  await expect(page.getByText("Evidence search · Completed", {exact: true})).toBeVisible({timeout: 20_000});
  await page.goto(`${projectPath}/evidence`);
  await page.getByLabel("Approved scope version").selectOption(baseline.id);
  await page.getByRole("button", {name: "Accept", exact: true}).click();
  await expect(page.getByText(/Orchard USD acceptance · accepted/)).toBeVisible();
  await page.goto(`${projectPath}/delivery-intelligence`);
  await page.getByRole("button", {name: "Analyze Delivery", exact: true}).click();
  await expect(page.getByText("An accepted test record reports failure for this promised behavior.", {exact: false})).toBeVisible();
  await page.getByRole("button", {name: "Confirm finding", exact: true}).click();
  await expect(page.getByText("Review status: confirmed", {exact: true})).toBeVisible();
  await page.goto(`${projectPath}/risks`);
  const firstRiskRefresh = page.waitForResponse(response => response.url().endsWith(`${base}/risks/refresh`) && response.request().method() === "POST");
  await page.getByRole("button", {name: "Refresh risks", exact: true}).click();
  expect((await firstRiskRefresh).status()).toBe(200);
  const risks = await read<JsonRecord[]>(page, `${base}/risks`);
  expect(risks.length).toBeGreaterThan(0);
  const repeatedRiskRefresh = page.waitForResponse(response => response.url().endsWith(`${base}/risks/refresh`) && response.request().method() === "POST");
  await page.getByRole("button", {name: "Refresh risks", exact: true}).click();
  expect((await repeatedRiskRefresh).status()).toBe(200);
  expect((await read<JsonRecord[]>(page, `${base}/risks`)).length).toBe(risks.length);
  await page.goto(`${projectPath}/recovery`);
  await page.getByRole("button", {name: "Draft recovery plan", exact: true}).click();
  await expect(page.getByText("Recommendation: completed", {exact: false})).toBeVisible({timeout: 20_000});
  await expect(page.getByRole("button", {name: "Execute approved task", exact: true})).toHaveCount(0);
  await page.getByRole("button", {name: "Approve", exact: true}).click();
  await page.reload();
  await page.getByRole("button", {name: "Execute approved task", exact: true}).click();
  await expect(page.getByText("executed", {exact: true})).toBeVisible();
  const tasks = await read<Task[]>(page, `${base}/tasks`);
  expect(tasks).toHaveLength(1);
  await page.goto(`${projectPath}/scenarios`);
  await page.getByLabel("TaskSelect task").selectOption(tasks[0].id);
  await page.getByRole("spinbutton").fill("2");
  await page.getByRole("button", {name: "Run scenario", exact: true}).click();
  await expect(page.getByRole("heading", {name: /days projected scenario duration/})).toBeVisible();
  await page.goto(`${projectPath}/assistant`);
  await page.getByLabel("Approved scope baseline").selectOption(baseline.id);
  await page.getByLabel("Your question").fill("What currency was approved for Orchard checkout?");
  await page.getByRole("button", {name: "Ask AI", exact: true}).click();
  await expect(page.getByRole("region", {name: "Latest answer"}).getByText("Synthetic answer grounded in the saved project record.")).toBeVisible({timeout: 20_000});
  await page.getByRole("region", {name: "Latest answer"}).getByRole("link", {name: /View (source_document|requirement)/}).first().click();
  await expect(page.locator("main h1")).toBeVisible();
  await page.goto(`${projectPath}/ai-inspector`);
  await expect(page.getByText("Project assistant · Completed", {exact: false})).toBeVisible();
  await page.goto(`${projectPath}/evaluation-lab`);
  await page.getByLabel("Dataset name").fill("Orchard reviewed changes");
  await page.getByRole("combobox", {name: "Approved baseline", exact: true}).selectOption(baseline.id);
  await page.getByRole("button", {name: "Create dataset from baseline"}).click();
  await expect(page.getByText("Project dataset created from the selected approved baseline.")).toBeVisible();
  await page.getByLabel("Change request case").fill("Add EUR checkout payments.");
  await page.locator('[name="expected_class"]').selectOption("CONFLICT");
  await page.getByLabel("Why this is the expected outcome", { exact: true }).fill("The approved scope requires USD-only checkout.");
  await page.getByRole("group", {name: "Relevant approved requirements for retrieval metrics"}).getByRole("checkbox").check();
  await page.getByLabel(/I assigned the expected classification/).check();
  await page.getByLabel(/I reviewed the full approved requirement list/).check();
  await page.getByRole("button", {name: "Add human-labeled case"}).click();
  await page.getByRole("button", {name: "Confirm review and freeze version"}).click();
  await expect(page.getByText("Dataset version frozen. It is now available for evaluation runs.")).toBeVisible();
  const datasets = await read<{datasets: {id: string}[]}>(page, `${base}/evaluation-datasets`);
  await page.goto(`${projectPath}/analysis`);
  await page.getByText("Specialist tools", { exact: true }).click();
  await page.getByRole("button", {name: "Advanced: AI Evaluation Lab", exact: true}).click();
  await page.getByLabel("Evaluation dataset").selectOption(`project-${datasets.datasets[0].id}-r1`);
  await page.getByLabel(/I authorize sending this project's reviewer-labeled cases/).check();
  await page.getByRole("button", {name: "Run retrieval comparison", exact: true}).click();
  await expect(page.getByRole("heading", {name: /Experiment · Completed/})).toBeVisible({timeout: 20_000});
  await page.goto(`${projectPath}/evidence#reports`);
  await page.getByLabel("Approved scope version", { exact: true }).selectOption(baseline.id);
  await page.getByRole("button", {name: "Generate executive report", exact: true}).click();
  const download = page.getByRole("link", {name: "Download Markdown", exact: true}).first();
  await expect(download).toBeVisible({timeout: 20_000});
  const report = await page.request.get((await download.getAttribute("href"))!);
  expect(report.status()).toBe(200);
  expect(await report.text()).toContain("Orchard");
  await page.getByRole("button", {name: "Sign out", exact: true}).click();
  await signIn(page);
  await page.goto(`${projectPath}/evidence#reports`);
  await expect(download).toBeVisible();
  expect((await read<JsonRecord[]>(page, `${base}/recovery`))[0].status).toBe("executed");
  expect((await read<JsonRecord[]>(page, `${base}/operations?kind=evaluation`))[0].status).toBe("succeeded");
});

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("link", { name: "Projects", exact: true })).toBeVisible();
}

async function read<T>(page: Page, path: string): Promise<T> {
  const response = await page.request.get(path);
  expect(response.ok(), await response.text()).toBeTruthy();
  return (await response.json()) as T;
}

async function write<T>(page: Page, path: string, method: "POST" | "PATCH", body: object): Promise<T> {
  const session = await read<{ csrf_token: string }>(page, "/api/v1/auth/me");
  const response = await page.request.fetch(path, {
    method,
    data: body,
    headers: {
      "x-csrf-token": session.csrf_token,
      origin: new URL(page.url()).origin,
      "Idempotency-Key": crypto.randomUUID(),
    },
  });
  expect(response.ok(), await response.text()).toBeTruthy();
  return (await response.json()) as T;
}

async function createProject(page: Page, name: string, aiConsent = true) {
  const project = await write<Project>(page, "/api/v1/projects", "POST", {
    name,
    description: "Isolated synthetic acceptance project.",
  });
  const base = `/api/v1/projects/${project.id}`;
  if (aiConsent) await write(page, `${base}/ai-consent`, "PATCH", { enabled: true });

  const source = await write<Source>(page, `${base}/documents/manual`, "POST", {
    title: "Synthetic approved scope",
    text: "Checkout accepts USD payments only and shows a clear confirmation.",
  });
  const spansPath = `${base}/versions/${source.version_id}/spans`;
  await expect.poll(async () => (await read<Spans>(page, spansPath)).items.length).toBe(1);
  const span = (await read<Spans>(page, spansPath)).items[0];
  const requirement = await write<Requirement>(page, `${base}/requirements`, "POST", {
    title: "USD checkout confirmation",
    content: span.text,
    source_version_id: source.version_id,
    source_span_id: span.id,
    source_quote: span.text,
  });
  await write(page, `${base}/requirements/${requirement.id}/approve`, "POST", {
    expected_version: 1,
  });
  const baseline = await write<Baseline>(page, `${base}/baselines`, "POST", {
    requirement_version_ids: [requirement.versions[0].id],
  });
  return { project, base, baseline, requirementVersionId: requirement.versions[0].id };
}

test("promise-to-delivery analysis uses the provider, persists review, and reloads", async ({ page }) => {
  await signIn(page);
  const { project, base, baseline, requirementVersionId } = await createProject(
    page,
    "Delivery AI acceptance",
  );
  const artifact = await write<Artifact>(page, `${base}/artifacts`, "POST", {
    kind: "test",
    external_id: "USD-CHECKOUT",
    title: "USD checkout confirmation test",
    description: "USD checkout accepted and confirmation shown.",
    status: "passed",
  });
  await write(page, `${base}/traceability/links`, "POST", {
    requirement_version_id: requirementVersionId,
    artifact_id: artifact.id,
    accept: true,
    expected_artifact_revision: 1,
  });

  await page.goto(`/projects/${project.id}/delivery-intelligence`);
  await page.getByRole("button", { name: "Analyze Delivery", exact: true }).click();
  await expect(page.getByText("AI-assisted draft", { exact: false })).toBeVisible();
  await expect(page.getByText("Synthetic provider interpretation of recorded delivery evidence.")).toBeVisible();
  await expect(page.getByText("Evidence supports delivery", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Confirm finding", exact: true }).click();
  await expect(page.getByText("Review status: confirmed", { exact: true })).toBeVisible();

  await page.reload();
  await expect(page.getByText("AI-assisted draft", { exact: false })).toBeVisible();
  await expect(page.getByText("Review status: confirmed", { exact: true })).toBeVisible();
  const runs = await read<JsonRecord[]>(page, `${base}/delivery-intelligence`);
  expect(runs).toHaveLength(1);
  expect(runs[0].provider).toBe("ai-assisted");
  expect((runs[0].metadata as JsonRecord).provider_observations).toBeTruthy();
  expect((runs[0].findings as JsonRecord[])[0].review_status).toBe("confirmed");
  expect(baseline.id).toBeTruthy();
});

test("semantic evidence discovery persists a cited proposal for human review", async ({ page }) => {
  await signIn(page);
  const { project, base, baseline, requirementVersionId } = await createProject(
    page,
    "Evidence discovery acceptance",
  );
  await write(page, `${base}/artifacts`, "POST", {
    kind: "test",
    external_id: "USD-REJECTION",
    title: "USD checkout rejection test",
    description: "USD checkout rejected when the payment token is invalid.",
    status: "failed",
  });

  await page.goto(`/projects/${project.id}/delivery-intelligence`);
  await page.getByRole("button", { name: "Discover evidence with AI", exact: true }).click();
  await expect(page.getByText("Evidence search · Completed", { exact: true })).toBeVisible({
    timeout: 15_000,
  });
  await expect(page.getByText("Synthetic provider found a relevant test record.")).toBeVisible();
  await expect(page.getByText("USD checkout rejected", { exact: false })).toBeVisible();
  await page.reload();
  await expect(page.getByText("Evidence search · Completed", { exact: true })).toBeVisible();

  await page.goto(`/projects/${project.id}/evidence#traceability`);
  await page.getByLabel("Approved scope version").selectOption(baseline.id);
  await expect(page.getByText(/USD checkout rejection test · proposed/)).toBeVisible();
  await page.getByRole("button", { name: "Accept", exact: true }).click();
  await expect
    .poll(async () => {
      const current = await read<JsonRecord[]>(
        page,
        `${base}/traceability?baseline_id=${baseline.id}`,
      );
      return (current[0].links as JsonRecord[])[0].review_status;
    })
    .toBe("accepted");

  const trace = await read<JsonRecord[]>(page, `${base}/traceability?baseline_id=${baseline.id}`);
  expect(trace[0].requirement_version_id).toBe(requirementVersionId);
  const links = trace[0].links as JsonRecord[];
  expect(links[0].origin).toBe("ai");
  expect(links[0].review_status).toBe("accepted");
  const discoveryRuns = await read<JsonRecord[]>(
    page,
    `${base}/operations?kind=evidence_discovery`,
  );
  expect((discoveryRuns[0].result as JsonRecord).inference).toBe("provider_response_validated");
  expect((discoveryRuns[0].result as JsonRecord).provider_observations).toBeTruthy();
});

test("project assistant answers from retrieved records and inspector reloads provenance", async ({ page }) => {
  await signIn(page);
  const { project, base, baseline } = await createProject(page, "Assistant acceptance");
  await page.goto(`/projects/${project.id}/assistant`);
  await page.getByLabel("Approved scope baseline").selectOption(baseline.id);
  await page.getByLabel("Your question").fill("What currency does checkout accept?");
  await page.getByRole("button", { name: "Ask AI", exact: true }).click();
  const activeAnswer = page.getByRole("region", { name: "Latest answer" });
  await expect(activeAnswer.getByText("What currency does checkout accept?")).toBeVisible();
  await expect(activeAnswer.getByText("Synthetic answer grounded in the saved project record.")).toBeVisible({
    timeout: 15_000,
  });
  await expect(
    activeAnswer.getByRole("link", { name: /View (source_document|requirement)/i }),
  ).toBeVisible();
  const answerPrecedesHistory = await page.evaluate(() => {
    const answer = document.querySelector('[aria-label="Latest answer"]');
    const history = document.querySelector("#assistant-history-heading")?.closest("section");
    return !!answer && !!history &&
      Boolean(answer.compareDocumentPosition(history) & Node.DOCUMENT_POSITION_FOLLOWING);
  });
  expect(answerPrecedesHistory).toBe(true);
  await activeAnswer.getByText("AI and retrieval details", { exact: true }).click();
  await expect(
    page.getByText(/Inference: deterministic_retrieval_plus_llm/),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("region", { name: "Latest answer" }).getByText(
      "Synthetic answer grounded in the saved project record.",
    ),
  ).toBeVisible();

  const jobs = await read<JsonRecord[]>(page, `${base}/operations?kind=assistant`);
  expect(jobs).toHaveLength(1);
  expect(jobs[0].status).toBe("succeeded");
  expect((jobs[0].result as JsonRecord).inference_provenance).toBe(
    "deterministic_retrieval_plus_llm",
  );
  expect((jobs[0].result as JsonRecord).provider_observations).toBeTruthy();

  await page.goto(`/projects/${project.id}/ai-inspector`);
  await expect(page.getByText("Project assistant · Completed", { exact: false })).toBeVisible();
  await expect(page.getByText("Sanitized execution provenance", { exact: true })).toBeVisible();
  await page.getByText("Sanitized execution provenance", { exact: true }).click();
  await expect(page.getByText(/Embedding: demo-fixture/)).toBeVisible();
  await page.getByText("Retrieval rankings", { exact: true }).click();
  await expect(page.getByText("hybrid", { exact: true })).toBeVisible();
});

test("assistant explains consent-disabled state and links project leads to AI settings", async ({ page }) => {
  await signIn(page);
  const { project, baseline } = await createProject(page, "Assistant consent acceptance", false);
  await page.goto(`/projects/${project.id}/assistant`);
  await page.getByLabel("Approved scope baseline").selectOption(baseline.id);

  const askButton = page.getByRole("button", { name: "Ask AI", exact: true });
  await expect(askButton).toBeDisabled();
  await expect(
    page.getByRole("status").getByText(/External AI processing is off.*must enable it/i),
  ).toBeVisible();
  await page.getByRole("link", { name: "Open project overview to enable AI" }).click();
  await page.getByRole("button", { name: "Review AI settings" }).click();
  await expect(page.getByRole("heading", { name: "External AI processing" })).toBeVisible();
  await page.getByRole("button", { name: "Enable external AI processing" }).click();
  await expect(page.getByText("External AI processing is enabled for this project.")).toBeVisible();

  await page.goto(`/projects/${project.id}/assistant`);
  await page.getByLabel("Approved scope baseline").selectOption(baseline.id);
  await page.getByLabel("Your question").fill("Which requirements are in scope?");
  await expect(askButton).toBeEnabled();
  await askButton.click();
  await expect(page.getByText("Synthetic answer grounded in the saved project record.")).toBeVisible({
    timeout: 15_000,
  });
});

test("silent risk interpretation reloads without changing its reviewed signal", async ({ page }) => {
  await signIn(page);
  const { project, base, baseline } = await createProject(page, "Risk interpretation acceptance");
  await write(page, `${base}/risks/refresh`, "POST", { baseline_id: baseline.id });

  await page.goto(`/projects/${project.id}/risks`);
  const risk = page.locator("article").filter({
    hasText: "Approved requirement has no accepted delivery evidence",
  });
  const before = await read<JsonRecord[]>(page, `${base}/risks?baseline_id=${baseline.id}`);
  expect(before).toHaveLength(1);
  await risk.getByRole("button", { name: "Generate AI interpretation", exact: true }).click();
  await expect(risk).toContainText(
    "Synthetic provider interpretation of the recorded risk signal.",
    { timeout: 15_000 },
  );
  const interpreted = await read<JsonRecord[]>(page, `${base}/risks?baseline_id=${baseline.id}`);
  expect(interpreted[0].ai_explanation_status).toBe("completed");
  expect(interpreted[0].severity).toBe(before[0].severity);
  expect(interpreted[0].status).toBe(before[0].status);

  await page.reload();
  await expect(
    page
      .locator("article")
      .filter({ hasText: "Approved requirement has no accepted delivery evidence" }),
  ).toContainText("Synthetic provider interpretation of the recorded risk signal.");
});

test("scenario explanation is provider-backed without changing the saved simulation", async ({ page }) => {
  await signIn(page);
  const { project, base } = await createProject(page, "Scenario explanation acceptance");
  const task = await write<Task>(page, `${base}/tasks`, "POST", {
    title: "Implement checkout confirmation",
    description: "Show the confirmation after payment.",
    status: "todo",
    priority: "high",
    estimated_days: 4,
  });

  await page.goto(`/projects/${project.id}/scenarios`);
  await page.getByLabel("TaskSelect task").selectOption(task.id);
  await page.getByRole("spinbutton").fill("2");
  await page.getByRole("button", { name: "Run scenario", exact: true }).click();
  await expect(page.getByRole("heading", { name: "6 days projected scenario duration" })).toBeVisible();
  await page.getByRole("button", { name: "Generate AI explanation", exact: true }).click();
  await expect(
    page.getByText("Synthetic AI explanation of the recorded deterministic values.", { exact: true }),
  ).toBeVisible({ timeout: 15_000 });

  const runs = await read<JsonRecord[]>(page, `${base}/scenarios`);
  expect(runs).toHaveLength(1);
  expect(runs[0].ai_explanation_status).toBe("completed");
  expect(runs[0].ai_explanation).toBe(
    "Synthetic AI explanation of the recorded deterministic values.",
  );
  expect((runs[0].result as JsonRecord).scenario_duration_days).toBe(6);
  await page.reload();
  await expect(page.getByRole("heading", { name: "6 days projected scenario duration" })).toBeVisible();
  await expect(
    page.getByText("Synthetic AI explanation of the recorded deterministic values.", { exact: true }),
  ).toBeVisible();
});

test("recovery copilot waits for provider output, human approval, and reload before execution", async ({ page }) => {
  await signIn(page);
  const { project, base, baseline } = await createProject(page, "Recovery provider acceptance");
  await write(page, `${base}/risks/refresh`, "POST", { baseline_id: baseline.id });

  await page.goto(`/projects/${project.id}/recovery`);
  await page.getByRole("button", { name: "Draft recovery plan", exact: true }).click();
  await expect(page.getByText("Recommendation: completed", { exact: false })).toBeVisible({
    timeout: 15_000,
  });
  await expect(page.getByText("AI recommendations unavailable", { exact: false })).toHaveCount(0);
  await expect(page.getByText("Review the recorded evidence gap.", { exact: true }).first()).toBeVisible();
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await page.reload();
  await page.getByRole("button", { name: "Execute approved task", exact: true }).click();
  await expect(page.getByRole("status")).toContainText(
    "Approved recovery task created in project records.",
  );
  const plans = await read<JsonRecord[]>(page, `${base}/recovery`);
  expect(plans[0].provenance).toBe("ai_generated");
  expect(plans[0].status).toBe("executed");
  await page.reload();
  await expect(page.getByText("executed", { exact: true })).toBeVisible();
});

test("evaluation lab persists a provider-backed synthetic comparison without claiming quality", async ({
  page,
}) => {
  await signIn(page);
  const { project, base } = await createProject(page, "Evaluation lab acceptance");

  await page.goto(`/projects/${project.id}/analysis`);
  await page.getByText("Specialist tools", { exact: true }).click();
  await page.getByRole("button", { name: "Advanced: AI Evaluation Lab", exact: true }).click();
  await page.getByLabel("Evaluation dataset").selectOption("clinic-v1");
  await page
    .getByLabel(/I authorize sending the selected versioned synthetic evaluation fixture/)
    .check();
  await page.getByRole("button", { name: "Run retrieval comparison", exact: true }).click();

  await expect
    .poll(async () => {
      const operations = await read<JsonRecord[]>(page, `${base}/operations?kind=evaluation`);
      return operations[0]?.status;
    })
    .toBe("succeeded");
  await page.reload();
   await page.getByText("Specialist tools", { exact: true }).click();
  await page.getByRole("button", { name: "Advanced: AI Evaluation Lab", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Experiment · Completed/i })).toBeVisible();
  const operations = await read<JsonRecord[]>(page, `${base}/operations?kind=evaluation`);
  expect(operations).toHaveLength(1);
  const result = operations[0].result as JsonRecord;
  expect((result.dataset as JsonRecord).review_status).toBe("pending_human_review");
  expect(result.provider_observations).toBeTruthy();
  expect((result.prediction_coverage as JsonRecord).total_cases).toBeGreaterThan(0);
  expect(result.classification_quality).toBeNull();
});

test("synthetic AI engineering demo preserves blind reviewer disagreement", async ({
  page,
  browser,
}) => {
  await signIn(page);
  const projectRows = await read<{ items: Project[] }>(page, "/api/v1/projects?q=ShopFlow%20Checkout");
  const project = projectRows.items.find(row => row.name === "ShopFlow Checkout");
  if (!project) {
    throw new Error("The smoke adapter did not seed the ShopFlow Checkout project.");
  }
  const base = `/api/v1/projects/${project.id}`;
  const baseline = (await read<Baseline[]>(page, `${base}/baselines`))[0];
  await write(page, `${base}/ai-consent`, "PATCH", { enabled: true });
  await page.goto(`/projects/${project.id}/evaluation-lab`);
  await page.getByLabel("Dataset name").fill("Synthetic client change requests");
  await page.getByLabel("Approved baseline").selectOption(baseline.id);
  await page.getByLabel("Dataset split").selectOption("development");
  await page.getByRole("button", { name: "Create dataset from baseline" }).click();
  await expect(page.getByText("Project dataset created from the selected approved baseline.")).toBeVisible();

  const datasets = await read<{datasets: {id: string; versions: {dataset_id: string}[]}[]}>(page, `${base}/evaluation-datasets`);
  const dataset = datasets.datasets[0];
  await page.getByLabel("Project dataset").selectOption(dataset.id);
  await page.getByLabel("Change request case").fill("Add EUR checkout payments.");
  await page.locator('[name="expected_class"]').selectOption("CONFLICT");
  await page.getByLabel("Why this is the expected outcome", { exact: true }).fill("The approved scope requires USD-only checkout.");
  await page.getByLabel(/USD-only checkout/).check();
  await page.getByLabel(/I assigned the expected classification.*without consulting the model proposal/).check();
  await page.getByLabel(/I reviewed the full approved requirement list/).check();
  await page.getByRole("button", { name: "Add human-labeled case" }).click();
  await expect(page.getByText("Case draft saved. Review its label and relevant requirements before freezing the dataset.")).toBeVisible();
  await page.getByRole("button", { name: "Confirm review and freeze version" }).click();
  await expect(page.getByText("Dataset version frozen. It is now available for evaluation runs.")).toBeVisible();

  await page.goto(`/projects/${project.id}/analysis`);
   await page.getByText("Specialist tools", { exact: true }).click();
  await page.getByRole("button", { name: "Advanced: AI Evaluation Lab", exact: true }).click();
  await page.getByLabel("Evaluation dataset").selectOption(`project-${dataset.id}-r1`);
  await page.getByLabel("Classification evidence method").selectOption("all");
  await page.getByLabel(/I authorize sending this project's reviewer-labeled cases/).check();
  await page.getByRole("button", { name: "Run retrieval comparison", exact: true }).click();
  await expect.poll(async () => {
    const operations = await read<JsonRecord[]>(page, `${base}/operations?kind=evaluation`);
    return operations[0]?.status;
  }).toBe("succeeded");
  const operations = await read<JsonRecord[]>(page, `${base}/operations?kind=evaluation`);
  expect(operations).toHaveLength(1);
  const result = operations[0].result as JsonRecord;
  // The smoke adapter and all text entered by this journey are synthetic test data.
  expect((result.config as JsonRecord).classification_retrieval_method).toBe("all");
  expect((result.config as JsonRecord).provider).toBe("demo_fixture");
  expect((result.dataset as JsonRecord).split).toBe("development");
  expect((result.dataset as JsonRecord).review_status).toBe("human_reviewed");
  expect(result.provider_observations).toBeTruthy();
  expect((result.prediction_coverage as JsonRecord).total_cases).toBe(1);
  expect(result.classification_quality).toBeNull();
  expect(Object.keys(result.provisional_retrieval_metrics_by_method_at_5 as JsonRecord)).toEqual([
    "lexical",
    "semantic",
    "hybrid",
  ]);
  const evaluationCaseId = ((result.cases as JsonRecord[])[0].case_id as string);

  await page.goto(`/projects/${project.id}/evaluation-lab`);
  await page.getByRole("combobox", { name: "Evaluation run", exact: true }).selectOption(String(operations[0].id));
  await page.getByRole("combobox", { name: "Evaluation case", exact: true }).selectOption({ index: 1 });
  await page.getByLabel("Independent human classification").selectOption("CONFLICT");
  await page.getByLabel("Rationale from the request and approved baseline").fill("The request adds another payment currency to the USD-only baseline.");
  await page.getByLabel(/USD-only checkout/).check();
  await page.getByLabel(/I assigned this classification independently.*without using the model prediction/).check();
  await page.getByLabel(/I reviewed the full corpus and confirmed the selected requirements/).check();
  await page.getByRole("button", { name: "Save blind classification and relevance", exact: true }).click();
  await expect(page.getByText(/Blind classification and requirement relevance saved/)).toBeVisible();
  await page.getByText("Show model predictions and citations after blind review").click();
  for (const method of ["lexical", "semantic", "hybrid"]) {
    await page.locator(`input[name="support-${method}"][value="yes"]`).check();
  }
  await page.getByRole("button", { name: "Save semantic citation review", exact: true }).click();
  await expect(page.getByText("Semantic citation review saved.")).toBeVisible();
  const reviewerPage = await browser.newPage();
  await reviewerPage.goto("/login");
  await reviewerPage.getByLabel("Email address").fill("reviewer@example.com");
  await reviewerPage.getByLabel("Password", { exact: true }).fill("smoke-only-password");
  await reviewerPage.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(reviewerPage.getByRole("heading", { name: "Projects", exact: true })).toBeVisible();
  await reviewerPage.goto(`/projects/${project.id}/evaluation-lab`);
  await reviewerPage.getByRole("combobox", { name: "Evaluation run", exact: true }).selectOption(String(operations[0].id));
  await reviewerPage.getByRole("combobox", { name: "Evaluation case", exact: true }).selectOption({ index: 1 });
  await expect(reviewerPage.getByText("Show model predictions and citations after blind review")).toHaveCount(0);
  await reviewerPage.getByLabel("Independent human classification").selectOption("AMBIGUOUS");
  await reviewerPage.getByLabel("Rationale from the request and approved baseline").fill("The request adds another payment currency to the USD-only baseline.");
  await reviewerPage.getByLabel(/I assigned this classification independently.*without using the model prediction/).check();
  await reviewerPage.getByLabel(/I reviewed the full corpus and confirmed the selected requirements/).check();
  await reviewerPage.getByRole("button", { name: "Save blind classification and relevance", exact: true }).click();
  await expect(reviewerPage.getByText(/Blind classification and requirement relevance saved/)).toBeVisible();
  await expect(reviewerPage.getByText("Show model predictions and citations after blind review")).toBeVisible();
  await reviewerPage.close();
  for (let index = 0; index < 2; index += 1) {
    await page.getByRole("button", { name: "Freeze reviewed evaluation snapshot", exact: true }).click();
    await expect.poll(async () => (await read<JsonRecord[]>(page, `${base}/evaluation-snapshots`)).length).toBe(index + 1);
    const snapshot = (await read<JsonRecord[]>(page, `${base}/evaluation-snapshots`))[0];
    const metrics = snapshot.metrics as JsonRecord;
    expect((metrics.classification as JsonRecord).status).toBe("unavailable");
    expect((metrics.retrieval as JsonRecord).status).toBe("unavailable");
    expect(
      ((metrics.reviewer_agreement as JsonRecord).adjudication_required_case_ids as string[]),
    ).toContain(evaluationCaseId);
  }
  const snapshots = await read<JsonRecord[]>(page, `${base}/evaluation-snapshots`);
  await page.getByRole("combobox", { name: "Snapshot A (baseline)" }).selectOption(String(snapshots[0].id));
  await page.getByRole("combobox", { name: "Snapshot B (new experiment)" }).selectOption(String(snapshots[1].id));
  await page.getByRole("button", { name: "Compare snapshots", exact: true }).click();
  await expect(page.getByText(/Classification delta unavailable/)).toBeVisible();
  // Comparing snapshots must not overwrite the selected run or enable an invalid snapshot command.
  await expect(page.getByRole("combobox", { name: "Evaluation run", exact: true })).toHaveValue(String(operations[0].id));
  await page.getByRole("button", { name: "Freeze reviewed evaluation snapshot", exact: true }).click();
  await expect.poll(async () => (await read<JsonRecord[]>(page, `${base}/evaluation-snapshots`)).length).toBe(3);

  await page.goto(`/projects/${project.id}/analysis`);
  await page.getByRole("combobox", { name: "Approved scope version", exact: true }).selectOption(baseline.id);
  await page.getByLabel("Change request", { exact: true }).fill("Add EUR and GBP checkout.");
  await page.getByRole("button", { name: "Queue change analysis", exact: true }).click();
  await expect.poll(async () => {
    const rows = await read<JsonRecord[]>(page, `${base}/operations?kind=analysis`);
    return rows[0]?.status;
  }).toBe("succeeded");
  const successfulAnalysis = (await read<JsonRecord[]>(page, `${base}/operations?kind=analysis`))[0];
  const fault = providerFault("analysis", "fail");
  try {
    await injectProviderFault(fault, "analysis");
    await page.getByRole("button", { name: "Queue change analysis", exact: true }).click();
    await expect.poll(async () => {
      const rows = await read<JsonRecord[]>(page, `${base}/operations?kind=analysis`);
      return rows[0]?.status;
    }).toBe("failed");
  } finally {
      await retireProviderFault(fault);
  }
  const failedAnalysis = (await read<JsonRecord[]>(page, `${base}/operations?kind=analysis`))[0];
  await page.goto(`/projects/${project.id}/ai-inspector`);
  const successfulDetails = page.getByRole("button", {
    name: `View technical details for Change analysis operation ${successfulAnalysis.id}`,
  });
  await successfulDetails.click();
  const operationDetail = page.getByRole("region", { name: "Operation detail" });
  await page
    .getByRole("region", { name: "Operation detail" })
    .getByText("Stage timings", { exact: true })
    .click();
  await expect(operationDetail.getByText("request_decomposition", { exact: true }).first()).toBeVisible();
  await operationDetail.getByText(/Request segments/).click();
  await expect(operationDetail.getByText(/citation valid/).first()).toBeVisible();
  await page.getByRole("button", { name: "Close detail", exact: true }).click();
  await page.getByRole("button", {
    name: `View technical details for Change analysis operation ${failedAnalysis.id}`,
  }).click();
  await expect(operationDetail.getByText(/Failure: temporarily_unavailable/)).toBeVisible();

  await page.goto(`/projects/${project.id}/evaluation-lab`);
  await page.getByRole("combobox", { name: "Project dataset", exact: true }).selectOption(dataset.id);
  await page.getByLabel("Change request case").fill("Show the approved USD confirmation.");
  await page.getByLabel("Why this is the expected outcome", { exact: true }).fill("The request matches the published baseline.");
  await page.getByLabel(/USD-only checkout/).check();
  await page.getByLabel(/I assigned the expected classification.*without consulting the model proposal/).check();
  await page.getByLabel(/I reviewed the full approved requirement list/).check();
  await page.getByRole("button", { name: "Add human-labeled case", exact: true }).click();
  await expect(page.getByText(/Revision 2.*draft.*2 cases/)).toBeVisible();
  await page.reload();
  await page.getByRole("combobox", { name: "Project dataset", exact: true }).selectOption(dataset.id);
  await expect(page.getByText(/Revision 2.*draft.*2 cases/)).toBeVisible();
  const revised = await read<{datasets: {id: string; versions: {status: string; cases: number}[]}[]}>(page, `${base}/evaluation-datasets`);
  expect(revised.datasets[0].versions[1]).toMatchObject({status: "frozen", cases: 1});
});
