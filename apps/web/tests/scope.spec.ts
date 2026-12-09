import { expect, test, type BrowserContext, type Page } from "@playwright/test";

type Role = "admin" | "reviewer";
const sessionCookies: Partial<Record<Role, Awaited<ReturnType<BrowserContext["cookies"]>>>> = {};

test.beforeAll(async ({ playwright, baseURL }) => {
  for (const role of ["admin", "reviewer"] as const) {
    const request = await playwright.request.newContext({ baseURL });
    try {
      const response = await request.post("/api/v1/auth/login", {
        headers: { origin: baseURL! },
        data: { email: `${role}@example.com`, password: "smoke-only-password" },
      });
      expect(response.status()).toBe(200);
      sessionCookies[role] = (await request.storageState()).cookies;
    } finally {
      await request.dispose();
    }
  }
});

async function openWorkspace(page: Page, role: Role = "admin") {
  await page.context().addCookies(sessionCookies[role]!);
  await page.goto("/projects");
  // New acceptance projects can push the seeded project beyond the first page.
  await page.getByRole("textbox", {name: "Search projects"}).fill("ShopFlow Checkout");
}

async function enableExternalAi(page: Page) {
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  const enabledMessage = page.getByText("External AI processing is enabled for this project.", { exact: true });
  if (!(await enabledMessage.count())) {
    await page.getByRole("button", { name: "Enable external AI processing", exact: true }).click();
  }
  await expect(enabledMessage).toBeVisible();
}

async function navigateProjectSection(page: Page, name: string) {
  const workflow = page.getByRole("navigation", { name: "Project workflow", exact: true });
  const link = workflow.getByRole("link", { name, exact: true });
  if (!(await link.isVisible())) await page.getByText("More project tools", { exact: true }).click();
  await link.click();
}

test("source upload parses and original download preserves its bytes", async ({ page }) => {
  await openWorkspace(page, "admin");
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) }).click();
  await expect(page.getByRole("navigation", { name: "Project workflow", exact: true })).toBeVisible();
  await navigateProjectSection(page, "Sources");
  await expect(page.getByText("signal is aborted without reason", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Add a document", exact: true })).toBeVisible();
  await page.getByRole("textbox", { name: "Document title", exact: true }).fill("Uploaded delivery scope");
  const original = "The application shall preserve immutable delivery evidence.";
  await page.getByLabel("Source file").setInputFiles({name:"delivery.txt", mimeType:"text/plain", buffer:Buffer.from(original)});
  await page.getByRole("button", { name:"Upload source", exact:true }).click();
  await expect(page.getByText("Uploaded privately. Parsing is queued.", { exact: true })).toBeVisible();
  await page.getByRole("link", {name:"Uploaded delivery scope", exact:true}).click();
  await expect(page).toHaveURL(/\/documents\/[^/]+$/, { timeout: 15_000 });
  await expect(page.getByText(original, {exact:true})).toBeVisible({ timeout: 15_000 });
  const documentNext = page.getByRole("complementary", { name: "Next: create source-backed requirement drafts" });
  await expect(documentNext).toBeVisible();
  await expect(documentNext.getByRole("link", { name: "Create requirement drafts" })).toHaveAttribute("href", /\/requirements$/);
  await expect(page.getByRole("button", { name: "Reading layout", exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Exact text", exact: true }).click();
  expect(await page.locator(".reader-exact").textContent()).toBe(original);
  await page.getByRole("button", { name: "Reading layout", exact: true }).click();
  await page.getByRole("navigation", { name: "Source locations", exact: true }).getByRole("link").first().click();
  await expect(page).toHaveURL(/#span-/);
  await page.getByRole("button", { name: "Add a new version", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Add a new version", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Close version upload", exact: true }).click();
  const link = page.getByRole("link", {name:"Download original", exact:true});
  const response = await page.request.get((await link.getAttribute("href"))!);
  expect(response.status()).toBe(200);
  expect(await response.text()).toBe(original);
  const documentUrl = page.url();
  const steps = page.getByRole("navigation", { name: "Continue project workflow", exact: true });
  const projectWorkflow = page.getByRole("navigation", { name: "Project workflow", exact: true });
  await expect(projectWorkflow.getByRole("link", { name: "Sources", exact: true })).toHaveAttribute("aria-current", "location");
  await steps.getByRole("link", { name: "Back to all sources", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Document library", exact: true })).toBeVisible();
  await page.goto(documentUrl);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  const next = page.getByRole("navigation", { name: "Continue project workflow", exact: true }).getByRole("link", { name: /^Next: requirements/ });
  await next.focus();
  await expect(next).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Create draft", exact: true })).toBeVisible();
  await steps.getByRole("link", { name: "Back to sources", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Document library", exact: true })).toBeVisible();
});

test("source reader shows processing while its parser job is active", async ({ page }) => {
  await openWorkspace(page);
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) }).click();
  await navigateProjectSection(page, "Sources");
  await page.route("**/api/v1/projects/*/documents/*", async route => {
    const response = await route.fetch();
    const body = await response.json();
    body.versions = body.versions.map((version: { status: string }) => ({ ...version, status: "processing" }));
    await route.fulfill({ response, json: body });
  });
  await page.route("**/api/v1/projects/*/versions/*/job", async route => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({ response, json: { ...body, status: "running" } });
  });

  await page.getByRole("link", { name: "Synthetic currency scope", exact: true }).click();
  await expect(page.getByText("Parsing is processing.", { exact: false })).toBeVisible();
});

test("source reader explains what to do when no text was extracted", async ({ page }) => {
  await openWorkspace(page);
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) }).click();
  await navigateProjectSection(page, "Sources");
  await page.route("**/api/v1/projects/*/documents/*", async route => {
    const response = await route.fetch();
    const body = await response.json();
    body.versions = body.versions.map((version: { status: string }) => ({ ...version, status: "needs_manual_input" }));
    await route.fulfill({ response, json: body });
  });
  await page.route("**/api/v1/projects/*/versions/*/spans?*", async route => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({ response, json: { ...body, items: [], total: 0 } });
  });

  await page.getByRole("link", { name: "Synthetic currency scope", exact: true }).click();
  await expect(page.getByText("No readable passages were extracted. Upload a text-based copy or enter the source text manually before drafting requirements.")).toBeVisible();
});

test("source reader refreshes when parsing completes between its requests", async ({ page }) => {
  await openWorkspace(page);
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) }).click();
  await navigateProjectSection(page, "Sources");
  let documentReads = 0;
  let spanReads = 0;
  await page.route("**/api/v1/projects/*/documents/*", async route => {
    const response = await route.fetch();
    const body = await response.json();
    if (++documentReads === 1) body.versions[0].status = "processing";
    await route.fulfill({ response, json: body });
  });
  await page.route("**/api/v1/projects/*/versions/*/spans?*", async route => {
    const response = await route.fetch();
    const body = await response.json();
    if (++spanReads === 1) { body.items = []; body.total = 0; }
    await route.fulfill({ response, json: body });
  });
  // The job endpoint already reports completion, while the earlier reads are stale.
  await page.getByRole("link", { name: "Synthetic currency scope", exact: true }).click();
  await expect(page.getByText("Checkout accepts USD payments only.", { exact: true })).toBeVisible({ timeout: 10_000 });
  expect(documentReads).toBeGreaterThan(1);
  expect(spanReads).toBeGreaterThan(1);
});

test("source parser failure displays its error and retry action", async ({ page }) => {
  await openWorkspace(page);
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) }).click();
  await navigateProjectSection(page, "Sources");
  await page.route("**/api/v1/projects/*/documents/*", async route => {
    const response = await route.fetch();
    const body = await response.json();
    body.versions = body.versions.map((version: { status: string }) => ({ ...version, status: "failed" }));
    await route.fulfill({ response, json: body });
  });
  await page.route("**/api/v1/projects/*/versions/*/job", async route => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({
      response,
      json: { ...body, status: "failed", error: "Synthetic parser failure." },
    });
  });

  await page.getByRole("link", { name: "Synthetic currency scope", exact: true }).click();
  await expect(page.getByText("Synthetic parser failure.", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry parsing", exact: true })).toBeVisible();
});

test("scope, impact, and commercial assessments persist through provider explanations and reload", async ({ page }) => {
  await openWorkspace(page, "admin");
  const session = await (await page.request.get("/api/v1/auth/me")).json();
  const headers = {"x-csrf-token": session.csrf_token, origin: new URL(page.url()).origin};
  const created = await page.request.post("/api/v1/projects", {
    headers: {...headers, "Idempotency-Key": crypto.randomUUID()}, data: {name: "Currency scope acceptance"},
  });
  expect(created.status()).toBe(201);
  const project = await created.json();
  const source = await page.request.post(`/api/v1/projects/${project.id}/documents/manual`, {
    headers: {...headers, "Idempotency-Key": crypto.randomUUID()},
    data: {title: "Synthetic currency scope", text: "Checkout accepts USD payments only."},
  });
  expect(source.status()).toBe(201);
  const version = await source.json();
  await expect.poll(async () => (await (await page.request.get(`/api/v1/projects/${project.id}/versions/${version.version_id}/spans`)).json()).items.length).toBe(1);
  await page.goto(`/projects/${project.id}`);
  await enableExternalAi(page);
  await navigateProjectSection(page, "Agreed scope");
  await page.getByRole("button", { name: "Create draft", exact: true }).click();
  await page.getByLabel("Title", { exact: true }).fill("Currency restriction");
  await page.getByLabel("Requirement", { exact: true }).fill("Checkout accepts USD payments only.");
  await page.getByLabel("Document version").selectOption({ label: "Synthetic currency scope · v1" });
  await expect(page.getByLabel("Source passage").locator("option")).toHaveCount(2);
  await page.getByLabel("Source passage").selectOption({ index: 1 });
  await expect(page.getByLabel("Exact quote")).toHaveValue("Checkout accepts USD payments only.");
  await page.getByRole("button", { name: "Save draft", exact: true }).click();
  await expect(page.getByText("Draft saved for review.", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await page.getByLabel("Include this revision in the next approved scope version").check();
  const keys: string[] = [];
  await page.route("**/baselines", async route => {
    if (route.request().method() !== "POST") return route.continue();
    keys.push(route.request().headers()["idempotency-key"]);
    const response = await route.fetch();
    expect(response.status()).toBe(201);
    if (keys.length === 1) return route.abort("failed");
    return route.fulfill({ response });
  });
  await page.getByRole("button", { name: "Publish approved scope", exact: true }).click();
  await expect(page.locator(".alert").first()).toBeVisible();
  await page.getByRole("button", { name: "Publish approved scope", exact: true }).click();
  expect(keys[0]).toBe(keys[1]);
  await expect(page.getByText("Approved scope · Version 1 · 1 requirements", { exact: true })).toBeVisible();
  const laterSource = await page.request.post(
    `/api/v1/projects/${project.id}/documents/manual?document_id=${version.document_id}`,
    {
      headers: { ...headers, "Idempotency-Key": crypto.randomUUID() },
      data: { title: "Synthetic currency scope", text: "Checkout accepts CAD payments only." },
    },
  );
  expect(laterSource.status()).toBe(201);
  const laterVersion = await laterSource.json();
  expect(laterVersion.version_id).not.toBe(version.version_id);
  await expect.poll(async () => (
    await (await page.request.get(`/api/v1/projects/${project.id}/versions/${laterVersion.version_id}/spans`)).json()
  ).items.length).toBe(1);
  const citation = page.getByRole("link", { name: "Open cited source evidence", exact: true }).first();
  await expect(citation).toHaveAttribute("href", new RegExp(`/documents/${version.document_id}\\?version_id=${version.version_id}&span_id=`));
  const citationHref = await citation.getAttribute("href");
  const citationSpanId = new URL(citationHref!, "http://localhost").searchParams.get("span_id");
  expect(citationSpanId).toBeTruthy();
  await citation.click();
  await expect(page).toHaveURL(new RegExp(`/documents/${version.document_id}\\?.*#span-${citationSpanId}$`));
  await expect(page.getByLabel("Version")).toHaveValue(version.version_id);
  await expect(page.locator(`#span-${citationSpanId}`).getByText("Checkout accepts USD payments only.", { exact: true })).toBeVisible();
  await page.goto(`/projects/${project.id}/requirements`);
  await page.getByRole("button", { name: "Create revision", exact: true }).click();
  await page.getByLabel("Title", { exact: true }).fill("Updated currency wording");
  await page.getByRole("button", { name: "Save draft", exact: true }).click();
  await expect(page.getByText("v2 · Updated currency wording · draft", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Project overview", exact: true }).click();
  await navigateProjectSection(page, "Delivery evidence");
  await page.locator("details.delivery-tool-disclosure > summary").filter({ hasText: "Record delivery evidence" }).click();
  await page.getByLabel("External identifier").fill("TEST-USD");
  await page.getByRole("combobox", { name: "Kind", exact: true }).selectOption("test");
  await page.getByLabel("Title", { exact: true }).fill("USD checkout passes");
  await page.getByLabel("Status or test result").fill("pass");
  await page.getByLabel("Execution time", { exact: true }).fill("2026-10-19T10:00");
  await page.getByLabel("Test environment", { exact: true }).fill("staging / Chrome");
  await page.getByRole("button", { name: "Save artifact", exact: true }).click();
  const evidenceLibrary = page.locator("details.delivery-tool-disclosure").filter({ hasText: "Saved evidence library" });
  if (!(await evidenceLibrary.evaluate(element => (element as HTMLDetailsElement).open))) {
    await evidenceLibrary.locator(":scope > summary").click();
  }
  await expect(page.getByText("TEST-USD · USD checkout passes · pass", { exact: true })).toBeVisible();
  await page.getByText("TEST-USD · USD checkout passes · pass", { exact: true }).click();
  await expect(page.getByText(/staging \/ Chrome/).first()).toBeVisible();
  await page.getByLabel("Approved scope version").selectOption({ label: "Version 1" });
  await page.getByLabel("Artifact on current page").selectOption({ label: "TEST-USD · USD checkout passes" });
  await page.getByRole("button", { name: "Link evidence", exact: true }).click();
  await expect(page.getByText("USD checkout passes · proposed · inspected revision 1", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Accept", exact: true }).click();
  await expect(page.getByText("USD checkout passes · accepted · inspected revision 1", { exact: true })).toBeVisible();
  await page.getByText("Import delivery evidence (optional)", { exact: true }).click();
  await page.getByLabel("CSV file", { exact: true }).setInputFiles({ name: "tasks.csv", mimeType: "text/csv",
    buffer: Buffer.from("Ticket,title,description,status,requirement_id\nTASK-CSV,Imported checkout,USD delivery,done,REQ-001\n") });
  await page.getByText("Map custom CSV headers", { exact: true }).click();
  await page.getByLabel("CSV header for external_id", { exact: true }).fill("Ticket");
  await page.getByRole("button", { name: "Preview CSV", exact: true }).click();
  await expect(page.getByText("1 valid rows; 0 rejected rows.", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Confirm import", exact: true }).click();
  await expect(page.getByText("Accepted: 1; rejected: 0; changed: 1; unchanged: 0.", { exact: true })).toBeVisible();
  await expect(page.getByText("TASK-CSV · Imported checkout · done", { exact: true })).toBeVisible();
  await page.getByText("Imported checkout · proposed · inspected revision 1", { exact: true })
    .locator("..").getByLabel("Select for bulk review", { exact: true }).check();
  await page.getByRole("button", { name: "Accept selected links", exact: true }).click();
  await expect(page.getByText("Imported checkout · accepted · inspected revision 1", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Generate executive report", exact: true }).click();
  const downloadLink = page.getByRole("link", { name: "Download CSV", exact: true }).first();
  await expect(downloadLink).toBeVisible();
  const downloadResponse = await page.request.get((await downloadLink.getAttribute("href"))!);
  expect(downloadResponse.status()).toBe(200);
  expect(await downloadResponse.text()).toContain("Checkout accepts USD payments only.");
  await page.getByRole("link", { name: "Project overview", exact: true }).click();
  await navigateProjectSection(page, "Change requests");
  await page.getByText("Specialist tools", { exact: true }).click();
  await page.getByText("Advanced: synthetic demonstration", { exact: true }).click();
  await page.getByRole("combobox", { name: "Approved scope to replay", exact: true }).selectOption({ label: "Version 1" });
  await page.getByRole("button", { name: "Replay synthetic fixture", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Conflicts with agreed scope", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Confirm proposal", exact: true }).click();
  await expect(page.getByText("Confirmed by reviewer", { exact: true })).toBeVisible();
  await page.getByText("Delivery impact & manager assessment", {exact:true}).click();
  await expect(page.getByText("AI impact interpretation status: not_requested")).toBeVisible();
  await page.getByRole("button", { name: "Generate AI impact interpretation", exact: true }).click();
  await expect(page.getByText("Synthetic AI interpretation of recorded task dependencies.")).toBeVisible({
    timeout: 20_000,
  });
  await page.getByText("Commercial exposure", {exact:true}).click();
  await page.getByLabel("Estimated additional hours", {exact:true}).fill("10");
  await page.getByLabel("Approved change fee", {exact:true}).fill("700");
  await page.getByLabel("Calculation assumptions", {exact:true}).fill("Synthetic estimate for browser verification");
  await page.getByRole("button", {name:"Save commercial assessment", exact:true}).click();
  await expect(page.getByLabel("Estimated additional hours", {exact:true})).toHaveValue(/^10(?:\.00)?$/);
  await page.getByRole("button", {name:"Generate AI explanation", exact:true}).click();
  await expect(page.getByText("Synthetic AI explanation of the recorded deterministic values.", {exact:false})).toBeVisible({
    timeout: 20_000,
  });
  await page.reload();
  await page.getByText("Delivery impact & manager assessment", {exact:true}).click();
  await expect(page.getByText("Synthetic AI interpretation of recorded task dependencies.")).toBeVisible();
  await page.getByText("Commercial exposure", {exact:true}).click();
  await expect(page.getByLabel("Estimated additional hours", {exact:true})).toHaveValue(/^10(?:\.00)?$/);
  await expect(page.getByText("Synthetic AI explanation of the recorded deterministic values.", {exact:false})).toBeVisible();
  await page.getByRole("link", { name: "Project overview", exact: true }).click();
  await navigateProjectSection(page, "Agreed scope");
  await expect(page.getByText("v1 · Currency restriction · approved", { exact: true })).toBeVisible();
  await expect(page.getByText("Approved scope · Version 1 · 1 requirements", { exact: true })).toHaveCount(1);
  await page.reload();
  await expect(page.getByText("v2 · Updated currency wording · draft", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Split into drafts", exact: true }).click();
  const childDrafts = page.getByRole("group", { name: /Child draft/ });
  await expect(childDrafts).toHaveCount(2);
  await childDrafts.nth(0).getByLabel("Title", { exact: true }).fill("Currency restriction detail");
  await childDrafts.nth(0).getByLabel("Requirement", { exact: true }).fill("Checkout supports USD only.");
  await childDrafts.nth(1).getByLabel("Title", { exact: true }).fill("Currency validation detail");
  await childDrafts.nth(1).getByLabel("Requirement", { exact: true }).fill("Unsupported currencies are rejected.");
  await expect(childDrafts.nth(0).getByLabel("Exact quote")).toHaveValue("Checkout accepts USD payments only.");
  await page.getByRole("button", { name: "Create split drafts", exact: true }).click();
  await expect(page.getByText("Requirement split into source-grounded drafts.", { exact: true })).toBeVisible();
  const lineageSummaries = page.getByText("Requirement lineage", { exact: true });
  await expect(lineageSummaries).toHaveCount(3);
  for (let index = 0; index < 3; index += 1) await lineageSummaries.nth(index).click();
  await expect(page.getByText("split: REQ-001 → REQ-002", { exact: true })).toHaveCount(2);
  await expect(page.getByText("split: REQ-001 → REQ-003", { exact: true })).toHaveCount(2);
  await page.getByRole("link", { name: "Project overview", exact: true }).click();
  await navigateProjectSection(page, "Delivery evidence");
  await page.getByLabel("Approved scope version").selectOption({ label: "Version 1" });
  await page.getByText("Customize report findings (optional)", { exact: true }).click();
  await page.getByRole("group", { name: "Filter report findings" }).getByRole("checkbox", { name: "Conflicts with agreed scope" }).check();
  await page.getByRole("checkbox", { name: "Confirmed by reviewer", exact: true }).check();
  await page.getByRole("button", { name: "Generate executive report", exact: true }).click();
  await expect(page.getByRole("link", { name: "Download Markdown", exact: true }).first()).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test("reviewer can inspect requirements but cannot create or publish", async ({ page }) => {
  await openWorkspace(page, "reviewer");
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) }).click();
  await navigateProjectSection(page, "Agreed scope");
  await expect(page.getByRole("heading", { name: "Approved scope versions" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Create draft", exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Publish approved scope", exact: true })).toHaveCount(0);
});

test("background extraction creates cited drafts for human review", async ({ page }) => {
  await openWorkspace(page, "admin");
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) }).click();
  await enableExternalAi(page);
  await navigateProjectSection(page, "Agreed scope");
  await page.getByText("Collect requirements", { exact: true }).click();
  await page.getByLabel("Source for extraction").selectOption({ label: "Synthetic currency scope · v1" });
  await page.getByRole("button", { name: "Extract drafts", exact: true }).click();
  await expect(page.getByText("1 drafts saved for review.", { exact: true })).toBeVisible();
  await expect(page.getByText("v1 · Extracted currency proposal · draft", { exact: true })).toBeVisible();
  await expect(page.getByText("Type: Functional", { exact: true }).last()).toBeVisible();
  await expect(page.getByText("Acceptance criteria: Checkout accepts USD only.", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("v1 · Extracted currency proposal · draft", { exact: true })).toBeVisible();
  await expect(page.getByText("Acceptance criteria: Checkout accepts USD only.", { exact: true })).toBeVisible();
});

test("failed extraction retry preserves its idempotency key after a lost response", async ({ page }) => {
  await openWorkspace(page, "admin");
  const projectLink = page.getByRole("link").filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) });
  const projectUrl = await projectLink.getAttribute("href");
  await projectLink.click();
  await enableExternalAi(page);
  await navigateProjectSection(page, "Sources");
  await page.getByLabel("Document title", { exact: true }).fill("Unsupported extraction fixture");
  await page.getByLabel("Source file").setInputFiles({
    name: "unsupported.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("This source is outside the deterministic extraction fixture."),
  });
  await page.getByRole("button", { name: "Upload source", exact: true }).click();
  await page.getByRole("link", { name: "Unsupported extraction fixture", exact: true }).click();
  await expect(page.getByText("This source is outside the deterministic extraction fixture.", { exact: true })).toBeVisible();
  await page.goto(projectUrl!);
  await navigateProjectSection(page, "Agreed scope");

  const retryKeys: string[] = [];
  const observedAttempts: number[] = [];
  await page.route("**/operations?page=1&kind=extraction", async route => {
    const response = await route.fetch();
    if (response.ok()) {
      const rows = await response.json() as { status: string; attempts: number }[];
      observedAttempts.push(...rows.filter(row => row.status === "failed").map(row => row.attempts));
    }
    await route.fulfill({ response });
  });
  await page.route("**/operations/*/retry", async route => {
    retryKeys.push(route.request().headers()["idempotency-key"]);
    if (retryKeys.length === 1) return route.abort("failed");
    await route.continue();
  });

  await page.getByText("Collect requirements", { exact: true }).click();
  await page.getByLabel("Source for extraction").selectOption({ label: "Unsupported extraction fixture · v1" });
  await page.getByRole("button", { name: "Extract drafts", exact: true }).click();
  await expect(page.getByRole("button", { name: "Retry failed extraction", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Retry failed extraction", exact: true }).click();
  await expect(page.getByText("Failed to fetch", { exact: false }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry failed extraction", exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Retry failed extraction", exact: true }).click();
  await expect.poll(() => retryKeys.length).toBe(2);
  await expect.poll(() => observedAttempts.includes(2)).toBe(true);
  expect(retryKeys[0]).toBeTruthy();
  expect(retryKeys[1]).toBe(retryKeys[0]);
});

test("queued change analysis saves grounded findings for review", async ({ page }) => {
  await openWorkspace(page, "admin");
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) }).click();
  await enableExternalAi(page);
  await navigateProjectSection(page, "Change requests");
  await page.getByRole("combobox", { name: "Approved scope version", exact: true }).selectOption({ label: "Version 1" });
  await page.getByLabel("Change request", { exact: true }).fill("Add EUR and GBP checkout.");
  const queuedResponse = page.waitForResponse(response => response.request().method() === "POST" && response.url().endsWith("/analysis-jobs"));
  await page.getByRole("button", { name: "Queue change analysis", exact: true }).click();
  const queued = await queuedResponse;
  expect(queued.status()).toBe(202);
  const operation = await queued.json();
  const completedAnalysis = page.getByTestId(`analysis-operation-${operation.id}`);
  await expect(completedAnalysis.getByText("Analyzed 1 atomic request(s).", { exact: true })).toBeVisible();
  await expect(completedAnalysis.getByText("Synthetic grounded proposal for browser testing.", { exact: true })).toBeVisible();
  await completedAnalysis.getByText("Advanced: retrieved scope passages", { exact: true }).click();
  await expect(completedAnalysis.getByRole("heading", { name: "Retrieved baseline candidates" })).toBeVisible();
  await expect(completedAnalysis.getByText(/fused rank 1; lexical rank 1; semantic rank 1/)).toBeVisible();
  await expect(completedAnalysis.getByRole("heading", { name: "BM25-only results", exact: true })).toBeVisible();
  await expect(completedAnalysis.getByRole("heading", { name: "Vector similarity results", exact: true })).toBeVisible();
  await expect(completedAnalysis.getByRole("heading", { name: "Hybrid reciprocal-rank fusion results", exact: true })).toBeVisible();
  await completedAnalysis.getByText("Advanced: technical run details", { exact: true }).click();
  await completedAnalysis.getByText("Provider attempts, usage and failures", { exact: true }).first().click();
  await expect(completedAnalysis.getByText("Simulated AI inference using synthetic fixtures only. This is not a live model response.", { exact: true })).toBeVisible();
  await expect(completedAnalysis.getByText("Run configuration SHA-256:", { exact: false })).toBeVisible();
  await expect(completedAnalysis.getByText(/Semantic retrieval backend: python_exact_sqlite/)).toBeVisible();
  await expect(page.getByText(/Request evidence/).first()).toBeVisible();
  const projectOverviewHref = await page.getByRole("link", {
    name: "Project overview",
    exact: true,
  }).getAttribute("href");
  if (!projectOverviewHref) throw new Error("Project overview link is unavailable.");
  await page.goto(`${projectOverviewHref}/evaluation-lab`);
  await expect(page.getByRole("heading", {name:"AI Evaluation Lab", exact:true})).toBeVisible();
  await page.getByRole("combobox", {name:"Evaluation dataset", exact:true}).selectOption("clinic-v1");
  await expect(page.getByRole("combobox", {name:"Evaluation dataset", exact:true})).toHaveValue("clinic-v1");
  await expect(page.getByLabel(/I authorize sending the selected versioned synthetic evaluation fixture/)).toBeVisible();
  await page.getByRole("combobox", {name:"Classification evidence method", exact:true}).selectOption("lexical");
  await expect(page.getByRole("combobox", {name:"Configured completion model", exact:true})).not.toBeEmpty();
  await page.goto(`${projectOverviewHref}/analysis`);
  await page.reload();
  await expect(page.getByRole("article").filter({
    hasText: "Synthetic grounded proposal for browser testing.",
  }).first().getByRole("heading", {
    name: "Conflicts with agreed scope",
    exact: true,
  })).toBeVisible();
  await expect(completedAnalysis.getByText("Synthetic grounded proposal for browser testing.", {
    exact: true,
  })).toBeVisible();
});

test("non-actionable change note completes successfully without findings", async ({ page }) => {
  await openWorkspace(page, "admin");
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) }).click();
  await enableExternalAi(page);
  await navigateProjectSection(page, "Change requests");
  await page.getByRole("combobox", { name: "Approved scope version", exact: true }).selectOption({ label: "Version 1" });
  await page.getByLabel("Change request", { exact: true }).fill("Let's schedule a call next Tuesday.");
  await page.getByRole("button", { name: "Queue change analysis", exact: true }).click();
  await expect(page.getByText("No actionable software changes were identified.", { exact: true })).toBeVisible();
  await expect(page.getByText("Analysis completed successfully. No actionable software changes were identified.", { exact: true })).toBeVisible();
});

test("multi-action analysis displays successful and failed request segments", async ({ page }) => {
  await openWorkspace(page, "admin");
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) }).click();
  await enableExternalAi(page);
  await navigateProjectSection(page, "Change requests");
  await page.getByRole("combobox", { name: "Approved scope version", exact: true }).selectOption({ label: "Version 1" });
  await page.getByLabel("Change request", { exact: true }).fill("Add EUR and GBP checkout. Also allow guest checkout.");
  await page.getByRole("button", { name: "Queue change analysis", exact: true }).click();
  await expect(page.getByText("Analyzed 1 of 2 atomic requests.", { exact: true })).toBeVisible();
  const latestOperation = page.getByText("Analyzed 1 of 2 atomic requests.", {
    exact: true,
  }).first().locator("xpath=..");
  await expect(latestOperation).toContainText("Analyzed 1 of 2 atomic requests.");
  await expect(latestOperation.getByRole("heading", {name:"Request 1 · completed", exact:true})).toHaveCount(1);
  await expect(latestOperation.getByRole("heading", {name:"Request 2 · failed", exact:true})).toHaveCount(1);
  await expect(latestOperation.getByText("Provider output unavailable or invalid", {exact:true})).toBeVisible();
});

test("failed analysis retry preserves its idempotency key after a lost response", async ({ page }) => {
  await openWorkspace(page, "admin");
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) }).click();
  await enableExternalAi(page);
  const baselinesLoaded = page.waitForResponse(response =>
    response.request().method() === "GET" && response.url().includes("/baselines?page=1"),
  );
  await navigateProjectSection(page, "Agreed scope");
  await baselinesLoaded;
  const publishedBaselines = page.getByText(/Approved scope · Version \d+ · 1 requirements/);
  const previousBaselineCount = await publishedBaselines.count();
  await page.getByRole("button", { name: "Create draft", exact: true }).click();
  await page.getByLabel("Title", { exact: true }).fill("Retry workflow scope");
  await page.getByLabel("Requirement", { exact: true }).fill("Checkout accepts USD payments only.");
  await page.getByLabel("Document version").selectOption({ label: "Synthetic currency scope · v1" });
  await page.getByLabel("Source passage").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Save draft", exact: true }).click();
  await expect(page.getByText("Draft saved for review.", { exact: true })).toBeVisible();
  const retryDraft = page.getByText("v1 · Retry workflow scope · draft", { exact: true })
    .locator("xpath=ancestor::section[contains(@class, 'panel')][1]");
  await retryDraft.getByRole("button", { name: "Approve", exact: true }).click();
  const approvedRetry = page.getByText("v1 · Retry workflow scope · approved", { exact: true })
    .locator("xpath=ancestor::section[contains(@class, 'panel')][1]");
  await expect(approvedRetry).toBeVisible();
  await approvedRetry.getByLabel("Include this revision in the next approved scope version").check();
  await page.getByRole("button", { name: "Publish approved scope", exact: true }).click();
  await expect(page.getByText("Approved scope published.", { exact: true })).toBeVisible();
  await expect.poll(() => publishedBaselines.count()).toBe(previousBaselineCount + 1);
  const latestBaseline = await publishedBaselines.first().innerText();
  const baselineNumber = latestBaseline.match(/Version (\d+)/)?.[1];
  expect(baselineNumber).toBeTruthy();
  await page.getByRole("link", { name: "Project overview", exact: true }).click();
  await navigateProjectSection(page, "Change requests");

  const retryRequests: { key: string | undefined; url: string }[] = [];
  await page.route("**/operations/*/retry", async route => {
    retryRequests.push({
      key: route.request().headers()["idempotency-key"],
      url: route.request().url(),
    });
    if (retryRequests.length === 1) return route.abort("failed");
    await route.continue();
  });

  await page.getByRole("combobox", { name: "Approved scope version", exact: true }).selectOption({ label: `Version ${baselineNumber}` });
  await page.getByLabel("Change request", { exact: true }).fill("Unsupported synthetic request.");
  const queuedResponse = page.waitForResponse(response =>
    response.request().method() === "POST" && response.url().endsWith("/analysis-jobs"),
  );
  await page.getByRole("button", { name: "Queue change analysis", exact: true }).click();
  const queuedOperation = await (await queuedResponse).json() as { id: string };
  const projectPath = new URL(page.url()).pathname.replace(/\/analysis$/, "");
  const operationUrl = `/api/v1${projectPath}/operations/${queuedOperation.id}`;
  const operationCard = page.getByTestId(`analysis-operation-${queuedOperation.id}`);
  const retryButton = operationCard.getByRole("button", {
    name: "Retry failed analysis",
    exact: true,
  });
  await expect(retryButton).toBeVisible();
  await retryButton.click();
  await expect(page.getByText("Failed to fetch", { exact: false }).first()).toBeVisible();
  await expect(retryButton).toBeVisible();

  await retryButton.click();
  await expect.poll(() => retryRequests.length).toBe(2);
  await expect.poll(async () => {
    const response = await page.request.get(operationUrl);
    if (!response.ok()) return null;
    return (await response.json() as { attempts: number }).attempts;
  }, {timeout:10_000}).toBe(2);
  expect(retryRequests[0].key).toBeTruthy();
  expect(retryRequests[1].key).toBe(retryRequests[0].key);
  expect(retryRequests[1].url).toContain(`/operations/${queuedOperation.id}/retry`);
});


test("project progress guides a new manager and exposes every workflow destination", async ({ page }) => {
  await openWorkspace(page);
  await page.getByRole("button", { name: "New project", exact: true }).click();
  await page.getByLabel("Project name", { exact: true }).fill("Manager onboarding");
  await page.getByRole("button", { name: "Create project", exact: true }).click();
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "Manager onboarding", exact: true }) }).click();
  await expect(page.getByRole("heading", { name: "Add your project brief", exact: true })).toBeVisible();
  const health = page.locator(".project-health-grid");
  await expect(health).toContainText("Not confirmed yet");
  await expect(health).toContainText("Waiting for agreed scope");
  await expect(health).toContainText("Available after scope is confirmed");
  const workflow = page.getByRole("navigation", { name: "Project workflow", exact: true });
  await workflow.getByRole("link", { name: "Agreed scope", exact: true }).click();
  await expect(page).toHaveURL(/\/requirements$/);
  await expect(page.locator("#baselines")).toContainText("Each version is a saved agreement");
  await workflow.getByRole("link", { name: "Change requests", exact: true }).click();
  await expect(page).toHaveURL(/\/analysis$/);
  await workflow.getByRole("link", { name: "Reports", exact: false }).click();
  await expect(page).toHaveURL(/#reports$/);
  await expect(page.locator("#reports")).toContainText("Select an approved scope version");
  await page.getByRole("link", { name: "Prepare approved scope.", exact: true }).click();
  await expect(page).toHaveURL(/requirements#baselines$/);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await workflow.getByRole("link", { name: "Reports", exact: false }).focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#reports$/);
});
