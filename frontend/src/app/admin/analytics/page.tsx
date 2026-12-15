"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Card } from "@/components/ui";
import { apiFetch } from "@/lib/apiFetch";
import { t } from "@/lib/i18n";

interface Summary {
  growth: {
    availability: string; reason?: string;
    total_events?: number; real_events?: number; test_events?: number;
    sources?: Array<{ source: string; landing_views: number; registers: number; conversion_rate: number | null }>;
    funnel?: {
      availability?: string;
      reason?: string;
      identity_type?: string;
      window_days?: number;
      stages?: Array<{ stage: string; count: number }>;
      conversion_rates?: Array<{ from: string; to: string; rate: number | null }>;
      conversion_to_result?: number | null;
    };
    registered_return?: {
      availability?: string;
      reason?: string | null;
      registered_users?: number;
      returning_users?: number;
      conversion_rate?: number | null;
      events_without_user_id?: number;
    };
  };
  access?: {
    summary?: {
      availability?: string;
      reason?: string;
      total_page_views?: number;
      sessions?: number;
      unique_ips?: number;
      anonymous_ids?: number;
      authenticated_users?: number;
      raw_ip_not_stored?: boolean;
      daily_trend?: Array<{ date: string; page_views: number; unique_ips: number; sessions: number }>;
    };
    ip_summary?: Array<{ ip_hash: string; page_views: number; sessions: number; raw_ip_not_stored: boolean }>;
    sources?: Array<{
      source: string; medium: string; term: string; page_views: number; sessions: number;
      registers: number; demo_opens: number; analysis_started: number; conversion_rate: number | null;
    }>;
  };
  feedback: {
    availability: string; reason?: string;
    total?: number; by_status?: Record<string, number>; processing_rate?: number | null;
  };
}

const API = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";


function formatAvailabilityReason(reason?: string | null): string {
  const labels: Record<string, string> = {
    not_configured: "该功能尚未配置", disabled: "该功能当前未启用",
    insufficient_data: "目前数据量不足", no_data: "暂时没有可用数据", "no data": "暂时没有可用数据", "no registered users": "统计范围内还没有注册用户", no_page_views: "所选时间范围内没有真实页面访问记录",
    unavailable: "数据服务暂时不可用", unknown: "暂时无法确定原因",
  };
  if (!reason) return "暂时无法确定原因";
  return labels[reason] ?? "数据暂时不可用，请稍后再试";
}


function formatSourceValue(value: string): string {
  const labels: Record<string, string> = {
    direct: "直接访问（未识别推广来源）", organic: "自然搜索", referral: "其他网站引荐",
    social: "社交媒体", email: "电子邮件", paid: "付费推广", unknown: "未提供",
    cpc: "付费点击", banner: "横幅广告", affiliate: "联盟推广",
  };
  return labels[value.toLowerCase()] ?? value;
}

function formatMetricName(value: string): string {
  const labels: Record<string, string> = {
    landing_view: "访问网站首页", landing_views: "访问网站首页", register: "完成注册", registered: "完成注册",
    demo_open: "打开体验演示", demo_opens: "打开体验演示", analysis_started: "开始数据分析",
    analysis_start: "开始数据分析", result_view: "查看分析结果", result_viewed: "查看分析结果", analysis_result_viewed: "查看分析结果",
    direct: "直接访问", organic: "自然搜索", referral: "其他网站推荐", social: "社交媒体",
    email: "电子邮件", paid: "付费推广", demo_completed: "完成体验演示", project_created: "创建项目",
    workbook_uploaded: "上传工作簿", action_created: "创建操作", action_executed: "执行操作",
    verification_completed: "完成验证", product_returned: "再次使用产品",
  };
  const normalized = value.trim().toLowerCase();
  if (labels[normalized]) return labels[normalized];
  return value.replace(/[_-]+/g, " ");
}

export default function AdminAnalyticsPage() {
  const T = (key: string, params?: Record<string, string | number>) => t("zh", key, params);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [range, setRange] = useState<"" | "7" | "30">("");

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const params = new URLSearchParams();
      if (range) params.set("start", new Date(Date.now() - Number(range) * 86400000).toISOString());
      const response = await apiFetch(`${API}/api/admin/analytics/summary?${params.toString()}`);
      if (response.status === 401 || response.status === 403) throw new Error(T("feedback.admin.unauthorized"));
      if (!response.ok) throw new Error(T("feedback.admin.error"));
      setSummary(await response.json());
    } catch (e) {
      setError(e instanceof Error ? e.message : T("feedback.admin.error"));
    } finally { setLoading(false); }
  }, [range]);

  useEffect(() => { void load(); }, [load]);

  return (
    <main className="min-h-screen bg-canvas">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-5 md:px-6">
          <div className="flex items-center gap-4">
            <Link href="/zh" className="text-sm text-secondary transition-colors hover:text-ink">{T("feedback.admin.back")}</Link>
            <h1 className="text-xl font-semibold tracking-tight text-ink md:text-2xl">{T("growth.admin.title")}</h1>
          </div>
          <div className="flex items-center gap-3">
            <select
              value={range}
              onChange={(event) => setRange(event.target.value as "" | "7" | "30")}
              className="rounded-control border border-border bg-surface px-3 py-1.5 text-sm text-ink"
            >
              <option value="">全部时间</option>
              <option value="7">最近 7 天</option>
              <option value="30">最近 30 天</option>
            </select>
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-5xl space-y-6 px-4 py-10 md:px-6">
        {error ? <p className="text-sm font-medium text-danger">{error}</p> : null}
        {loading ? <Card><p className="p-8 text-center text-sm text-secondary">{T("settings.loading")}</p></Card> : null}

        {summary ? (
          <>
            <Card>
              <div className="border-b border-border px-5 py-4"><p className="text-base font-semibold text-ink">网站访问情况</p></div>
              {summary.access?.summary?.availability === "unavailable" ? (
                <p className="px-5 py-8 text-sm text-secondary">暂时没有页面访问记录</p>
              ) : (
                <>
                  <div className="grid gap-4 px-5 py-5 sm:grid-cols-5">
                    <div><p className="text-caption text-secondary">页面浏览次数</p><p className="text-h3 text-ink">{summary.access?.summary?.total_page_views ?? "—"}</p></div>
                    <div><p className="text-caption text-secondary">访问会话数</p><p className="text-h3 text-ink">{summary.access?.summary?.sessions ?? "—"}</p></div>
                    <div><p className="text-caption text-secondary">匿名网络来源标识数</p><p className="text-h3 text-ink">{summary.access?.summary?.unique_ips ?? "—"}</p></div>
                    <div><p className="text-caption text-secondary">未登录访客标识数</p><p className="text-h3 text-ink">{summary.access?.summary?.anonymous_ids ?? "—"}</p></div>
                    <div><p className="text-caption text-secondary">登录用户数</p><p className="text-h3 text-ink">{summary.access?.summary?.authenticated_users ?? "—"}</p></div>
                  </div>
                  <p className="px-5 pb-4 text-caption text-secondary">为保护隐私，系统不保存原始 IP 地址。此处按匿名化来源标识汇总，同一来源可能对应多人；无法识别来源的访问会合并统计，因此不等同于真实人数。</p>
                  {summary.access?.summary?.daily_trend?.length ? (
                    <div className="overflow-x-auto border-t border-border">
                      <table className="w-full min-w-[520px] text-sm">
                        <thead><tr className="border-b border-border text-left text-caption text-secondary">
                          <th className="px-5 py-3">日期</th>
                          <th className="px-3 py-3">页面浏览次数</th>
                          <th className="px-3 py-3">匿名网络来源标识数</th>
                          <th className="px-5 py-3">访问会话数</th>
                        </tr></thead>
                        <tbody>
                          {summary.access?.summary?.daily_trend?.map((row) => (
                            <tr key={row.date} className="border-b border-border last:border-none">
                              <td className="px-5 py-3 text-ink">{row.date}</td>
                              <td className="px-3 py-3 text-secondary">{row.page_views}</td>
                              <td className="px-3 py-3 text-secondary">{row.unique_ips}</td>
                              <td className="px-5 py-3 text-secondary">{row.sessions}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : null}
                </>
              )}
            </Card>

            {summary.access?.ip_summary?.length ? (
              <Card>
                <div className="border-b border-border px-5 py-4"><p className="text-base font-semibold text-ink">访问来源明细</p></div>
                <div className="overflow-x-auto border-t border-border">
                  <table className="w-full min-w-[520px] text-sm">
                    <thead><tr className="border-b border-border text-left text-caption text-secondary">
                      <th className="px-5 py-3">匿名访问来源</th>
                      <th className="px-3 py-3">页面浏览次数</th>
                      <th className="px-5 py-3">访问会话数</th>
                    </tr></thead>
                    <tbody>
                      {summary.access.ip_summary.map((row, index) => (
                        <tr key={row.ip_hash} className="border-b border-border last:border-none">
                          <td className="px-5 py-3 text-ink">访问来源 {index + 1}</td>
                          <td className="px-3 py-3 text-secondary">{row.page_views}</td>
                          <td className="px-5 py-3 text-secondary">{row.sessions}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            ) : null}

            {summary.access?.sources?.length ? (
              <Card>
                <div className="border-b border-border px-5 py-4"><p className="text-base font-semibold text-ink">推广渠道效果</p></div>
                <div className="overflow-x-auto border-t border-border">
                  <table className="w-full min-w-[720px] text-sm">
                    <thead><tr className="border-b border-border text-left text-caption text-secondary">
                      <th className="px-5 py-3">推广来源</th>
                      <th className="px-3 py-3">推广方式</th>
                      <th className="px-3 py-3">推广关键词</th>
                      <th className="px-3 py-3">访问次数</th>
                      <th className="px-3 py-3">注册人数</th>
                      <th className="px-3 py-3">体验演示次数</th>
                      <th className="px-3 py-3">开始分析次数</th>
                      <th className="px-5 py-3">访问后开始分析的比例</th>
                    </tr></thead>
                    <tbody>
                      {summary.access.sources.map((row, index) => (
                        <tr key={`${row.source}-${row.medium}-${row.term}-${index}`} className="border-b border-border last:border-none">
                          <td className="px-5 py-3 font-medium text-ink">{formatSourceValue(row.source)}</td>
                          <td className="px-3 py-3 text-secondary">{formatSourceValue(row.medium)}</td>
                          <td className="px-3 py-3 text-secondary">{row.term === "unknown" ? "未提供" : row.term}</td>
                          <td className="px-3 py-3 text-secondary">{row.page_views}</td>
                          <td className="px-3 py-3 text-secondary">{row.registers}</td>
                          <td className="px-3 py-3 text-secondary">{row.demo_opens}</td>
                          <td className="px-3 py-3 text-secondary">{row.analysis_started}</td>
                          <td className="px-5 py-3 text-secondary">{row.conversion_rate == null ? "—" : `${Math.round(row.conversion_rate * 100)}%`}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            ) : null}

            <Card>
              <div className="border-b border-border px-5 py-4"><p className="text-base font-semibold text-ink">{T("growth.admin.growth")}</p></div>
              {summary.growth.availability === "unavailable" ? (
                <p className="px-5 py-8 text-sm text-secondary">{T("growth.admin.unavailable", { reason: formatAvailabilityReason(summary.growth.reason) })}</p>
              ) : (
                <div className="grid gap-4 px-5 py-5 sm:grid-cols-3">
                  <div><p className="text-caption text-secondary">{T("growth.admin.totalEvents")}</p><p className="text-h3 text-ink">{summary.growth.total_events}</p></div>
                  <div><p className="text-caption text-secondary">{T("growth.admin.realEvents")}</p><p className="text-h3 text-ink">{summary.growth.real_events}</p></div>
                  <div><p className="text-caption text-secondary">{T("growth.admin.testEvents")}</p><p className="text-h3 text-ink">{summary.growth.test_events}</p></div>
                </div>
              )}
              {summary.growth.sources?.length ? (
                <div className="overflow-x-auto border-t border-border">
                  <table className="w-full min-w-[520px] text-sm">
                    <thead><tr className="border-b border-border text-left text-caption text-secondary">
                      <th className="px-5 py-3">{T("growth.admin.source")}</th>
                      <th className="px-3 py-3">{T("growth.admin.landingViews")}</th>
                      <th className="px-3 py-3">{T("growth.admin.registers")}</th>
                      <th className="px-5 py-3">{T("growth.admin.conversion")}</th>
                    </tr></thead>
                    <tbody>
                      {summary.growth.sources.map((row) => (
                        <tr key={row.source} className="border-b border-border last:border-none">
                          <td className="px-5 py-3 font-medium text-ink">{row.source}</td>
                          <td className="px-3 py-3 text-secondary">{row.landing_views}</td>
                          <td className="px-3 py-3 text-secondary">{row.registers}</td>
                          <td className="px-5 py-3 text-secondary">{row.conversion_rate == null ? "—" : `${Math.round(row.conversion_rate * 100)}%`}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : null}
            </Card>

            <Card>
              <div className="border-b border-border px-5 py-4"><p className="text-base font-semibold text-ink">{T("growth.admin.funnel")}</p></div>
              {summary.growth.funnel?.availability === "unavailable" ? (
                <p className="px-5 py-8 text-sm text-secondary">{T("growth.admin.unavailable", { reason: formatAvailabilityReason(summary.growth.funnel.reason) })}</p>
              ) : (
                <div className="space-y-3 px-5 py-5">
                  {summary.growth.funnel?.stages?.map((stage) => (
                    <div key={stage.stage} className="flex items-center justify-between gap-4">
                      <span className="text-sm text-ink">{formatMetricName(stage.stage)}</span>
                      <span className="text-sm font-medium text-secondary">{stage.count}</span>
                    </div>
                  ))}
                  <p className="text-caption text-secondary">{T("growth.admin.funnelConversion", { rate: summary.growth.funnel?.conversion_to_result == null ? "—" : `${Math.round(summary.growth.funnel.conversion_to_result * 100)}%` })}</p>
                  {summary.growth.funnel?.conversion_rates?.map((row) => (
                    <p key={`${row.from}->${row.to}`} className="text-caption text-secondary">
                      {formatMetricName(row.from)} → {formatMetricName(row.to)}: {row.rate == null ? "—" : `${Math.round(row.rate * 100)}%`}
                    </p>
                  ))}
                  <p className="text-caption text-secondary/70">
                    统计范围：最近 {summary.growth.funnel?.window_days ?? "—"} 天。按匿名访客或登录用户的可用标识进行统计。
                  </p>
                </div>
              )}
            </Card>

            <Card>
              <div className="border-b border-border px-5 py-4"><p className="text-base font-semibold text-ink">注册用户回访情况</p></div>
              {summary.growth.registered_return?.availability === "unavailable" ? (
                <p className="px-5 py-8 text-sm text-secondary">{T("growth.admin.unavailable", { reason: formatAvailabilityReason(summary.growth.registered_return.reason) })}</p>
              ) : (
                <div className="grid gap-4 px-5 py-5 sm:grid-cols-3">
                  <div><p className="text-caption text-secondary">统计期内注册用户数</p><p className="text-h3 text-ink">{summary.growth.registered_return?.registered_users ?? "—"}</p></div>
                  <div><p className="text-caption text-secondary">再次访问的注册用户数</p><p className="text-h3 text-ink">{summary.growth.registered_return?.returning_users ?? "—"}</p></div>
                  <div><p className="text-caption text-secondary">注册用户回访率</p><p className="text-h3 text-ink">{summary.growth.registered_return?.conversion_rate == null ? "—" : `${Math.round((summary.growth.registered_return.conversion_rate || 0) * 100)}%`}</p></div>
                </div>
              )}
            </Card>

            <Card>
              <div className="border-b border-border px-5 py-4"><p className="text-base font-semibold text-ink">{T("growth.admin.feedback")}</p></div>
              {summary.feedback.availability === "unavailable" ? (
                <p className="px-5 py-8 text-sm text-secondary">{T("growth.admin.unavailable", { reason: formatAvailabilityReason(summary.feedback.reason) })}</p>
              ) : (
                <div className="grid gap-4 px-5 py-5 sm:grid-cols-3">
                  <div><p className="text-caption text-secondary">{T("growth.admin.totalFeedback")}</p><p className="text-h3 text-ink">{summary.feedback.total}</p></div>
                  <div><p className="text-caption text-secondary">{T("growth.admin.pendingProcessing")}</p><p className="text-h3 text-ink">{(summary.feedback.by_status?.pending || 0) + (summary.feedback.by_status?.processing || 0)}</p></div>
                  <div><p className="text-caption text-secondary">{T("growth.admin.processingRate")}</p><p className="text-h3 text-ink">{summary.feedback.processing_rate == null ? "—" : `${Math.round((summary.feedback.processing_rate || 0) * 100)}%`}</p></div>
                </div>
              )}
            </Card>
          </>
        ) : null}
      </div>
    </main>
  );
}
