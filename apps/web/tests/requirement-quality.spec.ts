import { expect, test, type Page } from "@playwright/test";

async function navigateProjectSection(page: Page, name: string) {
  const workflow = page.getByRole("navigation", { name: "Project workflow", exact: true });
  const link = workflow.getByRole("link", { name, exact: true });
  if (!(await link.isVisible())) await page.getByText("More project tools", { exact: true }).click();
  await link.click();
}

test("requirement quality review and AI executive report persist, reload, and retain provenance", async ({ page, baseURL }) => {
  const login = await page.request.post("/api/v1/auth/login", {
    headers: { origin: new URL(baseURL ?? "http://127.0.0.1:3100").origin },
    data: { email: "admin@example.com", password: "smoke-only-password" },
  });
  expect(login.status()).toBe(200);
  const cookies = (await page.request.storageState()).cookies;
  await page.context().addCookies(cookies);
  await page.goto("/projects");
  await page.getByRole("button", { name: "New project", exact: true }).click();
  await page.getByLabel("Project name", { exact: true }).fill("Requirement quality acceptance");
  await page.getByRole("button", { name: "Create project", exact: true }).click();
  await page.getByRole("link").filter({
    has: page.getByRole("heading", { name: "Requirement quality acceptance", exact: true }),
  }).click();
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  const consentEnabled = page.getByText("External AI processing is enabled for this project.", { exact: true });
  if (!(await consentEnabled.count())) {
    await page.getByRole("button", { name: "Enable external AI processing", exact: true }).click();
  }
  await expect(consentEnabled).toBeVisible();
  await navigateProjectSection(page, "Sources");
  await page.getByLabel("Enter manual text instead").check();
  await page.getByLabel("Document title", { exact: true }).fill("Requirement quality source");
  await page.getByLabel("Manually authored text").fill("Checkout accepts USD payments only.");
  await page.getByRole("button", { name: "Save manual source" }).click();
  await page.getByRole("link", { name: "Requirement quality source", exact: true }).click();
  await expect(page.getByText("Checkout accepts USD payments only.", { exact: true })).toBeVisible();
  await navigateProjectSection(page, "Agreed scope");
  await page.getByRole("button", { name: "Create draft", exact: true }).click();
  await page.getByLabel("Title", { exact: true }).fill("Checkout currency");
  await page.getByLabel("Requirement", { exact: true }).fill("Checkout accepts USD payments only.");
  await page.getByLabel("Document version").selectOption({ label: "Requirement quality source · v1" });
  await page.getByLabel("Source passage").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Save draft", exact: true }).click();
  await expect(page.getByText("Draft saved for review.", { exact: true })).toBeVisible();

  await page.getByText("Specialist tool: requirement quality checks", { exact: true }).click();
  await page.getByRole("button", { name: "Analyze Requirement Quality", exact: true }).click();
  await expect(page.getByText("Requirement quality analysis queued.", { exact: true })).toBeVisible();
  const finding = page.getByText("The requirement does not specify an observable acceptance check.", { exact: true });
  await expect(finding).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("Checkout accepts USD payments only.", { exact: true }).last()).toBeVisible();
  await page.getByText("Provider execution details", { exact: true }).click();
  await expect(page.getByRole("region", {name: "Requirement quality", exact: true}).locator("pre")).toContainText("smoke-quality-fixture");
  await page.getByText("Provider attempts, usage and failures", { exact: true }).click();
  await expect(page.getByRole("cell", {name: "smoke-quality-fixture", exact: true})).toBeVisible();

  await page.reload();
  await expect(page.getByLabel("Requirement quality analysis history")).toBeVisible();
  await expect(finding).toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: "Accept finding", exact: true }).click();
  await expect(page.getByText("Quality finding accepted.", { exact: true })).toBeVisible();
  await expect(page.getByText("medium · accepted", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("medium · accepted", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await page.getByLabel("Include this revision in the next approved scope version").check();
  await page.getByRole("button", { name: "Publish approved scope", exact: true }).click();
  await expect(page.getByText("Approved scope published.", { exact: true })).toBeVisible();

  const projectId = new URL(page.url()).pathname.split("/")[2];
  await page.goto(`/projects/${projectId}/evidence#reports`);
  await page.getByLabel("Approved scope version", { exact: true }).selectOption({ label: "Version 1" });
  const generateReport = page.getByRole("button", { name: "Generate executive report", exact: true });
  await expect(generateReport).toBeEnabled();
  await generateReport.click();
  await expect(page.getByText("Revision 1 · Approved scope version 1", { exact: true })).toBeVisible({
    timeout: 20_000,
  });
  const savedReport = page.locator("article").filter({ hasText: "Revision 1 · Approved scope version 1" });
  await expect(savedReport.getByText("AI-generated", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("Revision 1 · Approved scope version 1", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Preview revision 1", exact: true }).click();
  await expect(page.locator("pre")).toContainText(
    "Review delivery evidence as the project progresses",
  );

  const history = await page.request.get(`/api/v1/projects/${projectId}/reports?page=1`);
  expect(history.status()).toBe(200);
  const [report] = (await history.json()) as Array<{ id: string }>;
  const reportDetail = await page.request.get(`/api/v1/projects/${projectId}/reports/${report.id}`);
  const persisted = await reportDetail.json();
  expect(persisted.executive_summary.generation_provenance.provider_observations[0].model).toBe(
    "smoke-executive-report-fixture",
  );
  const download = await page.request.get(
    `/api/v1/projects/${projectId}/reports/${report.id}/download?format=md`,
  );
  expect(download.status()).toBe(200);
  expect(await download.text()).toContain("## Executive summary");

  await page.goto(`/projects/${projectId}/risks`);
  await page.getByRole("button", { name: "Refresh risks", exact: true }).click();
  await page.getByRole("button", { name: "Generate AI interpretation", exact: true }).click();
  const riskCard = page
    .locator("article")
    .filter({ hasText: "Approved requirement has no accepted delivery evidence" });
  await expect(riskCard).toContainText(
    "Synthetic provider interpretation of the recorded risk signal.",
    { timeout: 20_000 },
  );
  await page.reload();
  await expect(riskCard).toContainText("Synthetic provider interpretation of the recorded risk signal.");
  const qualityHistory = await (await page.request.get(`/api/v1/projects/${projectId}/requirement-quality`)).json();
  const qualityRun = qualityHistory[0];
  let operationStatus = "cancelled";
  await page.route(`**/api/v1/projects/${projectId}/requirement-quality/${qualityRun.id}`, async route => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({ response, json: { ...body, status: "failed", error: "Generation cancelled; no further work will run for this request." } });
  });
  await page.route(`**/api/v1/projects/${projectId}/operations/${qualityRun.operation_id}`, route => route.fulfill({ json: { status: operationStatus } }));
  await page.goto(`/projects/${projectId}/requirements`);
  await expect(page.getByText("Generation cancelled; no further work will run for this request.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry quality analysis" })).toHaveCount(0);
  operationStatus = "failed";
  await page.reload();
  await expect(page.getByRole("button", { name: "Retry quality analysis" })).toBeVisible();
});
