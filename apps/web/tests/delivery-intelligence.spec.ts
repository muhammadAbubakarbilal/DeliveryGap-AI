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
  await navigateProjectSection(page, "Compare delivery with scope");
  await expect(page.getByRole("heading", { name: "Promise-to-delivery review", exact: true })).toBeVisible();
  await expect(page.getByLabel("Approved scope baseline")).toBeVisible();
  await expect(page.getByRole("button", { name: "Analyze Delivery", exact: true })).toBeVisible();
  await expect(page.getByText("No delivery analysis yet", { exact: true })).toBeVisible();
});

test("Project risks exposes deterministic review controls", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("textbox", {name: "Search projects"}).fill("ShopFlow Checkout");
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) }).click();
  await navigateProjectSection(page, "Risks and attention");
  await expect(page.getByRole("heading", { name: "Risks & attention", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Refresh risks", exact: true })).toBeVisible();
  await expect(page.getByText("Risk signals are prompts for review", { exact: false })).toBeVisible();
});
