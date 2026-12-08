import { expect, test } from "@playwright/test";

test("signup requests appear in the admin inbox and open the review page", async ({ page }) => {
  const email = `notification-${Date.now()}@example.com`;
  await page.goto("/login");
  await page.getByRole("button", { name: "Sign up", exact: true }).click();
  await page.getByLabel("Full name").fill("Notification Requester");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("notification-test-password");
  await page.getByRole("button", { name: "Request account" }).click();
  await expect(page.getByRole("status")).toContainText("super admin must enable");

  await page.goto("/login");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password", { exact: true }).fill("smoke-only-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/projects$/);

  await expect.poll(async () => {
    const pageResponse = await page.request.get("/api/v1/notifications?folder=inbox&page=1&page_size=1");
    if (!pageResponse.ok()) return 0;
    const unread = await pageResponse.json();
    return unread.unread_count;
  }).toBeGreaterThan(0);
  const notificationButton = page.getByRole("button", { name: /Notifications,.*unread/ });
  await expect(notificationButton).toBeVisible();
  await notificationButton.focus();
  await page.keyboard.press("Enter");
  const notificationDialog = page.getByRole("dialog", { name: "Notifications" });
  await expect(notificationDialog).toBeVisible();
  await expect(notificationDialog).toBeFocused();
  await page.getByRole("link", { name: "See all notifications" }).click();
  await expect(page).toHaveURL(/\/notifications$/);
  await expect(page.getByRole("heading", { name: "Notifications", level: 1 })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Account approval requested" }).first()).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/\/projects$/);

  await notificationButton.focus();
  await notificationButton.press("Enter");
  await expect(notificationDialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(notificationDialog).toBeHidden();
  await expect(notificationButton).toBeFocused();

  await notificationButton.press("Enter");
  await expect(notificationDialog).toBeVisible();
  const requestLink = page.getByRole("link", { name: /Account approval requested/ }).first();
  await expect(requestLink).toHaveAttribute("href", "/admin/users");
  await requestLink.focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/admin\/users$/);
  await expect(page.getByRole("row").filter({ hasText: email })).toBeVisible();
});
