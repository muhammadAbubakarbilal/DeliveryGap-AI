import { expect, test } from "@playwright/test";

test("specialist project tools have hover help and accessible descriptions", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("textbox", { name: "Search projects" }).fill("ShopFlow Checkout");
  await page.getByRole("link")
    .filter({ has: page.getByRole("heading", { name: "ShopFlow Checkout" }) })
    .click();

  const nav = page.getByRole("navigation", { name: "Project workflow", exact: true });
  const menu = nav.locator("details.project-navigation-menu");
  const summary = menu.locator("summary");
  if (!(await menu.locator(".project-navigation-sections").isVisible())) {
    await summary.click();
  }

  const descriptions = [
    {
      label: "Scenarios",
      id: "scenarios",
      text: "Try how a task delay, removing a task, clearing a blocker, or adding capacity could change the delivery plan. It does not change tasks.",
    },
    {
      label: "Recovery",
      id: "recovery",
      text: "Propose actions for an open delivery risk. A lead reviews the proposal; approval and creating a task are separate steps.",
    },
    {
      label: "Evaluation Lab",
      id: "evaluation-lab",
      text: "Compare how well different AI search methods find requirements using reviewed examples. Use it to check search quality, not for routine project decisions.",
    },
    {
      label: "AI Inspector",
      id: "ai-inspector",
      text: "Look into how an AI result was produced or why an AI run failed. Use this when troubleshooting, not for everyday project reviews.",
    },
  ];

  for (const { label, id, text } of descriptions) {
    const link = nav.getByRole("link", { name: label, exact: true });
    const tooltip = link.locator(".project-tool-tooltip");
    await expect(link).toHaveAttribute("aria-label", label);
    await expect(link).toHaveAttribute("aria-describedby", `project-tool-description-${id}`);
    await expect(page.locator(`#project-tool-description-${id}`)).toHaveText(text);

    await link.hover();
    await expect(tooltip).toBeVisible();
    await expect(tooltip).toHaveText(text);

    await link.focus();
    await expect(link).toBeFocused();
    await expect(tooltip).toBeVisible();
  }
});
