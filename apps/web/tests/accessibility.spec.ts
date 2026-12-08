import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("main business journeys have no serious or critical accessibility violations", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: "New project", exact: true }).click();
  await page.getByLabel("Project name", { exact: true }).fill("Accessibility audit project");
  await page.getByRole("button", { name: "Create project", exact: true }).click();
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: "Accessibility audit project", exact: true }) }).click();
  await expect(page).toHaveURL(/\/projects\/[^/]+$/);
  const project = { id: new URL(page.url()).pathname.split("/").pop()! };
  const projectPath = `/projects/${project.id}`;
  for (const path of [
    projectPath,
    `${projectPath}/analysis`,
    `${projectPath}/risks`,
    `${projectPath}/evidence#reports`,
  ]) {
    await page.goto(path);
    await expect(page.locator("main h1"), `Missing h1 at ${path}`).toBeVisible();
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
    const violations = results.violations.filter(violation =>
      violation.impact === "serious" || violation.impact === "critical",
    );
    expect(violations).toEqual([]);
  }
});
