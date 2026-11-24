import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";
import path from "node:path";

for (const extension of ["pdf", "docx"] as const) {
  test(`${extension.toUpperCase()} upload preserves original bytes and readable source after refresh`, async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("Email address").fill("admin@example.com");
    await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page.getByRole("button", { name: "New project", exact: true }).click();
    const title = `Format ${extension} ${crypto.randomUUID()}`;
    await page.getByLabel("Project name", { exact: true }).fill(title);
    await page.getByRole("button", { name: "Create project", exact: true }).click();
    await page.getByRole("link").filter({ has: page.getByRole("heading", { name: title, exact: true }) }).click();
    await page.getByRole("navigation", { name: "Project workflow", exact: true }).getByRole("link", { name: "Sources", exact: true }).click();
    await page.getByLabel("Document title", { exact: true }).fill("Monthly reporting agreement");
    const fixture = path.join(__dirname, "fixtures", `monthly-reporting.${extension}`);
    await page.getByLabel("Source file").setInputFiles(fixture);
    await page.getByRole("button", { name: "Upload source", exact: true }).click();
    await page.getByRole("link", { name: "Monthly reporting agreement", exact: true }).click();
    await expect(page.getByText("Ready to use", { exact: true })).toBeVisible();
    await expect(page.getByText("The system shall provide monthly reporting.", { exact: true })).toBeVisible();
    await page.reload();
    await expect(page.getByText("The system shall provide monthly reporting.", { exact: true })).toBeVisible();
    const original = await page.request.get((await page.getByRole("link", { name: "Download original" }).getAttribute("href"))!);
    expect(original.status()).toBe(200);
    expect(await original.body()).toEqual(await readFile(fixture));
  });
}

test("oversized upload is rejected without creating a source", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: "New project", exact: true }).click();
  const title = `Upload boundary ${crypto.randomUUID()}`;
  await page.getByLabel("Project name", { exact: true }).fill(title);
  await page.getByRole("button", { name: "Create project", exact: true }).click();
  await page.getByRole("link").filter({ has: page.getByRole("heading", { name: title, exact: true }) }).click();
  await page.getByRole("navigation", { name: "Project workflow", exact: true }).getByRole("link", { name: "Sources", exact: true }).click();
  await page.getByLabel("Document title", { exact: true }).fill("Oversized source");
  await page.getByLabel("Source file").setInputFiles({ name: "oversized.txt", mimeType: "text/plain", buffer: Buffer.alloc(10 * 1024 * 1024 + 1, 65) });
  await page.getByRole("button", { name: "Upload source", exact: true }).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Files must be at most 10 MB.");
  await page.reload();
  await expect(page.getByText("No documents yet. Add a source to begin.", { exact: true })).toBeVisible();
});
