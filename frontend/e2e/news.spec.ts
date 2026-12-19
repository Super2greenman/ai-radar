import { test, expect } from "@playwright/test";
test("默认跨主题提问，真实热点与手机阅读", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await page.goto("/");
  await page.getByPlaceholder(/APP_SECRET/).fill(process.env.RADAR_TEST_TOKEN!);
  await page.getByText("进入工作台").click();
  await page.getByRole("navigation").getByText("Agent 工作台").click();
  const scope = page.getByRole("combobox", { name: "检索主题" });
  await expect(scope).toHaveValue("all");
  await scope.selectOption({ label: "研究论文" });
  await scope.selectOption({ label: "全部主题" });
  await page.locator("textarea").fill("最近有没有比较新的比较热点的AI咨询");
  await page.getByRole("button", { name: "开始检索" }).click();
  await expect(page.locator(".digest")).toBeVisible({ timeout: 120000 });
  await expect(page.locator(".digest section").first()).toBeVisible();
  const heatDetails = page.locator(".heat-details").first();
  await expect(heatDetails).toBeVisible();
  await heatDetails.locator("summary").click();
  await expect(heatDetails).toContainText("来源覆盖");
  await expect(page.getByText(/本次成功 .* 个来源/)).toBeVisible();
  await page.getByText("查看采集明细").click();
  await expect(page.locator(".collection li").first()).toBeVisible();
  await expect(page.locator(".digest a").first()).toHaveAttribute(
    "href",
    /^https?:/,
  );
  await page.screenshot({ path: "../.runtime/hot-desktop.png" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: "../.runtime/hot-mobile.png" });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.getByRole("button", { name: "继续追问" }).click();
  await expect(scope).toHaveValue("all");
  expect(errors).toEqual([]);
});
