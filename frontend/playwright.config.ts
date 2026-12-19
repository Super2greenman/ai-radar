import { defineConfig } from "@playwright/test";
import { randomUUID } from "node:crypto";
import path from "node:path";
const key = process.env.RADAR_TEST_TOKEN || randomUUID();
process.env.RADAR_TEST_TOKEN = key;
const root = path.resolve("..");
const python =
  '"' +
  path.resolve(
    root,
    process.platform === "win32"
      ? ".venv/Scripts/python.exe"
      : ".venv/bin/python",
  ) +
  '"';
export default defineConfig({
  testDir: "./e2e",
  timeout: 150000,
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:8173",
    channel: process.platform === "win32" ? "msedge" : undefined,
    acceptDownloads: true,
  },
  webServer: {
    cwd: root,
    command:
      python +
      " -m alembic upgrade head && " +
      python +
      " -m uvicorn app.main:app --host 127.0.0.1 --port 8173 --no-access-log",
    url: "http://127.0.0.1:8173/health",
    timeout: 90000,
    env: {
      PYTHONPATH: "backend",
      PYTHONUTF8: "1",
      APP_SECRET: key,
      DATABASE_URL: "sqlite:///data/browser-" + randomUUID() + ".db",
      LLM_ENABLED: "false",
      NEWS_SUMMARY_ENABLED: "false",
      DEEPSEEK_API_KEY: "",
      GITHUB_TOKEN: "",
      ALLOW_REMOTE_EMBEDDING: "false",
      QUEUE_MODE: "local",
    },
  },
});
