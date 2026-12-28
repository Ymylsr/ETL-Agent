export type Row = Record<string, any>;
export const roles: Record<string, string> = {
  maker: "数据工程师",
  checker: "数据审批人",
  security: "安全审批人",
  operator: "系统操作员",
  auditor: "审计人员",
};
export const labels: Record<string, string> = {
  restored: "已恢复备份",
  restoring: "恢复中",
  pending: "审批中",
  approved: "待执行",
  rejected: "已驳回",
  committed: "已提交",
  queued: "排队中",
  submitting: "提交中",
  running: "运行中",
  publishing: "发布中",
  succeeded: "已发布",
  stopping: "停止中",
  stopped: "已停止",
  failed: "失败",
  rolling_back: "回滚中",
  rolled_back: "已回滚",
  paused: "已暂停",
  pausing: "暂停中",
  resuming: "恢复中",
  reconciling: "待对账",
};
export const num = (n?: number) =>
  n == null ? "—" : n.toLocaleString("zh-CN");
export const rate = (n?: number) =>
  n == null ? "—" : +(100 * n).toFixed(2) + "%";
export const date = (s: string) =>
  s ? new Date(s).toLocaleString("zh-CN", { hour12: false }) : "—";
export const short = (s?: string) => s?.slice(0, 10) || "—";
export const pretty = (o: unknown) => JSON.stringify(o, null, 2);
export function download(name: string, obj: unknown) {
  const el = document.createElement("a");
  el.href = URL.createObjectURL(
    new Blob([pretty(obj)], { type: "application/json" }),
  );
  el.download = name + ".json";
  el.click();
  setTimeout(() => URL.revokeObjectURL(el.href), 1000);
}
export async function api(url: string, body?: unknown, key?: string) {
  const headers: Record<string, string> = {};
  const form = body instanceof FormData;
  if (!form) headers["Content-Type"] = "application/json";
  if (key) headers["Idempotency-Key"] = key;
  const r = await fetch("/api/" + url, {
    method: body === undefined ? "GET" : "POST",
    body: form ? body : JSON.stringify(body),
    headers,
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    if (r.status === 401 && url !== "login")
      window.dispatchEvent(new Event("unauthorized"));
    throw Error(data.detail || "服务暂不可用，请检查运行日志");
  }
  return data;
}
