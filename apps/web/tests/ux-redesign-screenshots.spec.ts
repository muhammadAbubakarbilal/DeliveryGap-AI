import { expect, test } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import path from "node:path";

test("capture redesigned projects, home, and project overview", async ({ page, baseURL }) => {
  const origin = new URL(baseURL!).origin;
  const captures = path.resolve(__dirname, "../../../docs/ux-redesign/screenshots");
  await mkdir(captures, { recursive: true });

  await page.goto("/login");
  const login = await page.request.post("/api/v1/auth/login", {
    headers: { origin },
    data: { email: "admin@example.com", password: "smoke-only-password" },
  });
  expect(login.status()).toBe(200);

  await page.goto("/projects");
  await expect(page.getByRole("heading", { name: "Projects", exact: true })).toBeVisible();
  await page.screenshot({ path: path.join(captures, "projects-desktop.png"), fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: path.join(captures, "projects-mobile.png"), fullPage: true });
  await page.setViewportSize({ width: 1440, height: 900 });

  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Platform overview", exact: true })).toBeVisible();
  await page.screenshot({ path: path.join(captures, "home-desktop.png"), fullPage: true });

  await page.goto("/projects");
  const project = page.locator(".project-card").first();
  await expect(project).toBeVisible();
  await project.click();
  await expect(page.getByRole("navigation", { name: "Project workflow", exact: true })).toBeVisible();
  await page.screenshot({ path: path.join(captures, "project-overview-desktop.png"), fullPage: true });
});
