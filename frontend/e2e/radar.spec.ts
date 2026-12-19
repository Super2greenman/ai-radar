import { test, expect } from "@playwright/test";
import fs from "node:fs";
test("桌面创建主题、采集、报告、导出与手机追问", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.goto("/");
  await page.getByPlaceholder(/APP_SECRET/).fill(process.env.RADAR_TEST_TOKEN!);
  await page.getByText("进入工作台").click();
  await page.getByRole("button", { name: "新建主题" }).click();
  await page.getByPlaceholder(/开源推理框架/).fill("测试追踪");
  await page.getByLabel("langchain-ai/langgraph").check();
  await page.getByText("保存主题").click();
  await expect(page.getByText("主题已保存")).toBeVisible();
  await page.getByRole("navigation").getByText("追踪主题").click();
  await page
    .locator(".panel")
    .filter({ hasText: "测试追踪" })
    .getByText("立即运行")
    .click();
  await expect(page.locator(".reading")).toBeVisible({ timeout: 90000 });
  await expect(page.locator("pre")).toContainText("非 AI 摘录");
  await expect(page.locator("pre")).toContainText(
    "https://github.com/langchain-ai/langgraph/releases/",
  );
  const download = page.waitForEvent("download");
  await page.getByText("导出 Markdown").click();
  const file = await download;
  expect(fs.readFileSync(await file.path(), "utf-8")).toEqual(
    await page.locator("pre").textContent(),
  );
  await page.keyboard.press("Escape");
  await page.getByRole("navigation").getByText("情报概览").click();
  await expect(page.locator("article").first()).toBeVisible();
  await page.screenshot({ path: "../.runtime/desktop.png" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: "../.runtime/mobile.png" });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.getByRole("button", { name: "打开导航" }).click();
  await page.getByRole("navigation").getByText("情报库").click();
  await page
    .locator(".filters select")
    .first()
    .selectOption({ label: "测试追踪" });
  await page
    .locator("article .title")
    .filter({ hasText: "langchain-ai/langgraph" })
    .first()
    .click();
  await page.getByRole("button", { name: "追问", exact: true }).click();
  await page.getByText("开始检索").click();
  await expect(page.locator("pre")).toContainText("https://github.com/", {
    timeout: 30000,
  });
  expect(errors).toEqual([]);
});
