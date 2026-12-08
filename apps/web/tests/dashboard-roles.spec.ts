import { randomUUID } from "node:crypto";
import { expect, test, type Page } from "@playwright/test";

type Project = { id: string; name: string; revision: number };
type UserRole = "lead" | "member" | "reviewer";

async function signIn(page: Page, email: string) {
  await page.goto("/login");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/projects$/);
}

async function csrfHeaders(page: Page) {
  const response = await page.request.get("/api/v1/auth/me");
  expect(response.ok()).toBe(true);
  const session = await response.json();
  return {
    origin: new URL(page.url()).origin,
    "x-csrf-token": session.csrf_token as string,
    "Idempotency-Key": randomUUID(),
  };
}

async function createProject(page: Page, name: string): Promise<Project> {
  const response = await page.request.post("/api/v1/projects", {
    headers: await csrfHeaders(page),
    data: { name, description: "Disposable role-isolation browser fixture." },
  });
  expect(response.status(), await response.text()).toBe(201);
  return response.json();
}

async function addRole(page: Page, projectId: string, email: string, role: UserRole) {
  const response = await page.request.post(`/api/v1/projects/${projectId}/members`, {
    headers: await csrfHeaders(page),
    data: { email, role },
  });
  expect(response.status(), await response.text()).toBe(201);
  return response.json() as Promise<{ user_id: string }>;
}

test("separate authenticated roles stay within disposable project assignments", async ({ page, browser }) => {
  test.setTimeout(120_000);
  await signIn(page, "admin@example.com");
  const adminDashboard = page.getByRole("navigation", { name: "Main navigation", exact: true });
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Platform overview", exact: true })).toBeVisible();
  await adminDashboard.getByText("Administration", { exact: true }).click();
  await expect(adminDashboard.getByRole("link", { name: "People & access", exact: true })).toBeVisible();
  const initialAdminData = await (await page.request.get("/api/v1/admin/dashboard")).json();

  const suffix = randomUUID();
  const projectA = await createProject(page, `Role isolation A ${suffix}`);
  const projectB = await createProject(page, `Role isolation B ${suffix}`);
  await addRole(page, projectA.id, "lead@example.com", "lead");
  await addRole(page, projectA.id, "member@example.com", "member");
  await addRole(page, projectA.id, "reviewer@example.com", "reviewer");

  const projectsResponse = await page.request.get("/api/v1/admin/dashboard");
  expect((await projectsResponse.json()).total_projects).toBe(initialAdminData.total_projects + 2);
  const adminProjectB = await page.request.get(`/api/v1/projects/${projectB.id}`);
  expect(adminProjectB.status()).toBe(200);
  await page.goto(`/projects/${projectA.id}#settings`);
  await expect(page.getByRole("heading", { name: "Project settings", exact: true })).toBeVisible();

  const leadPage = await browser.newPage();
  const memberPage = await browser.newPage();
  const reviewerPage = await browser.newPage();
  try {
    await signIn(leadPage, "lead@example.com");
    const leadNav = leadPage.getByRole("navigation", { name: "Main navigation", exact: true });
    await expect(leadNav.getByRole("link", { name: "Home", exact: true })).toBeVisible();
    await expect(leadNav.getByRole("link", { name: "Reviews", exact: true })).toBeVisible();
    await leadNav.getByText("Administration", { exact: true }).click();
    await expect(leadNav.getByRole("link", { name: "Project settings", exact: true })).toBeVisible();
    await leadPage.goto(`/projects/${projectA.id}#settings`);
    await expect(leadPage.getByRole("heading", { name: "Project settings", exact: true })).toBeVisible();
    await leadPage.goto("/dashboard");
    await expect(leadPage.getByRole("heading", { name: "Delivery overview", exact: true })).toBeVisible();
    const leadOverview = await (await leadPage.request.get("/api/v1/workspace/overview")).json();
    expect(leadOverview.project_count).toBe(1);
    expect(leadOverview.projects.map((project: Project) => project.id)).toEqual([projectA.id]);
    expect((await leadPage.request.get(`/api/v1/projects/${projectB.id}`)).status()).toBe(404);
    const leadTaskWrite = await leadPage.request.post(`/api/v1/projects/${projectB.id}/tasks`, {
      headers: await csrfHeaders(leadPage),
      data: { title: "Unauthorized task", estimated_days: 1 },
    });
    expect(leadTaskWrite.status()).toBe(404);
    expect((await leadPage.request.get(`/api/v1/projects/${projectA.id}/ai-inspector`)).status()).toBe(200);
    expect((await leadPage.request.get(`/api/v1/projects/${projectA.id}/evaluation-catalog`)).status()).toBe(200);
    const leadSourceSelection = await leadPage.request.put(
      `/api/v1/projects/${projectA.id}/integrations/drive/selection`,
      { headers: await csrfHeaders(leadPage), data: { file_ids: ["unauthorized-file"] } },
    );
    expect(leadSourceSelection.status()).toBe(403);

    await signIn(memberPage, "member@example.com");
    const memberNav = memberPage.getByRole("navigation", { name: "Main navigation", exact: true });
    await expect(memberNav.getByRole("link", { name: "Home", exact: true })).toBeVisible();
    await expect(memberNav.getByRole("link", { name: "Projects", exact: true })).toBeVisible();
    await expect(memberNav.getByRole("link", { name: "Reviews", exact: true })).toHaveCount(0);
    await memberPage.goto(`/projects/${projectA.id}#settings`);
    await expect(memberPage.getByRole("button", { name: "Settings", exact: true })).toHaveCount(0);
    await memberPage.goto("/dashboard");
    await expect(memberPage.getByRole("heading", { name: "My workspace", exact: true })).toBeVisible();
    const memberOverview = await (await memberPage.request.get("/api/v1/workspace/overview")).json();
    expect(memberOverview.project_count).toBe(1);
    expect(memberOverview.projects.map((project: Project) => project.id)).toEqual([projectA.id]);
    expect((await memberPage.request.get(`/api/v1/projects/${projectB.id}`)).status()).toBe(404);
    expect((await memberPage.request.get("/api/v1/admin/dashboard")).status()).toBe(403);
    expect((await memberPage.request.get(`/api/v1/projects/${projectA.id}/ai-inspector`)).status()).toBe(403);
    expect((await memberPage.request.get(`/api/v1/projects/${projectA.id}/evaluation-catalog`)).status()).toBe(403);
    const memberSourceSelection = await memberPage.request.put(
      `/api/v1/projects/${projectA.id}/integrations/drive/selection`,
      { headers: await csrfHeaders(memberPage), data: { file_ids: ["unauthorized-file"] } },
    );
    expect(memberSourceSelection.status()).toBe(403);

    await signIn(reviewerPage, "reviewer@example.com");
    const reviewerNav = reviewerPage.getByRole("navigation", { name: "Main navigation", exact: true });
    await expect(reviewerNav.getByRole("link", { name: "Home", exact: true })).toBeVisible();
    await expect(reviewerNav.getByRole("link", { name: "Reviews", exact: true })).toHaveCount(0);
    await reviewerPage.goto(`/projects/${projectA.id}`);
    await reviewerPage.getByText("More project tools", { exact: true }).click();
    const reviewerTools = reviewerPage.getByRole("navigation", { name: "Project workflow", exact: true });
    await expect(reviewerTools.getByRole("link", { name: "Evaluation Lab", exact: true })).toBeVisible();
    await expect(reviewerTools.getByRole("link", { name: "AI Inspector", exact: true })).toHaveCount(0);
    await reviewerPage.goto(`/projects/${projectA.id}/risks`);
    await expect(reviewerPage.getByText("More project tools", { exact: true })).toHaveAttribute("class", /is-active/);
    expect((await reviewerPage.request.get("/api/v1/admin/dashboard")).status()).toBe(403);
    expect((await reviewerPage.request.get(`/api/v1/projects/${projectA.id}/evaluation-catalog`)).status()).toBe(200);
    expect((await reviewerPage.request.get(`/api/v1/projects/${projectA.id}/ai-inspector`)).status()).toBe(403);
    const reviewerTaskWrite = await reviewerPage.request.post(`/api/v1/projects/${projectA.id}/tasks`, {
      headers: await csrfHeaders(reviewerPage),
      data: { title: "Unauthorized task", estimated_days: 1 },
    });
    expect(reviewerTaskWrite.status()).toBe(403);

    const memberProjectList = await memberPage.request.get("/api/v1/projects?status=all");
    expect((await memberProjectList.json()).items.map((project: Project) => project.id)).toEqual([
      projectA.id,
    ]);

    const adminHeaders = await csrfHeaders(page);
    const deleted = await page.request.delete(`/api/v1/projects/${projectA.id}`, {
      headers: adminHeaders,
      data: { revision: projectA.revision, confirmation_name: projectA.name },
    });
    expect(deleted.status()).toBe(204);
    await memberPage.goto("/dashboard");
    await expect(memberPage.getByRole("heading", { name: "No projects assigned to you" })).toBeVisible();
    const emptyOverview = await (await memberPage.request.get("/api/v1/workspace/overview")).json();
    expect(emptyOverview).toMatchObject({
      project_count: 0,
      projects: [],
    });

    await page.goto("/dashboard");
    const recoverable = page.getByRole("row").filter({ hasText: projectA.name });
    await expect(recoverable.getByRole("button", { name: /Restore/ })).toBeVisible();
    await recoverable.getByRole("button", { name: /Restore/ }).click();
    await expect.poll(async () => (
      await (await page.request.get(`/api/v1/projects/${projectA.id}`)).json()
    ).status).toBe("active");
    const restoredOverview = await (await memberPage.request.get("/api/v1/workspace/overview")).json();
    expect(restoredOverview.project_count).toBe(1);
    expect(restoredOverview.projects.map((project: Project) => project.id)).toEqual([projectA.id]);
  } finally {
    await Promise.all([leadPage.close(), memberPage.close(), reviewerPage.close()]);
  }
});
