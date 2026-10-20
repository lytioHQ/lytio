"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import LanguageSelector from "@/components/LanguageSelector";
import { Card } from "@/components/ui";
import { apiFetch } from "@/lib/apiFetch";
import { t } from "@/lib/i18n";
import { useUiLang } from "@/lib/useUiLang";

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
  feedback: {
    availability: string; reason?: string;
    total?: number; by_status?: Record<string, number>; processing_rate?: number | null;
  };
}

const API = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export default function AdminAnalyticsPage() {
  const { uiLang, handleUiLangChange } = useUiLang();
  const T = (key: string, params?: Record<string, string | number>) => t(uiLang, key, params);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const response = await apiFetch(`${API}/api/admin/analytics/summary`);
      if (response.status === 401 || response.status === 403) throw new Error(T("feedback.admin.unauthorized"));
      if (!response.ok) throw new Error(T("feedback.admin.error"));
      setSummary(await response.json());
    } catch (e) {
      setError(e instanceof Error ? e.message : T("feedback.admin.error"));
    } finally { setLoading(false); }
  }, [uiLang]);

  useEffect(() => { void load(); }, [load]);

  return (
    <main className="min-h-screen bg-canvas">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-5 md:px-6">
          <div className="flex items-center gap-4">
            <Link href="/" className="text-sm text-secondary transition-colors hover:text-ink">{T("feedback.admin.back")}</Link>
            <h1 className="text-xl font-semibold tracking-tight text-ink md:text-2xl">{T("growth.admin.title")}</h1>
          </div>
          <LanguageSelector lang={uiLang} onChange={handleUiLangChange} />
        </div>
      </header>

      <div className="mx-auto max-w-5xl space-y-6 px-4 py-10 md:px-6">
        {error ? <p className="text-sm font-medium text-danger">{error}</p> : null}
        {loading ? <Card><p className="p-8 text-center text-sm text-secondary">{T("settings.loading")}</p></Card> : null}

        {summary ? (
          <>
            <Card>
              <div className="border-b border-border px-5 py-4"><p className="text-base font-semibold text-ink">{T("growth.admin.growth")}</p></div>
              {summary.growth.availability === "unavailable" ? (
                <p className="px-5 py-8 text-sm text-secondary">{T("growth.admin.unavailable", { reason: summary.growth.reason || "unknown" })}</p>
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
                <p className="px-5 py-8 text-sm text-secondary">{T("growth.admin.unavailable", { reason: summary.growth.funnel.reason || "unknown" })}</p>
              ) : (
                <div className="space-y-3 px-5 py-5">
                  {summary.growth.funnel?.stages?.map((stage) => (
                    <div key={stage.stage} className="flex items-center justify-between gap-4">
                      <span className="text-sm text-ink">{stage.stage}</span>
                      <span className="text-sm font-medium text-secondary">{stage.count}</span>
                    </div>
                  ))}
                  <p className="text-caption text-secondary">{T("growth.admin.funnelConversion", { rate: summary.growth.funnel?.conversion_to_result ?? "—" })}</p>
                  {summary.growth.funnel?.conversion_rates?.map((row) => (
                    <p key={`${row.from}->${row.to}`} className="text-caption text-secondary">
                      {row.from} → {row.to}: {row.rate == null ? "—" : `${Math.round(row.rate * 100)}%`}
                    </p>
                  ))}
                  <p className="text-caption text-secondary/70">
                    {summary.growth.funnel?.identity_type} · {summary.growth.funnel?.window_days}d
                  </p>
                </div>
              )}
            </Card>

            <Card>
              <div className="border-b border-border px-5 py-4"><p className="text-base font-semibold text-ink">Registered return</p></div>
              {summary.growth.registered_return?.availability === "unavailable" ? (
                <p className="px-5 py-8 text-sm text-secondary">{T("growth.admin.unavailable", { reason: summary.growth.registered_return.reason || "unknown" })}</p>
              ) : (
                <div className="grid gap-4 px-5 py-5 sm:grid-cols-3">
                  <div><p className="text-caption text-secondary">Registered users</p><p className="text-h3 text-ink">{summary.growth.registered_return?.registered_users ?? "—"}</p></div>
                  <div><p className="text-caption text-secondary">Returning users</p><p className="text-h3 text-ink">{summary.growth.registered_return?.returning_users ?? "—"}</p></div>
                  <div><p className="text-caption text-secondary">Return rate</p><p className="text-h3 text-ink">{summary.growth.registered_return?.conversion_rate == null ? "—" : `${Math.round((summary.growth.registered_return.conversion_rate || 0) * 100)}%`}</p></div>
                </div>
              )}
            </Card>

            <Card>
              <div className="border-b border-border px-5 py-4"><p className="text-base font-semibold text-ink">{T("growth.admin.feedback")}</p></div>
              {summary.feedback.availability === "unavailable" ? (
                <p className="px-5 py-8 text-sm text-secondary">{T("growth.admin.unavailable", { reason: summary.feedback.reason || "unknown" })}</p>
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
