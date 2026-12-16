"use client";

import { useCallback, useEffect, useState } from "react";
import { Button, Card } from "@/components/ui";
import { apiFetch } from "@/lib/apiFetch";

const API = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

const TEXT = {
  zh: {
    title: "AI 使用监控",
    subtitle: "预算硬上限按 Asia/Shanghai 时区重置（每日 00:00 / 每月 1 日）。费用为 USD 估算值，不是 DeepSeek 实际扣费。",
    unauthorized: "需要管理员权限",
    error: "加载失败，请稍后重试",
    budgets: "预算硬上限（服务端强制）",
    globalDaily: "全站每日",
    globalMonthly: "全站每月",
    userDailyCap: "单用户每日",
    used: "已用",
    remaining: "剩余",
    summary: "汇总",
    today: "今日",
    last7d: "近 7 天",
    last30d: "近 30 天",
    requests: "请求数",
    estimatedCost: "估算费用",
    alerts: "告警",
    noAlerts: "无告警",
    users: "用户用量（按估算费用排序）",
    email: "账号",
    status: "状态",
    active: "正常",
    banned: "已封禁",
    aiPaused: "AI 已暂停",
    adminTag: "管理员",
    lastRequest: "最近调用",
    pauseAi: "暂停 AI",
    resumeAi: "恢复 AI",
    ban: "封禁账号",
    unban: "解封账号",
    reasonPlaceholder: "原因（写入审计记录）",
    confirmPause: "确认暂停该用户的 AI 使用？（服务端立即生效）",
    confirmResume: "确认恢复该用户的 AI 使用？",
    confirmBan: "确认封禁该账号？封禁后所有 API 立即返回 403。",
    confirmUnban: "确认解封该账号？",
    actionFailed: "操作失败",
    noUsage: "当前时间范围内没有 AI 调用记录",
    reload: "刷新",
  },
  en: {
    title: "AI Usage Monitor",
    subtitle: "Hard budget caps reset on Asia/Shanghai midnight (daily) and the 1st (monthly). Costs are USD estimates, not DeepSeek's actual charges.",
    unauthorized: "Admin access required",
    error: "Failed to load, please retry",
    budgets: "Hard budget caps (server-enforced)",
    globalDaily: "Global daily",
    globalMonthly: "Global monthly",
    userDailyCap: "Per-user daily",
    used: "Used",
    remaining: "Remaining",
    summary: "Summary",
    today: "Today",
    last7d: "Last 7d",
    last30d: "Last 30d",
    requests: "Requests",
    estimatedCost: "Est. cost",
    alerts: "Alerts",
    noAlerts: "No alerts",
    users: "User usage (sorted by estimated cost)",
    email: "Account",
    status: "Status",
    active: "Active",
    banned: "Banned",
    aiPaused: "AI paused",
    adminTag: "Admin",
    lastRequest: "Last request",
    pauseAi: "Pause AI",
    resumeAi: "Resume AI",
    ban: "Ban account",
    unban: "Unban account",
    reasonPlaceholder: "Reason (written to audit log)",
    confirmPause: "Pause AI for this user? Takes effect server-side immediately.",
    confirmResume: "Resume AI for this user?",
    confirmBan: "Ban this account? Every API call will return 403 immediately.",
    confirmUnban: "Unban this account?",
    actionFailed: "Action failed",
    noUsage: "No AI usage in this window",
    reload: "Reload",
  },
  ja: {
    title: "AI 利用モニター",
    subtitle: "ハード上限は Asia/Shanghai 時間でリセット（毎日 00:00 / 毎月 1 日）。費用は USD の見積もりで、DeepSeek の実際の請求ではありません。",
    unauthorized: "管理者権限が必要です",
    error: "読み込み失敗。再試行してください",
    budgets: "ハード予算上限（サーバー強制）",
    globalDaily: "全サイト日次",
    globalMonthly: "全サイト月次",
    userDailyCap: "ユーザー日次",
    used: "使用済み",
    remaining: "残り",
    summary: "サマリー",
    today: "今日",
    last7d: "過去 7 日",
    last30d: "過去 30 日",
    requests: "リクエスト数",
    estimatedCost: "見積費用",
    alerts: "アラート",
    noAlerts: "アラートなし",
    users: "ユーザー別利用（見積費用順）",
    email: "アカウント",
    status: "状態",
    active: "正常",
    banned: "BAN 済み",
    aiPaused: "AI 停止中",
    adminTag: "管理者",
    lastRequest: "最終呼び出し",
    pauseAi: "AI 停止",
    resumeAi: "AI 再開",
    ban: "アカウント BAN",
    unban: "BAN 解除",
    reasonPlaceholder: "理由（監査ログに記録）",
    confirmPause: "このユーザーの AI を停止しますか？（サーバー側で即時有効）",
    confirmResume: "このユーザーの AI を再開しますか？",
    confirmBan: "このアカウントを BAN しますか？全 API が即時 403 を返します。",
    confirmUnban: "このアカウントの BAN を解除しますか？",
    actionFailed: "操作失敗",
    noUsage: "この期間の AI 利用記録はありません",
    reload: "更新",
  },
  de: {
    title: "AI-Nutzungsmonitor",
    subtitle: "Harte Budgetgrenzen gelten nach Asia/Shanghai-Zeit (täglich 00:00 / monatlich am 1.). Kosten sind USD-Schätzungen, keine DeepSeek-Abrechnung.",
    unauthorized: "Admin-Zugriff erforderlich",
    error: "Laden fehlgeschlagen, bitte erneut versuchen",
    budgets: "Harte Budgetgrenzen (serverseitig erzwungen)",
    globalDaily: "Global täglich",
    globalMonthly: "Global monatlich",
    userDailyCap: "Pro Nutzer/Tag",
    used: "Verbraucht",
    remaining: "Verbleibend",
    summary: "Zusammenfassung",
    today: "Heute",
    last7d: "Letzte 7 Tage",
    last30d: "Letzte 30 Tage",
    requests: "Anfragen",
    estimatedCost: "Geschätzte Kosten",
    alerts: "Warnungen",
    noAlerts: "Keine Warnungen",
    users: "Nutzung pro Konto (nach geschätzten Kosten)",
    email: "Konto",
    status: "Status",
    active: "Aktiv",
    banned: "Gesperrt",
    aiPaused: "AI pausiert",
    adminTag: "Admin",
    lastRequest: "Letzte Anfrage",
    pauseAi: "AI pausieren",
    resumeAi: "AI fortsetzen",
    ban: "Konto sperren",
    unban: "Entsperren",
    reasonPlaceholder: "Grund (in Audit-Log geschrieben)",
    confirmPause: "AI für diesen Nutzer pausieren? Gilt serverseitig sofort.",
    confirmResume: "AI für diesen Nutzer fortsetzen?",
    confirmBan: "Dieses Konto sperren? Jede API-Anfrage gibt sofort 403 zurück.",
    confirmUnban: "Sperre für dieses Konto aufheben?",
    actionFailed: "Aktion fehlgeschlagen",
    noUsage: "Keine AI-Nutzung in diesem Zeitraum",
    reload: "Aktualisieren",
  },
} as const;

interface UsageUser {
  user_id: number;
  email: string | null;
  is_admin: boolean;
  banned: boolean;
  ai_paused: boolean;
  models: Record<string, Record<string, number>>;
  totals: { requests: number; prompt_tokens: number; completion_tokens: number; tokens: number; reserved_tokens: number; estimated_cost_micros: number };
  last_request_at: string | null;
}

interface UsageReport {
  timezone: string;
  days: number;
  summary: Record<string, { requests: number; tokens: number; reserved_tokens: number; estimated_cost_micros: number }>;
  budgets: {
    global_daily: { cap_micros: number | null; used_micros: number; remaining_micros: number | null };
    global_monthly: { cap_micros: number | null; used_micros: number; remaining_micros: number | null };
    user_daily_cap_micros: number | null;
    stuck_reserved: number;
    alerts: string[];
  };
  users: UsageUser[];
}

function formatAlert(alert: string): string {
  const [code, first, second] = alert.split(":");
  switch (code) {
    case "global_daily_budget_near": return "全站每日预算已使用 80% 以上，请留意剩余额度。";
    case "global_daily_budget_exceeded": return "全站每日预算已达到上限，新的 AI 请求将被拒绝。";
    case "global_monthly_budget_near": return "全站每月预算已使用 80% 以上，请留意剩余额度。";
    case "global_monthly_budget_exceeded": return "全站每月预算已达到上限，新的 AI 请求将被拒绝。";
    case "reserved_stuck": return `有 ${first ?? "部分"} 笔 AI 请求预留超过 30 分钟未完成，请检查调用状态。`;
    case "user_high_frequency": return `用户 #${first ?? "未知"} 近 1 小时调用超过 20 次（当前 ${second ?? "未知"} 次），请检查是否异常。`;
    default: return "发现一项需要检查的 AI 费用告警。";
  }
}

function usd(micros: number | null | undefined): string {
  if (micros === null || micros === undefined) return "—";
  return `$${(micros / 1_000_000).toFixed(4)}`;
}

export default function AdminAiSpendPage() {
  const T = (key: keyof (typeof TEXT)["zh"]) => TEXT.zh[key];
  const [days, setDays] = useState(7);
  const [report, setReport] = useState<UsageReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await apiFetch(`${API}/api/admin/ai-spend/usage?days=${days}`);
      if (response.status === 401 || response.status === 403) {
        throw new Error(TEXT.zh.unauthorized);
      }
      if (!response.ok) throw new Error(TEXT.zh.error);
      setReport(await response.json());
    } catch (e) {
      setError(e instanceof Error ? e.message : TEXT.zh.error);
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => { load(); }, [load]);

  async function mutate(userId: number, action: "ai-pause" | "ban", body: { paused?: boolean; banned?: boolean }) {
    const texts = TEXT.zh;
    const confirmMessage = action === "ban" ? (body.banned ? texts.confirmBan : texts.confirmUnban) : (body.paused ? texts.confirmPause : texts.confirmResume);
    if (!window.confirm(confirmMessage)) return;
    const reason = window.prompt(texts.reasonPlaceholder, "") ?? "";
    try {
      const response = await apiFetch(`${API}/api/admin/users/${userId}/${action}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...body, reason }),
      });
      if (!response.ok) throw new Error(texts.actionFailed);
      await load();
    } catch (e) {
      window.alert(e instanceof Error ? e.message : texts.actionFailed);
    }
  }

  const budgets = report?.budgets;

  return (
    <main className="editorial-page min-h-screen overflow-x-clip">
      <div className="editorial-container max-w-6xl space-y-8 px-4 py-12 md:px-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold text-ink">{T("title")}</h1>
            <p className="mt-1 text-sm text-secondary">{T("subtitle")}</p>
          </div>
          <div className="flex items-center gap-2">
            <select value={days} onChange={(e) => setDays(Number(e.target.value))} className="rounded-control border border-border bg-surface px-3 py-2 text-sm">
              <option value={1}>1天</option>
              <option value={7}>7天</option>
              <option value={30}>30天</option>
            </select>
            <Button onClick={load}>{T("reload")}</Button>
          </div>
        </div>

        {error && <div className="rounded-control border border-danger/20 bg-danger/5 px-4 py-3 text-sm text-danger">{error}</div>}
        {loading && <p className="text-sm text-secondary">…</p>}

        {report && budgets && (
          <>
            <Card variant="editorial" className="p-6">
              <h2 className="text-lg font-semibold text-ink">{T("budgets")}</h2>
              <div className="mt-4 grid gap-4 sm:grid-cols-3">
                <div>
                  <p className="text-sm text-secondary">{T("globalDaily")}</p>
                  <p className="text-xl font-semibold text-ink">{usd(budgets.global_daily.used_micros)} / {usd(budgets.global_daily.cap_micros)}</p>
                  <p className="text-xs text-secondary">{T("remaining")}: {usd(budgets.global_daily.remaining_micros)}</p>
                </div>
                <div>
                  <p className="text-sm text-secondary">{T("globalMonthly")}</p>
                  <p className="text-xl font-semibold text-ink">{usd(budgets.global_monthly.used_micros)} / {usd(budgets.global_monthly.cap_micros)}</p>
                  <p className="text-xs text-secondary">{T("remaining")}: {usd(budgets.global_monthly.remaining_micros)}</p>
                </div>
                <div>
                  <p className="text-sm text-secondary">{T("userDailyCap")}</p>
                  <p className="text-xl font-semibold text-ink">{usd(budgets.user_daily_cap_micros)}</p>
                </div>
              </div>
            </Card>

            <Card variant="editorial" className="p-6">
              <h2 className="text-lg font-semibold text-ink">{T("alerts")}</h2>
              {budgets.alerts.length === 0
                ? <p className="mt-2 text-sm text-secondary">{T("noAlerts")}</p>
                : <ul className="mt-2 space-y-1 text-sm text-warning">{budgets.alerts.map((a) => <li key={a}>{formatAlert(a)}</li>)}</ul>}
            </Card>

            <Card variant="editorial" className="p-6">
              <h2 className="text-lg font-semibold text-ink">{T("summary")}</h2>
              <div className="mt-4 grid gap-4 sm:grid-cols-3">
                {(["today", "last7d", "last30d"] as const).map((key) => (
                  <div key={key}>
                    <p className="text-sm text-secondary">{T(key)}</p>
                    <p className="text-sm text-ink">{report.summary[key].requests} · 已记录 {report.summary[key].tokens.toLocaleString()} Token · 预留 {report.summary[key].reserved_tokens.toLocaleString()} Token · 估算费用 {usd(report.summary[key].estimated_cost_micros)}</p>
                  </div>
                ))}
              </div>
            </Card>

            <Card variant="editorial" className="p-6">
              <h2 className="text-lg font-semibold text-ink">{T("users")}</h2>
              {report.users.length === 0 ? (
                <p className="mt-2 text-sm text-secondary">{T("noUsage")}</p>
              ) : (
                <div className="mt-4 space-y-6">
                  {report.users.map((u) => (
                    <div key={u.user_id} className="rounded-control border border-border p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2 text-sm">
                          <span className="font-semibold text-ink">#{u.user_id}</span>
                          <span className="text-secondary">{u.email ?? "—"}</span>
                          {u.is_admin && <span className="rounded-full bg-accent-soft px-2 py-0.5 text-xs text-ink">{T("adminTag")}</span>}
                          <span className={`rounded-full px-2 py-0.5 text-xs ${u.banned ? "bg-danger/10 text-danger" : u.ai_paused ? "bg-warning/10 text-warning" : "bg-success/10 text-success"}`}>
                            {u.banned ? T("banned") : u.ai_paused ? T("aiPaused") : T("active")}
                          </span>
                        </div>
                        <div className="flex gap-2">
                          <Button variant="secondary" onClick={() => mutate(u.user_id, "ai-pause", { paused: !u.ai_paused })}>
                            {u.ai_paused ? T("resumeAi") : T("pauseAi")}
                          </Button>
                          <Button variant="secondary" onClick={() => mutate(u.user_id, "ban", { banned: !u.banned })}>
                            {u.banned ? T("unban") : T("ban")}
                          </Button>
                        </div>
                      </div>
                      <p className="mt-2 text-xs text-secondary">
                        {T("requests")}: {u.totals.requests} · 输入 {u.totals.prompt_tokens.toLocaleString()} / 输出 {u.totals.completion_tokens.toLocaleString()} / 已记录 {u.totals.tokens.toLocaleString()} Token · 预留 {u.totals.reserved_tokens.toLocaleString()} Token · {T("estimatedCost")}: {usd(u.totals.estimated_cost_micros)} · {T("lastRequest")}: {u.last_request_at ?? "—"}
                      </p>
                      <ul className="mt-2 space-y-1 text-xs text-secondary">
                        {Object.entries(u.models).map(([model, info]) => (
                          <li key={model}>
                            {model}: {info.completed} 次成功 / {info.failed} 次失败 / {info.rejected} 次拒绝 / {info.reserved} 笔处理中 · 已记录 {info.tokens.toLocaleString()} Token · 预留 {info.reserved_tokens.toLocaleString()} Token · {usd(info.estimated_cost_micros)}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </>
        )}
      </div>
    </main>
  );
}
