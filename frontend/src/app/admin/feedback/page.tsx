"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import LanguageSelector from "@/components/LanguageSelector";
import { Card } from "@/components/ui";
import { apiFetch } from "@/lib/apiFetch";
import { localeForLang, t } from "@/lib/i18n";
import { useUiLang } from "@/lib/useUiLang";

type FeedbackStatus = "pending" | "processing" | "done";
type FeedbackType = "page" | "data" | "feature" | "other";

interface FeedbackRecord {
  id: number;
  type: FeedbackType;
  desc: string;
  page: string | null;
  project_id: number | null;
  user_id: number | null;
  user_email: string | null;
  status: FeedbackStatus;
  priority: "P0" | "P1" | "P2" | "P3";
  labels: string[];
  created_at: string | null;
  updated_at: string | null;
}

const API = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";
const STATUSES: FeedbackStatus[] = ["pending", "processing", "done"];
const PRIORITIES = ["P0", "P1", "P2", "P3"] as const;
const TYPES: FeedbackType[] = ["page", "data", "feature", "other"];

export default function AdminFeedbackPage() {
  const { uiLang, handleUiLangChange } = useUiLang();
  const T = (key: string, params?: Record<string, string | number>) => t(uiLang, key, params);
  const [records, setRecords] = useState<FeedbackRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"" | FeedbackStatus>("");
  const [priorityFilter, setPriorityFilter] = useState<"" | FeedbackRecord["priority"]>("");
  const [typeFilter, setTypeFilter] = useState<"" | FeedbackType>("");
  const [labelDrafts, setLabelDrafts] = useState<Record<number, string>>({});

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      if (statusFilter) params.set("status", statusFilter);
      if (priorityFilter) params.set("priority", priorityFilter);
      if (typeFilter) params.set("type", typeFilter);
      const response = await apiFetch(`${API}/api/admin/feedback?${params.toString()}`);
      if (response.status === 401 || response.status === 403) {
        throw new Error(T("feedback.admin.unauthorized"));
      }
      if (!response.ok) throw new Error(T("feedback.admin.error"));
      const data = await response.json();
      if (!Array.isArray(data)) throw new Error(T("feedback.admin.error"));
      setRecords(data);
      setLabelDrafts(Object.fromEntries(data.map((r: FeedbackRecord) => [r.id, r.labels.join(", ")])));
    } catch (e) {
      setError(e instanceof Error ? e.message : T("feedback.admin.error"));
    } finally {
      setLoading(false);
    }
  }, [priorityFilter, search, statusFilter, typeFilter, uiLang]);

  useEffect(() => { void load(); }, [load]);

  async function updateFeedback(id: number, changes: Record<string, unknown>) {
    setError(null);
    try {
      const response = await apiFetch(`${API}/api/admin/feedback/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(changes),
      });
      if (!response.ok) {
        const detail = await response.json().catch(() => null);
        throw new Error(typeof detail?.detail === "string" ? detail.detail : T("feedback.admin.statusChangeFailed"));
      }
      const updated: FeedbackRecord = await response.json();
      setRecords((prev) => prev.map((r) => (r.id === id ? updated : r)));
      setLabelDrafts((prev) => ({ ...prev, [id]: updated.labels.join(", ") }));
    } catch (e) {
      setError(e instanceof Error ? e.message : T("feedback.admin.statusChangeFailed"));
    }
  }

  function formatTime(iso: string | null): string {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString(localeForLang(uiLang), {
      year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
    });
  }

  const selectClasses = "rounded-control border border-border bg-surface px-2.5 py-2 text-sm text-ink focus:border-accent focus:outline-none";

  return (
    <main className="min-h-screen bg-canvas">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-5 md:px-6">
          <div className="flex items-center gap-4">
            <Link href="/" className="text-sm text-secondary transition-colors hover:text-ink">{T("feedback.admin.back")}</Link>
            <h1 className="text-xl font-semibold tracking-tight text-ink md:text-2xl">{T("feedback.admin.title")}</h1>
          </div>
          <LanguageSelector lang={uiLang} onChange={handleUiLangChange} />
        </div>
      </header>

      <div className="mx-auto max-w-6xl space-y-6 px-4 py-10 md:px-6">
        <Card>
          <div className="grid gap-3 border-b border-border px-5 py-4 md:grid-cols-4">
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={T("feedback.admin.search")}
              className="w-full rounded-control border border-border bg-surface px-3 py-2 text-sm text-ink placeholder:text-secondary focus:border-accent focus:outline-none"
            />
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value as "" | FeedbackStatus)} className={selectClasses}>
              <option value="">{T("feedback.admin.allStatuses")}</option>
              {STATUSES.map((s) => <option key={s} value={s}>{T(`feedback.admin.status.${s}`)}</option>)}
            </select>
            <select value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value as "" | FeedbackRecord["priority"])} className={selectClasses}>
              <option value="">{T("feedback.admin.allPriorities")}</option>
              {PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
            </select>
            <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value as "" | FeedbackType)} className={selectClasses}>
              <option value="">{T("feedback.admin.allTypes")}</option>
              {TYPES.map((ty) => <option key={ty} value={ty}>{T(`feedback.type.${ty}`)}</option>)}
            </select>
          </div>
          {error ? <p className="px-5 py-4 text-sm font-medium text-danger">{error}</p> : null}
          {loading ? (
            <p className="px-5 py-10 text-center text-sm text-secondary">{T("settings.loading")}</p>
          ) : records.length === 0 ? (
            <p className="px-5 py-12 text-center text-sm text-secondary">{T("feedback.admin.empty")}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[920px] border-collapse text-sm">
                <thead>
                  <tr className="border-b border-border text-left text-caption text-secondary">
                    <th className="px-5 py-3 font-medium">{T("feedback.admin.time")}</th>
                    <th className="px-3 py-3 font-medium">{T("feedback.admin.user")}</th>
                    <th className="px-3 py-3 font-medium">{T("feedback.admin.content")}</th>
                    <th className="px-3 py-3 font-medium">{T("feedback.admin.priority")}</th>
                    <th className="px-3 py-3 font-medium">{T("feedback.admin.labels")}</th>
                    <th className="px-5 py-3 font-medium">{T("feedback.admin.status")}</th>
                  </tr>
                </thead>
                <tbody>
                  {records.map((r) => (
                    <tr key={r.id} className="border-b border-border align-top last:border-none">
                      <td className="whitespace-nowrap px-5 py-4 text-secondary">{formatTime(r.created_at)}</td>
                      <td className="px-3 py-4">
                        <p className="font-medium text-ink">{T(`feedback.type.${r.type}`)}</p>
                        <p className="mt-0.5 max-w-[180px] truncate text-caption text-secondary">{r.user_email || "—"}</p>
                        {r.project_id ? <p className="text-caption text-secondary/70">#{r.project_id}</p> : null}
                        <p className="mt-1 max-w-[220px] break-all text-caption text-secondary/70">{r.page || ""}</p>
                      </td>
                      <td className="max-w-[340px] px-3 py-4">
                        <p className="whitespace-pre-wrap leading-relaxed text-ink">{r.desc}</p>
                      </td>
                      <td className="px-3 py-4">
                        <select value={r.priority} onChange={(e) => updateFeedback(r.id, { priority: e.target.value })} className={selectClasses}>
                          {PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
                        </select>
                      </td>
                      <td className="px-3 py-4">
                        <input
                          value={labelDrafts[r.id] ?? ""}
                          onChange={(e) => setLabelDrafts((prev) => ({ ...prev, [r.id]: e.target.value }))}
                          onBlur={(e) => updateFeedback(r.id, { labels: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })}
                          placeholder={T("feedback.admin.labelsPlaceholder")}
                          className="w-full max-w-[160px] rounded-control border border-border bg-surface px-2.5 py-2 text-sm text-ink placeholder:text-secondary focus:border-accent focus:outline-none"
                        />
                      </td>
                      <td className="px-5 py-4">
                        <select value={r.status} onChange={(e) => updateFeedback(r.id, { status: e.target.value })} className={selectClasses}>
                          {STATUSES.map((s) => <option key={s} value={s}>{T(`feedback.admin.status.${s}`)}</option>)}
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="border-t border-border px-5 py-4">
            <p className="text-caption leading-relaxed text-secondary/70">{T("feedback.admin.note")}</p>
          </div>
        </Card>
      </div>
    </main>
  );
}
