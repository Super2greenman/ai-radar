import { test, expect } from "vitest";
import { format, split, active } from "./api";
test("UTC 和未知时间", () => {
  expect(format("2026-01-02T00:00:00")).toContain("08:00");
  expect(format()).toBe("时间未知");
});
test("中英文分隔", () =>
  expect(split("a,b， c、d")).toEqual(["a", "b", "c", "d"]));
test("运行状态", () => {
  expect(active({ status: "queued" })).toBe(true);
  expect(active({ status: "partial" })).toBe(false);
});
