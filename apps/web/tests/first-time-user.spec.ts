import { expect, test } from "@playwright/test";

test("first-time project manager reaches a clear setup action", async ({ page, baseURL }) => {
  const origin = new URL(baseURL!).origin;
  await page.goto("/login");
  const login = await page.request.post("/api/v1/auth/login", {
    headers: { origin },
    data: { email: "admin@example.com", password: "smoke-only-password" },
  });
  expect(login.status()).toBe(200);
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Platform overview", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Decisions and follow-ups", exact: true })).toBeVisible();

  await page.goto("/projects");
  const syntheticProject = page.getByRole("link").filter({ hasText: "ShopFlow" }).first();
  if (await syntheticProject.count()) {
    await expect(syntheticProject).toContainText("Synthetic demo");
  }
  await expect(page.getByText("Add approved sources", { exact: true })).toBeVisible();
  await expect(page.getByText("Confirm the agreed scope", { exact: true })).toBeVisible();
  await expect(page.getByText("Review changes and evidence", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "New project", exact: true }).click();
  await page.getByLabel("Project name").fill("First-time delivery review");
  await page.getByLabel("Description").fill("Track the agreement and delivery evidence for a new client project.");
  await page.getByRole("button", { name: "Create project", exact: true }).click();

  await expect(page.getByRole("heading", { name: "First-time delivery review", exact: true })).toBeVisible();
  await page.getByRole("link", { name: /First-time delivery review/ }).click();
  await expect(page.getByRole("heading", { name: "Add your project brief", exact: true })).toBeVisible();
  await expect(page.getByText("Agreed scope", { exact: true }).first()).toBeVisible();
  const projectWorkflow = page.getByRole("navigation", { name: "Project workflow", exact: true });
  await expect(projectWorkflow.getByRole("link")).toHaveCount(5);
  await expect(projectWorkflow.getByRole("link", { name: "Change requests", exact: true })).toBeVisible();
  await page.getByText("More project tools", { exact: true }).click();
  await expect(projectWorkflow.getByRole("link", { name: "Delivery evidence", exact: true })).toBeVisible();
  await page.getByText("Source connections and processing", { exact: true }).click();
  await expect(page.getByRole("link", { name: "Manage source assignments →", exact: true }).first()).toBeVisible();
  await page.getByText("First-project setup guide", { exact: true }).click();
  await expect(page.getByRole("heading", { name: "Set up this project", exact: true })).toBeVisible();
  await expect(page.getByText("Assign approved sources", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("Confirm the agreed scope", { exact: true }).first()).toBeVisible();
});
