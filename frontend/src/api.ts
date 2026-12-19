export type Entry = Record<string, any>;
export const token = () => sessionStorage.getItem("radar") || "";
export async function api(
  path: string,
  data?: unknown,
  method = data === undefined ? "GET" : "POST",
) {
  const res = await fetch("/api/v1/" + path, {
    method,
    headers: {
      Authorization: "Bearer " + token(),
      "Content-Type": "application/json",
    },
    body: data === undefined ? undefined : JSON.stringify(data),
  });
  if (!res.ok) {
    if (res.status === 401) sessionStorage.removeItem("radar");
    throw Error((await res.json()).message || "服务暂时不可用");
  }
  if (path.endsWith("/export")) return res.blob();
  return res.json();
}
export function format(raw?: string, zone = "Asia/Shanghai") {
  if (!raw) return "时间未知";
  return new Intl.DateTimeFormat("zh-CN", {
    timeZone: zone,
    month: "2-digit",
    day: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(new Date(raw.endsWith("Z") ? raw : raw + "Z"));
}
export const labels: Record<string, string> = {
  partial: "部分完成",
  queued: "等待中",
  running: "运行中",
  succeeded: "已完成",
  cancelled: "已取消",
  failed: "失败",
  github: "GitHub",
  arxiv: "arXiv",
  rss: "RSS",
  url: "网页",
  scheduled: "定时日报",
  agent: "自主分析",
  news: "AI 热点",
  hn: "Hacker News",
  manual: "手动采集",
};
export function split(v: string) {
  return v
    .split(/[,，、\n]/)
    .map((i) => i.trim())
    .filter(Boolean);
}
export function active(r: Entry) {
  return ["running", "queued"].includes(r.status);
}
