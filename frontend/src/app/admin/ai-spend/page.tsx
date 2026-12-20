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
    priceSection: "模型价格设置",
    priceUnitNote: "价格单位统一为 USD / 1M tokens；仅用于费用估算与预算计量，不会改变实际调用的模型。",
    modelName: "模型名称",
    apiId: "API 模型标识",
    cachedInputPrice: "缓存命中输入价",
    missInputPrice: "未命中输入价",
    outputPrice: "输出价",
    priceStatus: "状态",
    priceActive: "生效中",
    priceInactive: "已停用",
    version: "版本",
    updatedAt: "最近更新",
    updatedBy: "修改人",
    actions: "操作",
    edit: "编辑",
    deactivate: "停用",
    activate: "启用",
    addPrice: "新增模型价格",
    editPrice: "编辑模型价格",
    savePrice: "保存",
    cancel: "取消",
    reasonField: "变更原因（写入审计记录）",
    confirmSave: "请确认以下变更：",
    confirmDeactivate: "确认停用该模型价格？停用后该模型的新 AI 请求将被拒绝。",
    confirmActivate: "确认启用该模型价格？",
    savedOk: "保存成功",
    versionConflict: "该价格已被其他管理员修改（版本冲突），请刷新后重试。",
    duplicateApiId: "已存在相同 API 标识的生效价格。",
    requiredField: "请完整填写所有字段。",
    invalidNumber: "价格必须为大于 0 的数字（USD / 1M tokens）。",
    history: "修改历史",
    noHistory: "暂无修改记录",
    noPrices: "尚未配置任何模型价格",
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

interface PriceRow {
  id: number;
  model_api_id: string;
  display_name: string;
  cached_input_price_micros: number;
  input_miss_price_micros: number;
  output_price_micros: number;
  is_active: boolean;
  version: number;
  updated_at: string | null;
  updated_by_email: string | null;
}

interface PriceHistoryRow {
  model_api_id: string;
  display_name: string;
  cached_input_price_micros: number;
  input_miss_price_micros: number;
  output_price_micros: number;
  is_active: boolean;
  version: number;
  change_type: string;
  changed_by_email: string | null;
  changed_at: string | null;
}

interface PriceFormState {
  id: number | null;
  version: number;
  model_api_id: string;
  display_name: string;
  cached: string;
  miss: string;
  out: string;
  is_active: boolean;
}

const EMPTY_PRICE_FORM: PriceFormState = {
  id: null,
  version: 0,
  model_api_id: "",
  display_name: "",
  cached: "",
  miss: "",
  out: "",
  is_active: true,
};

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
  const [prices, setPrices] = useState<PriceRow[]>([]);
  const [history, setHistory] = useState<PriceHistoryRow[]>([]);
  const [priceForm, setPriceForm] = useState<PriceFormState | null>(null);
  const [priceMessage, setPriceMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [usageRes, pricesRes, historyRes] = await Promise.all([
        apiFetch(`${API}/api/admin/ai-spend/usage?days=${days}`),
        apiFetch(`${API}/api/admin/ai-model-prices`),
        apiFetch(`${API}/api/admin/ai-model-prices/history?limit=20`),
      ]);
      if (usageRes.status === 401 || usageRes.status === 403) {
        throw new Error(TEXT.zh.unauthorized);
      }
      if (!usageRes.ok) throw new Error(TEXT.zh.error);
      setReport(await usageRes.json());
      if (pricesRes.ok) setPrices((await pricesRes.json()).prices ?? []);
      if (historyRes.ok) setHistory((await historyRes.json()).history ?? []);
    } catch (e) {
      setError(e instanceof Error ? e.message : TEXT.zh.error);
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => { load(); }, [load]);

  function usd1m(micros: number | null | undefined): string {
    if (micros === null || micros === undefined) return "—";
    return `$${(micros / 1_000_000).toFixed(4)}`;
  }

  function startNewPrice() { setPriceForm({ ...EMPTY_PRICE_FORM }); setPriceMessage(null); }
  function startEditPrice(p: PriceRow) {
    setPriceForm({ id: p.id, version: p.version, model_api_id: p.model_api_id, display_name: p.display_name,
      cached: (p.cached_input_price_micros / 1_000_000).toString(), miss: (p.input_miss_price_micros / 1_000_000).toString(),
      out: (p.output_price_micros / 1_000_000).toString(), is_active: p.is_active });
    setPriceMessage(null);
  }

  async function savePrice() {
    if (!priceForm) return;
    const texts = TEXT.zh;
    const cached = Number(priceForm.cached);
    const miss = Number(priceForm.miss);
    const out = Number(priceForm.out);
    if (![cached, miss, out].every((v) => Number.isFinite(v) && v > 0)) {
      setPriceMessage(texts.invalidNumber);
      return;
    }
    const changes: string[] = [];
    if (priceForm.id === null) {
      changes.push(`新增 ${priceForm.display_name}（${priceForm.model_api_id}）`);
      changes.push(`缓存命中 $${cached} / 未命中 $${miss} / 输出 $${out}（USD / 1M tokens）`);
    } else {
      const old = prices.find((p) => p.id === priceForm.id);
      if (old) {
        if (old.display_name !== priceForm.display_name) changes.push(`名称：${old.display_name} → ${priceForm.display_name}`);
        if (old.cached_input_price_micros !== Math.round(cached * 1_000_000)) changes.push(`缓存命中：${usd1m(old.cached_input_price_micros)} → $${cached}`);
        if (old.input_miss_price_micros !== Math.round(miss * 1_000_000)) changes.push(`未命中：${usd1m(old.input_miss_price_micros)} → $${miss}`);
        if (old.output_price_micros !== Math.round(out * 1_000_000)) changes.push(`输出：${usd1m(old.output_price_micros)} → $${out}`);
        if (old.is_active !== priceForm.is_active) changes.push(priceForm.is_active ? "状态：停用 → 生效" : "状态：生效 → 停用");
      } else {
        changes.push(`更新 ${priceForm.model_api_id}`);
      }
      changes.push(`版本：${priceForm.version} → ${priceForm.version + 1}`);
    }
    if (!window.confirm(`${texts.confirmSave}\n${changes.join("\n")}`)) return;
    const reason = window.prompt(texts.reasonField, "") ?? "";
    try {
      const response = priceForm.id === null
        ? await apiFetch(`${API}/api/admin/ai-model-prices`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ model_api_id: priceForm.model_api_id.trim(), display_name: priceForm.display_name.trim(),
              cached_input_price_usd_per_1m: cached, input_miss_price_usd_per_1m: miss, output_price_usd_per_1m: out }),
          })
        : await apiFetch(`${API}/api/admin/ai-model-prices/${priceForm.id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ display_name: priceForm.display_name.trim(),
              cached_input_price_usd_per_1m: cached, input_miss_price_usd_per_1m: miss, output_price_usd_per_1m: out,
              is_active: priceForm.is_active, expected_version: priceForm.version, reason }),
          });
      if (response.status === 409) throw new Error(TEXT.zh.versionConflict);
      if (response.status === 400) {
        const detail = await response.json().catch(() => null);
        throw new Error(detail?.detail === "price_must_be_positive" ? texts.invalidNumber : (detail?.detail === "duplicate_model_api_id" ? texts.duplicateApiId : texts.actionFailed));
      }
      if (!response.ok) throw new Error(texts.actionFailed);
      setPriceForm(null);
      setPriceMessage(texts.savedOk);
      await load();
    } catch (e) {
      setPriceMessage(e instanceof Error ? e.message : texts.actionFailed);
    }
  }

  async function togglePriceActive(p: PriceRow) {
    const texts = TEXT.zh;
    if (!window.confirm(p.is_active ? texts.confirmDeactivate : texts.confirmActivate)) return;
    const reason = window.prompt(texts.reasonField, "") ?? "";
    try {
      const response = await apiFetch(`${API}/api/admin/ai-model-prices/${p.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: !p.is_active, expected_version: p.version, reason }),
      });
      if (response.status === 409) throw new Error(TEXT.zh.versionConflict);
      if (!response.ok) throw new Error(texts.actionFailed);
      setPriceMessage(texts.savedOk);
      await load();
    } catch (e) {
      setPriceMessage(e instanceof Error ? e.message : texts.actionFailed);
    }
  }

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
              <h2 className="text-lg font-semibold text-ink">{T("priceSection")}</h2>
              <p className="mt-1 text-xs text-secondary">{T("priceUnitNote")}</p>
              <div className="mt-4 flex items-center justify-between gap-3">
                <span className="text-sm text-secondary">{T("priceStatus")}: {prices.filter((p) => p.is_active).length} {T("priceActive")} / {prices.filter((p) => !p.is_active).length} {T("priceInactive")}</span>
                <Button onClick={startNewPrice}>{T("addPrice")}</Button>
              </div>
              {priceMessage && <p className="mt-3 text-sm font-medium text-ink">{priceMessage}</p>}
              {prices.length === 0
                ? <p className="mt-3 text-sm text-secondary">{T("noPrices")}</p>
                : (
                  <div className="mt-4 overflow-x-auto">
                    <table className="w-full min-w-[760px] text-sm">
                      <thead><tr className="border-b border-border text-left text-caption text-secondary">
                        <th className="px-3 py-2">{T("modelName")}</th>
                        <th className="px-3 py-2">{T("apiId")}</th>
                        <th className="px-3 py-2">{T("cachedInputPrice")}</th>
                        <th className="px-3 py-2">{T("missInputPrice")}</th>
                        <th className="px-3 py-2">{T("outputPrice")}</th>
                        <th className="px-3 py-2">{T("priceStatus")}</th>
                        <th className="px-3 py-2">{T("version")}</th>
                        <th className="px-5 py-2">{T("updatedAt")}</th>
                        <th className="px-5 py-2">{T("actions")}</th>
                      </tr></thead>
                      <tbody>
                        {prices.map((p) => (
                          <tr key={p.id} className="border-b border-border last:border-none">
                            <td className="px-3 py-2 font-medium text-ink">{p.display_name}</td>
                            <td className="px-3 py-2 font-mono text-xs text-secondary">{p.model_api_id}</td>
                            <td className="px-3 py-2 text-secondary">{usd1m(p.cached_input_price_micros)}</td>
                            <td className="px-3 py-2 text-secondary">{usd1m(p.input_miss_price_micros)}</td>
                            <td className="px-3 py-2 text-secondary">{usd1m(p.output_price_micros)}</td>
                            <td className="px-3 py-2">
                              <span className={`rounded-full px-2 py-0.5 text-xs ${p.is_active ? "bg-success/10 text-success" : "bg-warning/10 text-warning"}`}>
                                {p.is_active ? T("priceActive") : T("priceInactive")}
                              </span>
                            </td>
                            <td className="px-3 py-2 text-secondary">{p.version}</td>
                            <td className="px-5 py-2 text-xs text-secondary">
                              {p.updated_at ? p.updated_at.slice(0, 16).replace("T", " ") : "—"}
                              {p.updated_by_email ? ` · ${p.updated_by_email}` : ""}
                            </td>
                            <td className="px-5 py-2">
                              <div className="flex gap-2">
                                <Button variant="secondary" onClick={() => startEditPrice(p)}>{T("edit")}</Button>
                                <Button variant="secondary" onClick={() => togglePriceActive(p)}>{p.is_active ? T("deactivate") : T("activate")}</Button>
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
            </Card>

            {priceForm && (
              <Card variant="editorial" className="p-6">
                <h2 className="text-lg font-semibold text-ink">{priceForm.id === null ? T("addPrice") : T("editPrice")}</h2>
                <p className="mt-1 text-xs text-secondary">{T("priceUnitNote")}</p>
                <div className="mt-4 grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="text-sm text-secondary" htmlFor="price-api-id">{T("apiId")}</label>
                    <input id="price-api-id" value={priceForm.model_api_id} readOnly={priceForm.id !== null}
                      onChange={(e) => setPriceForm({ ...priceForm, model_api_id: e.target.value })}
                      className="mt-1 w-full rounded-control border border-border bg-surface px-3 py-2 text-sm font-mono text-ink" />
                  </div>
                  <div>
                    <label className="text-sm text-secondary" htmlFor="price-display-name">{T("modelName")}</label>
                    <input id="price-display-name" value={priceForm.display_name}
                      onChange={(e) => setPriceForm({ ...priceForm, display_name: e.target.value })}
                      className="mt-1 w-full rounded-control border border-border bg-surface px-3 py-2 text-sm text-ink" />
                  </div>
                  <div>
                    <label className="text-sm text-secondary" htmlFor="price-cached">{T("cachedInputPrice")}（USD / 1M tokens）</label>
                    <input id="price-cached" type="number" min="0" step="0.000001" value={priceForm.cached}
                      onChange={(e) => setPriceForm({ ...priceForm, cached: e.target.value })}
                      className="mt-1 w-full rounded-control border border-border bg-surface px-3 py-2 text-sm text-ink" />
                  </div>
                  <div>
                    <label className="text-sm text-secondary" htmlFor="price-miss">{T("missInputPrice")}（USD / 1M tokens）</label>
                    <input id="price-miss" type="number" min="0" step="0.000001" value={priceForm.miss}
                      onChange={(e) => setPriceForm({ ...priceForm, miss: e.target.value })}
                      className="mt-1 w-full rounded-control border border-border bg-surface px-3 py-2 text-sm text-ink" />
                  </div>
                  <div>
                    <label className="text-sm text-secondary" htmlFor="price-output">{T("outputPrice")}（USD / 1M tokens）</label>
                    <input id="price-output" type="number" min="0" step="0.000001" value={priceForm.out}
                      onChange={(e) => setPriceForm({ ...priceForm, out: e.target.value })}
                      className="mt-1 w-full rounded-control border border-border bg-surface px-3 py-2 text-sm text-ink" />
                  </div>
                  {priceForm.id !== null && (
                    <div>
                      <label className="text-sm text-secondary" htmlFor="price-active">{T("priceStatus")}</label>
                      <select id="price-active" value={priceForm.is_active ? "1" : "0"}
                        onChange={(e) => setPriceForm({ ...priceForm, is_active: e.target.value === "1" })}
                        className="mt-1 w-full rounded-control border border-border bg-surface px-3 py-2 text-sm text-ink">
                        <option value="1">{T("priceActive")}</option>
                        <option value="0">{T("priceInactive")}</option>
                      </select>
                    </div>
                  )}
                </div>
                <div className="mt-5 flex gap-3">
                  <Button onClick={savePrice}>{T("savePrice")}</Button>
                  <Button variant="secondary" onClick={() => setPriceForm(null)}>{T("cancel")}</Button>
                </div>
              </Card>
            )}

            {history.length > 0 && (
              <Card variant="editorial" className="p-6">
                <h2 className="text-lg font-semibold text-ink">{T("history")}</h2>
                <div className="mt-4 overflow-x-auto">
                  <table className="w-full min-w-[720px] text-sm">
                    <thead><tr className="border-b border-border text-left text-caption text-secondary">
                      <th className="px-3 py-2">{T("apiId")}</th>
                      <th className="px-3 py-2">{T("cachedInputPrice")}</th>
                      <th className="px-3 py-2">{T("missInputPrice")}</th>
                      <th className="px-3 py-2">{T("outputPrice")}</th>
                      <th className="px-3 py-2">{T("priceStatus")}</th>
                      <th className="px-3 py-2">{T("version")}</th>
                      <th className="px-3 py-2">{T("updatedBy")}</th>
                      <th className="px-5 py-2">{T("updatedAt")}</th>
                    </tr></thead>
                    <tbody>
                      {history.map((row, index) => (
                        <tr key={`${row.model_api_id}-${row.version}-${index}`} className="border-b border-border last:border-none">
                          <td className="px-3 py-2 font-mono text-xs text-secondary">{row.model_api_id}</td>
                          <td className="px-3 py-2 text-secondary">{usd1m(row.cached_input_price_micros)}</td>
                          <td className="px-3 py-2 text-secondary">{usd1m(row.input_miss_price_micros)}</td>
                          <td className="px-3 py-2 text-secondary">{usd1m(row.output_price_micros)}</td>
                          <td className="px-3 py-2 text-secondary">{row.is_active ? T("priceActive") : T("priceInactive")}</td>
                          <td className="px-3 py-2 text-secondary">{row.version}</td>
                          <td className="px-3 py-2 text-secondary">{row.changed_by_email ?? "—"}</td>
                          <td className="px-5 py-2 text-xs text-secondary">{row.changed_at ? row.changed_at.slice(0, 16).replace("T", " ") : "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            )}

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
