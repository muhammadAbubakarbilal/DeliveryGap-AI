import { expect, test } from "@playwright/test";

for (const role of ["lead", "member", "reviewer"] as const) {
  test(`project guidance respects ${role} access and published scope`, async ({ page, baseURL }) => {
    const origin = new URL(baseURL!).origin;
    const login = async (email: string) => {
      const response = await page.request.post("/api/v1/auth/login", {
        headers: { origin }, data: { email, password: "smoke-only-password" },
      });
      expect(response.status()).toBe(200);
      return response.json();
    };
    const admin = await login("admin@example.com");
    const headers = { origin, "x-csrf-token": admin.csrf_token };
    const created = await page.request.post("/api/v1/projects", {
      headers: { ...headers, "Idempotency-Key": crypto.randomUUID() },
      data: { name: `Guidance for ${role}` },
    });
    expect(created.status()).toBe(201);
    const project = await created.json();
    const base = `/projects/${project.id}`;
    expect((await page.request.post(`/api/v1${base}/members`, {
      headers, data: { email: "reviewer@example.com", role },
    })).status()).toBe(201);
    const member = await login("reviewer@example.com");
    await page.goto(base);
    await expect(page.getByRole("heading", {
      name: role === "reviewer" ? "Waiting for a project member to add sources" : "Add your project brief",
    })).toBeVisible();
    await page.goto(`${base}/integrations`);
    await expect(page.getByText(/Only a workspace Super Admin can connect/)).toBeVisible();
    await expect(page.getByRole("button", { name: /Connect Jira|Connect Google Drive|Browse Jira|Browse Drive/ })).toHaveCount(0);
    for (const provider of ["jira", "drive"]) {
      const denied = await page.request.post(`/api/v1${base}/integrations/${provider}/authorize`, {
        headers: { origin, "x-csrf-token": member.csrf_token },
        data: { share_selected_copies_with_project: true },
      });
      expect(denied.status()).toBe(403);
    }

    // Controlled read models test recommendation presentation. Login, role and
    // denied integration commands above use the real API and disposable data.
    let published = false;
    let failReadiness = false;
    let recovery = false;
    let reportStatus = "cancelled";
    let riskScenario: "open" | "clear" = "open";
    let sourceScenario: "unassigned" | "unsynchronized" | "failed" | "partial" | "synchronized" = "unassigned";
    await page.route(`**/api/v1${base}/integrations`, route => route.fulfill({ json: sourceScenario === "unassigned" ? [] : [
      { id: "jira-connection", provider: "jira", status: "connected", remote_project_name: "Assigned Jira", remote_project_key: "DEMO" },
      { id: "drive-connection", provider: "drive", status: "connected" },
    ] }));
    await page.route(`**/api/v1${base}/operations?kind=report`, route => route.fulfill({ json: [{
      id: "presentation-report", status: reportStatus, created_at: "2026-01-01T00:00:00Z",
    }] }));
    await page.route(`**/api/v1${base}/readiness`, async route => {
      if (failReadiness) return route.fulfill({ status: 503, json: { error: { message: "Temporary readiness failure" } } });
      const response = await route.fetch();
      const body = await response.json();
      const integrations = body.integrations.map((integration: { provider: string; [key: string]: unknown }) => sourceScenario === "unassigned" ? integration : ({
        ...integration,
        status: "connected",
        assigned: true,
        selected_sources: sourceScenario === "partial" ? 2 : 1,
        synced_sources: sourceScenario === "synchronized" ? 1 : sourceScenario === "partial" ? 1 : 0,
        failed_sources: sourceScenario === "failed" && integration.provider === "jira" ? 1 : 0,
        last_sync_at: sourceScenario === "synchronized" ? "2026-01-02T00:00:00Z" : null,
        last_error: sourceScenario === "failed" && integration.provider === "jira" ? "Jira synchronization failed." : null,
      }));
      await route.fulfill({ response, json: { ...body, integrations, workspace: { ...body.workspace, attention: recovery ? [{ id: "presentation-recovery", kind: "Recovery approval", title: "Recovery draft", status: "draft", href: `${base}/recovery` }] : [] }, document_count: 1, ready_documents: 1,
        requirement_count: 2, approved_requirements: 1, draft_requirements: 1 } });
    });
    await page.route(`**/api/v1${base}/baselines`, route => route.fulfill({ json: published
      ? [{ id: "presentation-baseline", number: 1, items: [] }] : [] }));
    await page.route(`**/api/v1${base}/overview?*`, route => route.fulfill({ json: {
      pending_findings: recovery ? 0 : 2, requirements: 1, missing_current_evidence: 1,
      stale_links: 0, accepted_current_evidence: 0,
    } }));
    await page.route(`**/api/v1${base}/risks?*`, route => route.fulfill({ json: riskScenario === "open" ? [{
      id: "presentation-risk", baseline_id: "presentation-baseline", fingerprint: "risk-1", kind: "evidence_gap", severity: "high",
      title: "Checkout evidence needs confirmation", explanation: "No accepted current evidence is linked to this requirement.",
      record_ids: [], suggested_action: "Ask the project team to review current evidence.", provenance: "controlled presentation fixture",
      ai_explanation: null, ai_explanation_status: "not_requested", ai_generation_warning: null, ai_operation_id: null,
      status: "open", revision: 1, reviewed_by: null, reviewed_at: null, detected_at: "2026-01-01T00:00:00Z",
    }] : [] }));
    await page.goto(base);
    const next = page.locator(".next-action");
    await expect(next.getByRole("heading", { name: role === "lead" ? "Publish the agreed scope" : "Awaiting baseline publication" })).toBeVisible();
    await page.getByText("View the full project checklist", { exact: true }).click();
    await expect(page.getByText("Ready to publish", { exact: true })).toBeVisible();
    published = true;
    await page.reload();
    await expect(page.locator("[aria-labelledby=current-attention-heading]").getByText("The latest report was cancelled. Open reports to create a new snapshot.", { exact: true })).toBeVisible();
    reportStatus = "running";
    await page.reload();
    await expect(page.getByText("The latest report was cancelled. Open reports to create a new snapshot.", { exact: true })).toHaveCount(0);
    await expect(next.getByRole("heading", { name: role === "lead" ? "Review proposed changes" : "Inspect proposed changes" })).toBeVisible();
    await expect(next.getByRole("link")).toHaveAttribute("href", `${base}/analysis#findings`);
    await expect(page.getByText("Checkout evidence needs confirmation", { exact: true })).toBeVisible();
    await expect(page.getByRole("progressbar", { name: "Accepted current evidence coverage" })).toBeVisible();
    await expect(page.locator(".risk-summary")).toContainText("Open");
    riskScenario = "clear";
    await page.reload();
    await expect(page.getByText("No open risks are recorded for the current baseline.", { exact: true })).toBeVisible();
    riskScenario = "open";
    recovery = true;
    await page.reload();
    await expect(next.getByRole("heading", { name: role === "lead" ? "Review recovery proposal" : "Awaiting recovery approval" })).toBeVisible();
    await expect(next.getByRole("link")).toHaveAttribute("href", `${base}/recovery`);
    failReadiness = true;
    await page.reload();
    await expect(page.locator("main").getByRole("alert")).toContainText("Temporary readiness failure");
    failReadiness = false;
    await page.getByRole("button", { name: "Retry progress" }).click();
    await expect(next).toBeVisible();
    if (role === "member") {
      sourceScenario = "unsynchronized";
      await page.reload();
      await expect(page.locator(".source-row").filter({ hasText: "Jira" })).toContainText("Assigned Jira (DEMO)");
      const driveSourceStatus = page.locator(".source-row").filter({ hasText: "Google Drive" });
      await expect(driveSourceStatus).toContainText("Assigned Google Drive documents: 1");
      await expect(page.getByText("Assigned, not synchronized", { exact: true })).toHaveCount(2);
      sourceScenario = "failed";
      await page.reload();
      await expect(page.getByText("1 source failed", { exact: true })).toBeVisible();
      await expect(page.locator(".source-row").filter({ hasText: "Jira" }).getByText("Jira synchronization failed.", { exact: true })).toBeVisible();
      sourceScenario = "partial";
      await page.reload();
      await expect(page.getByText("Partially synchronized", { exact: true })).toHaveCount(2);
      await expect(page.locator(".source-row").filter({ hasText: "Jira" })).toContainText("1 of 2 assigned sources synchronized");
      sourceScenario = "synchronized";
      await page.reload();
      await expect(page.getByText("Synchronized", { exact: true })).toHaveCount(2);
      await expect(page.getByText(/Last update/).first()).toBeVisible();
      await expect(page.getByRole("link", { name: "Manage source assignments" })).toHaveCount(0);
    }
    await page.route(`**/api/v1${base}/analysis?page=1`, route => route.fulfill({ json: [{
      id: "presentation-run", baseline_id: "presentation-baseline", status: "completed", created_at: "2026-01-03T00:00:00Z",
      provider: "manual", outcome: "completed", warning: "Controlled test proposal.", input_text: "Change request.",
      findings: [{ id: "presentation-finding", classification: "CONFLICT", summary: "The request conflicts with approved scope.",
        requirement_version_id: null, evidence_quote: null, input_quote: null, request_index: null, input_span_start: null,
        input_span_end: null, review_status: "pending", revision: 1 }],
    }] }));
    await page.route(`**/api/v1${base}/baselines/presentation-baseline/citations`, route => route.fulfill({ json: [] }));
    await page.goto(`${base}/analysis`);
    await expect(page.getByRole("heading", { name: "Decisions needing review" })).toBeVisible();
    await expect(page.getByText("What was requested", { exact: true })).toBeVisible();
    const changeStatus = page.getByRole("region", { name: "Change review status" });
    await expect(changeStatus).toContainText("Pending decisions");
    await expect(changeStatus).toContainText("Finding proposals");
    await expect(page.getByRole("button", { name: "Confirm proposal", exact: true })).toHaveCount(role === "lead" ? 1 : 0);
    if (role !== "lead") await expect(page.getByText(/A project lead or Super Admin must record this decision/)).toBeVisible();
    await page.setViewportSize({ width: 390, height: 844 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.setViewportSize({ width: 768, height: 1024 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.setViewportSize({ width: 1024, height: 768 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  });
}
