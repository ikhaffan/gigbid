import { defineConfig, devices } from "@playwright/test";

// Starts the whole stack on a throwaway data folder. Build the web app first: npm run build
const python = process.env.PYTHON ?? (process.platform === "win32" ? "..\\.venv\\Scripts\\python.exe" : "python");
export default defineConfig({
  testDir: "./tests/e2e",
  timeout: 90_000,
  expect: { timeout: 45_000 },
  workers: 1,
  reporter: [["list"], ["html", { open: "never" }]],
  use: { baseURL: "http://127.0.0.1:8010", trace: "retain-on-failure", video: "retain-on-failure" },
  projects: [{ name: "laptop", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `${python} -m scripts.dev --fresh`, cwd: "../..", url: "http://127.0.0.1:8010/health", timeout: 60_000,
    env: { PORT: "8010", GIGSIM_DELAY: "0", GIGSIM_ERROR_RATE: "0", GIGSIM_RATE: "100000", GIGSIM_STREAM_EVERY: "100000", GIGBID_EMBEDDINGS: "hash", PYTHONPATH: "." },
  },
});
