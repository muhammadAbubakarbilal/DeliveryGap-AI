import { expect, test, type Page } from "@playwright/test";

async function navigateProjectSection(page: Page, name: string) {
  const workflow = page.getByRole("navigation", { name: "Project workflow", exact: true });
  const link = workflow.getByRole("link", { name, exact: true });
  if (!(await link.isVisible())) await page.getByText("More project tools", { exact: true }).click();
  await link.click();
}

test("Delivery Intelligence exposes the approved-baseline workflow", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("textbox", {name: "Search projects"}).fill("ShopFlow Checkout");
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) }).click();
  await navigateProjectSection(page, "Evidence assessment");
  await expect(page.getByRole("heading", { name: "Evidence assessment", exact: true })).toBeVisible();
  await expect(page.getByText(/For the overall status, scope timeline, and evidence freshness, see/)).toBeVisible();
  await expect(page.getByLabel("Approved scope baseline")).toBeVisible();
  await expect(page.getByRole("button", { name: "Analyze Delivery", exact: true })).toBeVisible();
  await expect(page.getByText("No delivery analysis yet", { exact: true })).toBeVisible();
  await page.getByText("Record evidence here (optional)", { exact: true }).click();
  await expect(page.getByLabel("Evidence type")).toBeVisible();
  await page.locator(".page-heading").getByRole("link", { name: "Delivery status", exact: true }).click();
  await expect(page).toHaveURL(/\/promise-vs-reality$/);
  await expect(page.getByRole("heading", { name: "Delivery status", exact: true })).toBeVisible();
  await expect(page.getByRole("tablist", { name: "Delivery status sections", exact: true })).toBeVisible();
  const overview = page.getByRole("tabpanel", { name: "Delivery overview", exact: true });
  await expect(overview.getByRole("heading", { name: /^Requirement comparison/ })).toBeVisible();
  await expect(overview.getByRole("heading", { name: "Coverage summary", exact: true })).toBeVisible();
  const scoreDetails = overview.locator("details").filter({ hasText: "Delivery dimensions and score details" });
  await expect(scoreDetails).toHaveJSProperty("open", false);
});

test("Project risks exposes deterministic review controls", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("textbox", {name: "Search projects"}).fill("ShopFlow Checkout");
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) }).click();
  await navigateProjectSection(page, "Risks");
  await expect(page.getByRole("heading", { name: "Risks & attention", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Refresh risks", exact: true })).toBeVisible();
  await expect(page.getByText("Risk signals are prompts for review", { exact: false })).toBeVisible();
});
