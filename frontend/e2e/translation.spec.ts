import { expect, test } from "@playwright/test";

test("从情报详情和热点报告手动翻译，原文可对照", async ({ page }) => {
  const requests: string[] = [];
  const date = "2026-12-16T12:00:00Z";
  const item = {
    id: "item",
    title: "New inference model released",
    summary: "Version 2.0 adds new tools.",
    canonical_url: "https://example.org/release",
    published_at: date,
    fetched_at: date,
    kind: "rss",
    score: 80,
    source: "Example",
    related: [],
    meta: { trust: "项目方发布" },
  };
  const report = {
    id: "report",
    title: "AI 热点速览",
    created_at: date,
    count: 1,
    mode: "非 AI 摘录",
  };
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname.replace(
      "/api/v1/",
      "",
    );
    if (path.endsWith("/translation")) {
      expect(route.request().method()).toBe("POST");
      requests.push(path);
      return route.fulfill(
        requests.length === 1
          ? { status: 502, json: { message: "翻译暂时不可用，请稍后重试" } }
          : {
              json: { title: "新推理模型发布", excerpt: "2.0 版新增了工具。" },
            },
      );
    }
    const responses: Record<string, unknown> = {
      items: { total: 1, items: [item] },
      "items/item": {
        ...item,
        translation_available: true,
        reasons: {},
        chunks: [],
        versions: [
          {
            id: "version",
            observed_at: date,
            snapshot: { content: item.summary },
          },
        ],
      },
      settings: { timezone: "Asia/Shanghai", configured: true, allow_ai: true },
      reports: [report],
      "reports/report": {
        ...report,
        markdown: "# AI 热点速览",
        structured_content: {
          title: report.title,
          period: "2026-12-10 至 2026-12-17 · Asia/Shanghai",
          summary: [],
          evidence: {
            E1: {
              title: item.title,
              excerpt: item.summary,
              url: item.canonical_url,
              date,
              source: item.source,
              translation_available: true,
            },
          },
          gaps: [],
        },
      },
    };
    return route.fulfill({ json: responses[path] ?? [] });
  });

  await page.goto("/");
  await page.getByPlaceholder(/APP_SECRET/).fill(process.env.RADAR_TEST_TOKEN!);
  await page.getByRole("button", { name: "进入工作台" }).click();
  await page.getByRole("button", { name: item.title }).click();
  const detail = page.getByRole("dialog", { name: "情报详情" });
  const translate = detail.getByRole("button", { name: "翻译成中文" });
  await expect(translate).toBeVisible();
  expect(requests).toEqual([]);
  await translate.click();
  await expect(detail.getByRole("alert")).toContainText("翻译暂时不可用");
  await detail.getByRole("button", { name: "重试翻译" }).click();
  await expect(detail.getByText("2.0 版新增了工具。")).toBeVisible();
  await expect(
    detail.getByText(item.summary, { exact: true }).first(),
  ).toBeVisible();
  await detail.getByRole("button", { name: "收起译文" }).click();
  await expect(detail.getByText("2.0 版新增了工具。")).toBeHidden();
  await detail.getByRole("button", { name: "查看中文译文" }).click();
  await expect(detail.getByText("2.0 版新增了工具。")).toBeVisible();
  expect(requests).toEqual(
    Array(2).fill("items/item/versions/version/translation"),
  );
  await page.keyboard.press("Escape");
  await expect(detail).toBeHidden();

  await page.getByRole("navigation").getByText("报告中心").click();
  await page.getByRole("button", { name: /AI 热点速览/ }).click();
  const digest = page.getByRole("dialog", { name: "情报报告" });
  await page.setViewportSize({ width: 390, height: 844 });
  await digest.getByRole("button", { name: "翻译成中文" }).click();
  await expect(digest.getByText("新推理模型发布")).toBeVisible();
  expect(requests.at(-1)).toEqual("reports/report/evidence/E1/translation");
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});
