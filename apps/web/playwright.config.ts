import { defineConfig, devices } from "@playwright/test";
import { randomUUID } from "node:crypto";
import path from "node:path";

const root = path.resolve(__dirname, "../..");
const python = path.join(root, process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");
const reuseExistingServers = process.env.PLAYWRIGHT_REUSE_EXISTING_SERVERS === "1";
const runId = process.env.PLAYWRIGHT_RUN_ID ?? randomUUID();
process.env.PLAYWRIGHT_RUN_ID = runId;
const apiPort = Number(process.env.PLAYWRIGHT_API_PORT ?? 8001);
const webPort = Number(process.env.PLAYWRIGHT_WEB_PORT ?? 3100);
const webOrigin = `http://127.0.0.1:${webPort}`;
const apiOrigin = `http://127.0.0.1:${apiPort}`;
export default defineConfig({
  testDir: "./tests",
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  use: { baseURL: webOrigin, trace: "retain-on-failure", screenshot: "only-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    { command: `"${python}" scripts/serve_smoke_api.py`, cwd: root, url: `${apiOrigin}/api/v1/health/ready`, reuseExistingServer: reuseExistingServers, timeout: 60_000,
      env: { PLAYWRIGHT_APP_ORIGIN: webOrigin, PLAYWRIGHT_RUN_ID: runId, SMOKE_API_PORT: String(apiPort) } },
    { command: `pnpm dev --port ${webPort}`, url: `${webOrigin}/login`, reuseExistingServer: reuseExistingServers, timeout: 120_000,
      env: { INTERNAL_API_URL: apiOrigin, NEXT_TELEMETRY_DISABLED: "1", NEXT_DIST_DIR: `playwright-build-${webPort}` } },
  ],
});
