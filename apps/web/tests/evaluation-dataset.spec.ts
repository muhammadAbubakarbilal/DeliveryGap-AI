import { expect, test, type Page } from "@playwright/test";

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Projects", exact: true })).toBeVisible();
}

async function read<T>(page: Page, path: string): Promise<T> {
  const response = await page.request.get(path);
  expect(response.ok(), await response.text()).toBeTruthy();
  return (await response.json()) as T;
}

async function write<T>(
  page: Page,
  path: string,
  method: "POST" | "PATCH",
  body: object,
): Promise<T> {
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

test("fresh project can author and freeze a human evaluation dataset", async ({ page }) => {
  await signIn(page);

  const projectName = `Evaluation dataset acceptance ${crypto.randomUUID().slice(0, 8)}`;
  const project = await write<{ id: string }>(
    page,
    "/api/v1/projects",
    "POST",
    { name: projectName, description: "Disposable browser acceptance project." },
  );
  const base = `/api/v1/projects/${project.id}`;

  const upload = await write<{
    document_id: string;
    version_id: string;
    job_id: string;
  }>(
    page,
    `${base}/documents/manual`,
    "POST",
    {
      title: "USD checkout agreement",
      kind: "scope",
      text: "REQ-001: The checkout service accepts USD payments only.",
    },
  );

  let spanId = "";
  for (let attempt = 0; attempt < 50 && !spanId; attempt++) {
    await page.waitForTimeout(100);
    const spans = await read<{
      items: Array<{ id: string; text: string }>;
    }>(page, `${base}/versions/${upload.version_id}/spans?page=1`);
    spanId = spans.items.find(item =>
      item.text.includes("The checkout service accepts USD payments only.")
    )?.id ?? "";
  }
  expect(spanId).not.toBe("");

  const requirement = await write<{
    id: string;
    versions: Array<{ id: string; status: string }>;
  }>(
    page,
    `${base}/requirements`,
    "POST",
    {
      code: "REQ-001",
      title: "Single-currency checkout",
      content: "The checkout service accepts USD payments only.",
      kind: "functional",
      acceptance_criteria: "Checkout rejects unsupported currencies.",
      source_version_id: upload.version_id,
      source_span_id: spanId,
      source_quote: "The checkout service accepts USD payments only.",
    },
  );

  await write(
    page,
    `${base}/requirements/${requirement.id}/approve`,
    "POST",
    { expected_version: 1 },
  );

  const baseline = await write<{ id: string }>(
    page,
    `${base}/baselines`,
    "POST",
    { requirement_version_ids: [requirement.versions[0].id] },
  );

  await write(
    page,
    `${base}/manual-analysis`,
    "POST",
    {
      baseline_id: baseline.id,
      input_text: "Add EUR checkout support.",
      classification: "CONFLICT",
      summary: "EUR checkout conflicts with the approved USD-only requirement.",
      requirement_version_id: requirement.versions[0].id,
      evidence_quote: "The checkout service accepts USD payments only.",
    },
  );

  await page.goto(`/projects/${project.id}/evaluation-lab`);
  await expect(
    page.getByRole("heading", { name: "Human evaluation review", exact: true }),
  ).toBeVisible({ timeout: 15000 });
  await expect(
    page.getByRole("heading", { name: "AI Evaluation Lab", exact: true }),
  ).toBeVisible({ timeout: 15000 });
  await expect(
    page.getByText("A project lead must enable external AI processing", { exact: false }),
  ).toBeVisible();

  const dataset = await write<{
    id: string;
    versions: Array<{ id: string; status: string }>;
  }>(
    page,
    `${base}/evaluation-datasets`,
    "POST",
    {
      name: "Fresh project review labels",
      baseline_id: baseline.id,
      split: "development",
      held_out_of: [],
    },
  );

  const version = await write<{
    id: string;
    status: string;
  }>(
    page,
    `${base}/evaluation-datasets/${dataset.id}/cases`,
    "POST",
    {
      input_text: "Add EUR checkout support.",
      review_rationale: "EUR support conflicts with the published USD-only requirement.",
      classification_reviewed: true,
      relevance_reviewed: true,
      case_tags: ["conflict"],
      expected_class: "CONFLICT",
      relevant_requirement_version_ids: [requirement.versions[0].id],
    },
  );

  const frozen = await write<{ status: string }>(
    page,
    `${base}/evaluation-datasets/${dataset.id}/versions/${version.id}/freeze`,
    "POST",
    {},
  );
  expect(frozen.status).toBe("frozen");

  const catalog = await read<{
    datasets: Array<{ id: string; kind?: string; review_status: string }>;
  }>(page, `${base}/evaluation-catalog`);
  expect(catalog.datasets.some(item => item.kind === "project" && item.review_status === "human_reviewed")).toBeTruthy();
});
