import { expect, test } from "@playwright/test";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

test("every workspace route renders for an arbitrary project at desktop tablet and mobile sizes", async ({ page, baseURL }, testInfo) => {
  test.setTimeout(240_000);
  const login = await page.request.post("/api/v1/auth/login", {
    headers: {origin: new URL(baseURL ?? "http://127.0.0.1:3100").origin},
    data: {email: "admin@example.com", password: "smoke-only-password"},
  });
  expect(login.status()).toBe(200);
  const session = await login.json();
  const created = await page.request.post("/api/v1/projects", {
    headers: {origin: new URL(baseURL ?? "http://127.0.0.1:3100").origin, "x-csrf-token": session.csrf_token, "Idempotency-Key": crypto.randomUUID()},
    data: {name: "Orchard laboratory acceptance", description: "Disposable arbitrary project; no seeded business assumptions."},
  });
  expect(created.status()).toBe(201);
  const project = await created.json();
  const base = `/projects/${project.id}`;
  const routes = ["/dashboard", "/clients", "/projects", "/approvals", "/assistant", "/reports", "/settings", "/admin/users",
    base, ...["documents", "requirements", "analysis", "evidence", "github", "delivery-intelligence", "risks", "scenarios", "recovery", "evaluation-lab", "ai-inspector", "tasks", "approvals", "activity", "assistant"].map(section => `${base}/${section}`)];
  const inventory: object[] = [];
  const pageErrors: string[] = [];
  page.on("pageerror", error => pageErrors.push(error.message));
  const captures = path.resolve(__dirname, "../../../.cache/functional-surface");
  await mkdir(captures, {recursive: true});
  for (const route of routes) {
    await test.step(`Inspect route ${route.replace(project.id, "[id]")}`, async () => {
      await page.goto(route);
      await expect(page.locator("main h1")).toBeVisible();
      await expect(page.locator("main").getByRole("status").filter({hasText: /^(Loading|Checking)/})).toHaveCount(0);
      await expect(page.locator('main [role="alert"]')).toHaveCount(0);
      const menu = page.getByText("More project tools", {exact: true});
      if (await menu.count()) {
        await menu.click();
        if (route.startsWith(`${base}/`)) await expect(page.getByRole("navigation", {name: "Continue project workflow", exact: true})).toHaveCount(1);
        await menu.click();
      }
      for (const width of [1440, 768, 390]) {
        await page.setViewportSize({width, height: 900});
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
        expect.soft(overflow, `${route} overflows at ${width}px`).toBe(false);
        if (width === 1440 || width === 390) {
          await page.screenshot({path: path.join(captures, `${route.replaceAll("/", "-")}-${width}.png`), fullPage: true});
        }
      }
      const controls = await page.locator("main").evaluate(main => Array.from(main.querySelectorAll("button,input,select,textarea,a,summary")).map(element => {
        const input = element as HTMLInputElement;
        return {
          tag: element.tagName.toLowerCase(), name: element.getAttribute("aria-label") || Array.from(input.labels ?? []).map(label => label.textContent?.trim()).join(" ") || element.textContent?.trim() || "",
          href: element.getAttribute("href"), type: element.getAttribute("type"), disabled: input.disabled ?? false,
          visible: !!element.getClientRects().length,
        };
      }));
      inventory.push({route: route.replace(project.id, "[id]"), controls, scenario: "Empty arbitrary project, authenticated administrator", status: "PASS: render and responsive checks only; actions require separate evidence"});
      await expect(page.locator('main button:visible').filter({hasText: /^\s*$/})).toHaveCount(0);
    });
  }
  expect(pageErrors).toEqual([]);
  const file = path.join(captures, "route-controls.json");
  await writeFile(file, JSON.stringify(inventory, null, 2));
  await testInfo.attach("runtime route control inventory", {path: file, contentType: "application/json"});
  // Expired authentication must remove access to the same saved project.
  await page.context().clearCookies();
  await page.goto(base);
  await expect(page).toHaveURL(/\/login$/);
});
