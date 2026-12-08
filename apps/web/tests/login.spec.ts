import { expect, test } from "@playwright/test";

test("password rejection stays on the form without a provider selector", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByLabel("Sign-in method")).toHaveCount(0);
  await page.route("**/api/v1/auth/password-reset/request", route => route.fulfill({
    status: 202,
    contentType: "application/json",
    body: JSON.stringify({ message: "If an active account matches that email, a password reset link will be sent." }),
  }));
  await page.getByRole("button", { name: "Forgot password?", exact: true }).click();
  await page.getByLabel("Email address").fill("missing@example.com");
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByRole("status")).toContainText("If an active account matches");
  await expect(page.getByLabel("Password", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Back to sign in" }).click();
  await expect(page.getByLabel("Password", { exact: true })).toBeVisible();
  await page.unroute("**/api/v1/auth/password-reset/request");
  await page.getByLabel("Email address").fill("missing@example.com");
  await page.getByLabel("Password", { exact: true }).fill("wrong-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Incorrect email or password" })).toContainText("Incorrect email or password");
  await expect(page.getByLabel("Email address")).toHaveValue("missing@example.com");
  await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeEnabled();
});

test("signup approval, password reset, and disabling are controlled by super admin", async ({ page }) => {
  const email = "signup-" + Date.now() + "@example.com";
  const password = "signup-test-password";
  async function signIn(account: string, secret: string) {
    await page.goto("/login");
    await page.getByLabel("Email address").fill(account);
    await page.getByLabel("Password", { exact: true }).fill(secret);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
  }
  await page.goto("/login");
  await page.getByRole("button", { name: "Sign up", exact: true }).click();
  await page.getByLabel("Full name").fill("Signup Test");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Request account" }).click();
  await expect(page.getByRole("status")).toContainText("super admin must enable");
  await signIn(email, password);
  await expect(page.getByRole("alert").filter({ hasText: "Incorrect email or password" })).toContainText("Incorrect email or password");
  await signIn("admin@example.com", "smoke-only-password");
  await expect(page).toHaveURL(/\/projects$/);
  await page.getByText("Administration", { exact: true }).click();
  await page.getByRole("link", { name: "People & access" }).click();
  const row = page.getByRole("row").filter({ hasText: email });
  await expect(row).toContainText("Awaiting approval");
  page.on("dialog", dialog => dialog.accept());
  await row.getByRole("button", { name: "Enable", exact: true }).click();
  await expect(row).toContainText("Active");
  await row.getByRole("button", { name: "Reset password" }).click();
  await page.getByLabel("New password").fill("updated-signup-password");
  await page.getByRole("button", { name: "Save password" }).click();
  await expect(page.getByRole("status")).toContainText("Previous sessions");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await signIn(email, "updated-signup-password");
  await expect(page).toHaveURL(/\/projects$/);
  await expect(page.getByRole("link", { name: "People & access" })).toHaveCount(0);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await signIn("admin@example.com", "smoke-only-password");
  await expect(page).toHaveURL(/\/projects$/);
  await page.getByText("Administration", { exact: true }).click();
  await page.getByRole("link", { name: "People & access" }).click();
  await row.getByRole("button", { name: "Disable", exact: true }).click();
  await expect(row).toContainText("disabled");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await signIn(email, "updated-signup-password");
  await expect(page.getByRole("alert").filter({ hasText: "Incorrect email or password" })).toContainText("Incorrect email or password");
});

test("reset password form submits a fragment token without retaining it in browser history", async ({ page }) => {
  await page.route("**/api/v1/auth/password-reset/confirm", async route => {
    const body = route.request().postDataJSON() as { token: string; password: string };
    expect(body.token).toBe("synthetic-one-time-reset-token");
    expect(body.password).toBe("a-new-secure-password");
    await route.fulfill({ status: 204 });
  });
  await page.goto("/reset-password#token=synthetic-one-time-reset-token");
  await expect(page.getByLabel("New password", { exact: true })).toBeVisible();
  await expect.poll(() => page.evaluate(() => window.location.hash)).toBe("");
  await page.getByLabel("New password", { exact: true }).fill("a-new-secure-password");
  await page.getByLabel("Confirm new password").fill("a-new-secure-password");
  await page.getByRole("button", { name: "Set new password" }).click();
  await expect(page.getByRole("status")).toContainText("Your password has been changed");
});
