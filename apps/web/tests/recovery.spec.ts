import { expect, test } from "@playwright/test";

test("risk review and approved recovery execution survive reload", async ({page}) => {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("admin@example.com");
  await page.getByLabel("Password", {exact:true}).fill("smoke-only-password");
  await page.getByRole("button", {name:"Sign in", exact:true}).click();
  await expect(page.getByRole("link", {name:"Home",exact:true})).toBeVisible();
  const session = await (await page.request.get("/api/v1/auth/me")).json();
  const headers = {"x-csrf-token":session.csrf_token, origin:new URL(page.url()).origin};
  async function post(path: string, data: object) {
    const result = await page.request.post(path, {data, headers:{...headers, "Idempotency-Key":crypto.randomUUID()}});
    expect(result.ok(), await result.text()).toBeTruthy();
    return result.json();
  }
  const project = await post("/api/v1/projects", {name:"Synthetic recovery browser case"});
  const base = `/api/v1/projects/${project.id}`;
  const source = await post(base + "/documents/manual", {title:"Synthetic scope", text:"Checkout accepts USD payments only."});
  await expect.poll(async () => (await (await page.request.get(base + `/versions/${source.version_id}/spans`)).json()).items?.length ?? 0).toBe(1);
  const span = (await (await page.request.get(base + `/versions/${source.version_id}/spans`)).json()).items[0];
  const requirement = await post(base + "/requirements", {title:"Checkout", content:span.text, source_version_id:source.version_id, source_span_id:span.id, source_quote:span.text});
  await post(base + `/requirements/${requirement.id}/approve`, {expected_version:1});
  await post(base + "/baselines", {requirement_version_ids:[requirement.versions[0].id]});
  await page.goto(`/projects/${project.id}/risks`);
  await page.getByRole("button", {name:"Refresh risks",exact:true}).click();
  await expect(page.getByRole("heading", {name:"Approved requirement has no accepted delivery evidence"})).toBeVisible();
  const projectTools = page.locator("details.project-navigation-menu");
  if (!(await projectTools.evaluate(element => (element as HTMLDetailsElement).open))) {
    await page.getByText("More project tools", {exact:true}).click();
  }
  await page.getByRole("link", {name:"Recovery",exact:true}).click();
  await expect(page.getByText("Turn an open risk into a recovery proposal.", {exact:false})).toBeVisible();
  await page.getByRole("button", {name:"Draft recovery plan",exact:true}).click();
  await expect(page.getByRole("button", {name:"Execute approved task"})).toHaveCount(0);
  await page.getByRole("button", {name:"Approve",exact:true}).click();
  await page.reload();
  await page.getByRole("button", {name:"Execute approved task",exact:true}).click();
  await expect(page.getByRole("status")).toContainText(
    "Approved recovery task created in project records.",
  );
  await page.reload();
  await expect(page.getByText("executed", {exact:true})).toBeVisible();
  const tasks = await (await page.request.get(base + "/tasks")).json();
  expect(tasks).toHaveLength(1);
  expect(tasks[0].status).toBe("todo");
});
