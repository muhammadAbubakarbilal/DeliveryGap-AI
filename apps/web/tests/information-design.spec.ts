import { expect, test } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import path from "node:path";

test("first-time guidance and project sections stay readable on mobile", async ({ page }) => {
  test.setTimeout(240_000);
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto("/login");
  await page.getByLabel("Email address").fill("reviewer@example.com");
  await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("link", { name: "Home", exact: true })).toBeVisible();
  // A controlled empty overview verifies presentation, not backend workspace counts.
  await page.route("**/api/v1/workspace/overview", async route => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({ response, json: { ...body, project_count: 0, active_projects: 0, activity: [], attention: [] } });
  });
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "No projects assigned to you" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Decisions and follow-ups" })).toHaveCount(0);
  await page.getByRole("link", { name: "View available projects" }).click();
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: /^Active projects \d+$/ })).toBeVisible();
  await page.getByRole("button", { name: "New project", exact: true }).click();
  const title = "A client delivery project with a long name and several teams reviewing their commitments";
  await page.getByLabel("Project name", { exact: true }).fill(title);
  await page.getByRole("button", { name: "Create project", exact: true }).click();
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: title, exact: true }) }).click();
  await expect(page).toHaveURL(/\/projects\/[^/]+$/);
  const projectPath = new URL(page.url()).pathname;
  await expect(page.getByRole("heading", { name: "Assign project evidence sources" })).toBeVisible();
  await expect(page.getByText("Not started", { exact: true })).toHaveCount(5);
  const captures = path.resolve(__dirname, "../../../.cache/information-design");
  await mkdir(captures, { recursive: true });
  await page.screenshot({ path: path.join(captures, "overview-desktop.png"), fullPage: true });
  await page.setViewportSize({ width: 820, height: 1180 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: path.join(captures, "overview-tablet.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.getByText("More project tools", { exact: true }).click();
  const nav = page.getByRole("navigation", { name: "Project workflow", exact: true });
  await expect(nav.getByText("AI and evaluation tools", { exact: true })).toBeVisible();
  await nav.getByRole("link", { name: "Agreed scope", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/requirements$/);
  for (const route of ["", "documents", "requirements", "analysis", "evidence", "delivery-intelligence", "tasks", "risks", "recovery", "assistant", "evaluation-lab", "ai-inspector", "github", "scenarios"]) {
    await page.goto(`${projectPath}/${route}`);
    await expect(page.locator("main h1")).toBeVisible();
    await expect(page.locator("main").getByRole("status").filter({ hasText: /^(Loading|Checking)/ })).toHaveCount(0);
    await expect(page.locator("main").getByRole("alert")).toHaveCount(0);
    if (route === "recovery") await expect(page.getByRole("link", { name: "Return to project overview →", exact: true }).first()).toBeVisible();
    if (route === "scenarios") {
      await expect(page.getByText(/first add tasks with estimated durations/i)).toBeVisible();
      await expect(page.getByRole("link", { name: "Open task planning →" }).first()).toBeVisible();
    }
    if (route === "assistant") {
      await expect(page.getByText("External AI processing is off. A project lead or admin must enable it before project context can be sent to the configured provider.", { exact: true })).toHaveCount(1);
    }
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.screenshot({ path: path.join(captures, `${route || "overview"}-mobile.png`), fullPage: true });
  }
  await page.goto(projectPath);
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content", exact: true })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("main")).toBeFocused();
  // Presentation-only fixture: stress long model text without invoking a provider or saving records.
  const longExplanation = "Synthetic layout example: verify the source before making a delivery commitment. ".repeat(40);
  await page.route(`**/api/v1${projectPath}/recovery`, route => route.fulfill({ json: [{
    id: "layout-only", status: "rejected", title: "Synthetic long response layout",
    rationale: longExplanation, generation_status: "completed", provenance: "demo_fixture",
    risk_id: "layout-only-risk", actions: [], recommendations: {
      corrective_actions: [longExplanation], clarification_questions: ["Which evidence should be reviewed?"],
      missing_information: ["reference".repeat(70)], draft_client_update: "Internal draft only. " + longExplanation,
    },
  }] }));
  await page.goto(`${projectPath}/recovery`);
  await expect(page.getByRole("heading", { name: "Synthetic long response layout" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Corrective actions" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Execute approved task" })).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: path.join(captures, "recovery-long-output-mobile.png"), fullPage: true });
  expect(errors).toEqual([]);
});
