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
    await expect(page.getByRole("heading", { name: "Waiting for a Super Admin to assign sources" })).toBeVisible();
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
    await page.route(`**/api/v1${base}/operations?kind=report`, route => route.fulfill({ json: [{
      id: "presentation-report", status: reportStatus, created_at: "2026-01-01T00:00:00Z",
    }] }));
    await page.route(`**/api/v1${base}/readiness`, async route => {
      if (failReadiness) return route.fulfill({ status: 503, json: { error: { message: "Temporary readiness failure" } } });
      const response = await route.fetch();
      const body = await response.json();
      await route.fulfill({ response, json: { ...body, workspace: { ...body.workspace, attention: recovery ? [{ id: "presentation-recovery", kind: "Recovery approval", title: "Recovery draft", status: "draft", href: `${base}/recovery` }] : [] }, document_count: 1, ready_documents: 1,
        requirement_count: 2, approved_requirements: 1, draft_requirements: 1 } });
    });
    await page.route(`**/api/v1${base}/baselines`, route => route.fulfill({ json: published
      ? [{ id: "presentation-baseline", number: 1, items: [] }] : [] }));
    await page.route(`**/api/v1${base}/overview?*`, route => route.fulfill({ json: {
      pending_findings: recovery ? 0 : 2, requirements: 1, missing_current_evidence: 1,
      stale_links: 0, accepted_current_evidence: 0,
    } }));
    await page.route(`**/api/v1${base}/risks?*`, route => route.fulfill({ json: [] }));
    await page.goto(base);
    const next = page.locator(".next-action");
    await expect(next.getByRole("heading", { name: role === "lead" ? "Publish the agreed scope" : "Awaiting baseline publication" })).toBeVisible();
    await expect(page.getByText("Ready to publish", { exact: true })).toBeVisible();
    published = true;
    await page.reload();
    await expect(page.getByText("The latest report was cancelled. Open reports to create a new snapshot.")).toBeVisible();
    reportStatus = "running";
    await page.reload();
    await expect(page.getByText("The latest report was cancelled. Open reports to create a new snapshot.")).toHaveCount(0);
    await expect(next.getByRole("heading", { name: role === "lead" ? "Review proposed changes" : "Inspect proposed changes" })).toBeVisible();
    await expect(next.getByRole("link")).toHaveAttribute("href", `${base}/analysis#findings`);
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
    await page.setViewportSize({ width: 390, height: 844 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  });
}
