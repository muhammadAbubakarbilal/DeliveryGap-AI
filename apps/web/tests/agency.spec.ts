import { expect, test } from "@playwright/test";

test("agency dashboard, clients, delivery plan and task edits persist", async ({page}) => {
  test.setTimeout(120_000);
  await page.goto("/login");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password", {exact:true}).fill("smoke-only-password");
  await page.getByRole("button", {name:"Sign in", exact:true}).click();
  await page.getByRole("link", {name:"Home", exact:true}).click();
  await expect(page.getByRole("heading", {name:"Platform overview", exact:true})).toBeVisible();
  await page.getByText("Administration", { exact: true }).click();
  await page.getByRole("link", {name:"Clients", exact:true}).click();
  await page.getByRole("button", {name:"New client", exact:true}).click();
  await page.getByLabel("Client name", {exact:true}).fill("Synthetic browser client");
  await page.getByLabel("Contact email", {exact:true}).fill("synthetic@example.com");
  await page.getByRole("button", {name:"Save client", exact:true}).click();
  await expect(page.getByRole("heading", {name:"Synthetic browser client", exact:true})).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", {name:"Synthetic browser client", exact:true})).toBeVisible();
  await page.getByRole("link", {name:"Projects", exact:true}).click();
  await page.getByRole("link").filter({has:page.getByRole("heading", {name:"ShopFlow Checkout", exact:true})}).click();
  const projectTools = page.locator("details.project-navigation-menu");
  if (!(await projectTools.evaluate(element => (element as HTMLDetailsElement).open))) {
    await page.getByText("More project tools", {exact:true}).click();
  }
  await page.getByRole("link", {name:"Tasks & milestones", exact:true}).click();
  await page.getByRole("combobox", {name:"Client", exact:true}).selectOption({label:"Synthetic browser client"});
  await page.getByLabel("Start date", {exact:true}).fill("2026-10-01");
  await page.getByLabel("Target date", {exact:true}).fill("2026-12-01");
  await page.locator("details").filter({hasText:"Financial assumptions"}).locator("summary").click();
  await page.getByLabel("Internal hourly cost", {exact:true}).fill("40");
  await page.getByLabel("Billing hourly rate", {exact:true}).fill("100");
  await page.getByRole("button", {name:"Save project plan", exact:true}).click();
  await expect(page.getByRole("status")).toContainText("Saved to project records");
  await page.getByRole("button", {name:"Add milestone", exact:true}).click();
  await page.getByLabel("Milestone title", {exact:true}).fill("Synthetic release");
  await page.getByLabel("Milestone due date", {exact:true}).fill("2026-12-01");
  await page.getByRole("button", {name:"Save milestone", exact:true}).click();
  await expect(page.getByRole("heading", {name:"Synthetic release", exact:true})).toBeVisible();
  await page.getByRole("button", {name:"Create task", exact:true}).click();
  await page.getByLabel("Task title", {exact:true}).fill("Verify checkout acceptance");
  await page.getByLabel("Estimated duration (days)", {exact:true}).fill("5");
  await page.getByLabel("Acceptance criteria", {exact:true}).fill("USD checkout has reviewed evidence");
  await page.getByRole("combobox", {name:"Milestone", exact:true}).selectOption({label:"Synthetic release"});
  await page.getByRole("button", {name:"Save task", exact:true}).click();
  await expect(page.getByRole("heading", {name:"Verify checkout acceptance", exact:true})).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", {name:"Verify checkout acceptance", exact:true})).toBeVisible();
  await expect(page.getByLabel("Target date", {exact:true})).toHaveValue("2026-12-01");
  await page.getByRole("button", {name:"Edit task", exact:true}).click();
  await page.getByRole("combobox", {name:"Status", exact:true}).selectOption("in_review");
  await page.getByRole("button", {name:"Save task", exact:true}).click();
  await page.reload();
  await expect(page.getByText(/in review · medium/)).toBeVisible();
  await page.getByRole("link", {name:"Reviews", exact:true}).click();
  await expect(page.getByRole("heading", {name:"Reviews", exact:true})).toBeVisible();
  await expect(page.getByRole("main").getByRole("alert")).toHaveCount(0);
  await page.getByRole("link", {name:"Projects", exact:true}).click();
  await page.getByRole("link").filter({has:page.getByRole("heading", {name:"ShopFlow Checkout", exact:true})}).click();
  if (!(await projectTools.evaluate(element => (element as HTMLDetailsElement).open))) {
    await page.getByText("More project tools", {exact:true}).click();
  }
  await page.getByRole("link", {name:"Scenarios", exact:true}).click();
  await page.getByLabel("Scenario change (days)", {exact:true}).fill("2");
  await page.getByRole("button", {name:"Run scenario", exact:true}).click();
  await expect(page.getByRole("heading", {name:"7 days projected scenario duration"})).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", {name:"7 days projected scenario duration"})).toBeVisible();
  if (!(await projectTools.evaluate(element => (element as HTMLDetailsElement).open))) {
    await page.getByText("More project tools", {exact:true}).click();
  }
  await page.getByRole("link", {name:"GitHub", exact:true}).click();
  await page.getByLabel("Owner", {exact:true}).fill("synthetic");
  await page.getByLabel("Repository", {exact:true}).fill("shopflow");
  await page.getByLabel("Personal access token", {exact:true}).fill("mock-only-not-a-real-token");
  await page.getByRole("button", {name:"Save connection", exact:true}).click();
  await expect(page.getByRole("status")).toContainText("Repository connection saved");
  await page.reload();
  await expect(page.getByLabel("Repository", {exact:true})).toHaveValue("shopflow");
  await expect(page.getByLabel("Personal access token", {exact:true})).toHaveValue("");
  if (!(await projectTools.evaluate(element => (element as HTMLDetailsElement).open))) {
    await page.getByText("More project tools", {exact:true}).click();
  }
  await page.getByRole("link", {name:"Evaluation Lab", exact:true}).click();
  await expect(page.getByRole("heading", {name:"Human evaluation review"})).toBeVisible({timeout: 20_000});
  await expect(page.getByText(/No evaluation runs yet\./)).toBeVisible();
  await expect(page.getByText("No human annotations have been recorded yet.", {exact:true})).toBeVisible();
  await expect(page.getByRole("button", {name:"Freeze reviewed evaluation snapshot", exact:true})).toBeDisabled();
  await page.getByRole("link", {name:"AI Inspector", exact:true}).click();
  await expect(page.getByRole("heading", {name:"AI Inspector", exact:true})).toBeVisible();
});
