import { expect, test } from "@playwright/test";

test("portfolio review labels stay within a narrow viewport", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/projects$/);
  await page.route("**/api/v1/management/dashboard?**", async route => {
    const response = await route.fetch();
    const body = await response.json();
    // Presentation fixture: retain real metrics; stress the review card's text wrapping.
    await route.fulfill({ response, json: { ...body, actions: [{
      id: "layout-only", kind: "Requirement lacks accepted evidence", title: "Synthetic layout verification",
      project_name: "Control acceptance negative decisions", status: "missing accepted evidence", href: "/projects",
    }] } });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Synthetic layout verification" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: "../../.cache/ux-dashboard-mobile-verified.png", caret: "initial" });
});

for (const destination of ["projects", "reports", "assistant"]) {
  test(`${destination} search hides stale results and recovers from a failed query`, async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("Email address").fill("admin@example.com");
    await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page).toHaveURL(/\/projects$/);
    await page.goto(`/${destination}`);
    if (destination === "projects") {
      await expect(page.getByRole("navigation", { name: "Breadcrumb", exact: true })).toContainText("Projects");
    }
    const search = page.getByRole("textbox", { name: "Search projects" });
    await search.fill("ShopFlow Checkout");
    await expect(page.getByRole("heading", { name: "ShopFlow Checkout", exact: true })).toBeVisible();
    let release!: () => void;
    const heldResponse = new Promise<void>(resolve => { release = resolve; });
    await page.route("**/api/v1/projects?**", async route => {
      if (new URL(route.request().url()).searchParams.get("q") !== "unavailable") return route.continue();
      await heldResponse;
      await route.fulfill({ status: 503, json: { error: { message: "Project search temporarily unavailable." } } });
    });
    await search.fill("unavailable");
    await expect(page.getByRole("status")).toContainText("Loading projects");
    await expect(page.getByRole("heading", { name: "ShopFlow Checkout", exact: true })).toHaveCount(0);
    release();
    await expect(page.getByRole("main").getByRole("alert")).toContainText("Project search temporarily unavailable.");
    await search.fill("ShopFlow Checkout");
    await expect(page.getByRole("heading", { name: "ShopFlow Checkout", exact: true })).toBeVisible();
    await expect(page.getByRole("main").getByRole("alert")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Next projects", exact: true })).toHaveCount(0);
  });
}

test("project creation failures keep the draft and offer the correct retry action", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: "New project", exact: true }).click();
  await page.getByLabel("Project name", { exact: true }).fill("Retained project draft");
  await page.route("**/api/v1/projects", route => route.request().method() === "POST"
    ? route.fulfill({ status: 503, json: { error: { message: "Creation temporarily unavailable." } } })
    : route.continue());
  await page.getByRole("button", { name: "Create project", exact: true }).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Submit the form again to retry.");
  await expect(page.getByLabel("Project name", { exact: true })).toHaveValue("Retained project draft");
  await expect(page.getByRole("main").getByRole("alert").getByRole("button")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Create project", exact: true })).toBeEnabled();
});
