"use client";

import monoLogo from "../../../../public/logo/lytio-mono-black.svg";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { TOKEN_KEY, apiFetch } from "@/lib/apiFetch";
import { trackGrowthEvent } from "@/lib/growthTracking";
import { useAuth } from "@/lib/AuthContext";
import SecurityNotice from "@/components/security/SecurityNotice";
import LandingPage from "@/components/landing/LandingPage";
import BetaBanner from "@/components/BetaBanner";
import LanguageSelector from "@/components/LanguageSelector";
import { Button, Card, SectionTitle } from "@/components/ui";
import { localeHref, persistUiLang, readStoredUiLang, swapLocalePath, t, UILanguage } from "@/lib/i18n";
import { useInitialUiLang } from "@/lib/InitialUiLangContext";

interface Project {
  id: number;
  title: string;
  industry: string;
  language: string;
  original_filename: string | null;
  status: string;
  created_at: string | null;
  updated_at: string | null;
  last_opened_at: string | null;
}

const API = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

function timeAgo(dateStr: string | null, lang: UILanguage): string {
  if (!dateStr) return "";
  const d = new Date(dateStr);
  const now = new Date();
  const diff = now.getTime() - d.getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return t(lang, "home.timeAgo.justNow");
  if (mins < 60) return t(lang, "home.timeAgo.minutes", { n: mins });
  const hours = Math.floor(mins / 60);
  if (hours < 24) return t(lang, "home.timeAgo.hours", { n: hours });
  const days = Math.floor(hours / 24);
  if (days < 7) return t(lang, "home.timeAgo.days", { n: days });
  return d.toLocaleDateString();
}

const inputClasses =
  "w-full rounded-control border border-border bg-surface px-3 py-2.5 text-sm text-ink placeholder:text-secondary focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent/40";

export default function WorkspacePage({ forcedLang }: { forcedLang?: UILanguage }) {
  const { user, loading: authLoading, logout } = useAuth();
  const router = useRouter();
  const initialUiLang = useInitialUiLang();
  const [uiLang, setUiLang] = useState<UILanguage>(
    () => forcedLang ?? initialUiLang,
  );

  useEffect(() => {
    if (forcedLang) {
      persistUiLang(forcedLang);
      return;
    }
    // History navigation can remount this page from the router cache with a
    // stale mount-time language; re-sync from the stored preference.
    const stored = readStoredUiLang();
    if (stored && stored !== uiLang) {
      setUiLang(stored);
      persistUiLang(stored);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const T = (key: string, params?: Record<string, string | number>) => t(uiLang, key, params);

  function handleUiLangChange(lang: UILanguage) {
    setUiLang(lang);
    persistUiLang(lang);
    // URL locale routes win; switching keeps the current path and query so
    // the URL and the rendered language always agree.
    if (typeof window !== "undefined") {
      const swapped = swapLocalePath(window.location.pathname, lang);
      if (swapped && swapped !== window.location.pathname) {
        router.push(`${swapped}${window.location.search}`);
      }
    }
  }
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newIndustry, setNewIndustry] = useState("sales");
  const [newLang, setNewLang] = useState<string>(uiLang);
  const [newFile, setNewFile] = useState<File | null>(null);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const [pendingLink, setPendingLink] = useState<{ projectId: number; savedFilename: string } | null>(null);
  const [sheetOptions, setSheetOptions] = useState<Array<{ name: string; row_count?: number }>>([]);
  const [selectedSheet, setSelectedSheet] = useState("");
  const [plan, setPlan] = useState<{ plan: string; remaining_days: number } | null>(null);

  useEffect(() => { if (!authLoading && !user) {} /* show landing page */ }, [authLoading, user, router]);

  useEffect(() => {
    if (authLoading || !user?.id) return;
    const day = new Date().toISOString().slice(0, 10).replace(/-/g, "");
    trackGrowthEvent(
      "product_returned",
      { locale: uiLang },
      { eventId: `product-returned-${user.id}-${day}` },
    );
  }, [authLoading, user?.id, uiLang]);

  const token = typeof window !== "undefined" ? localStorage.getItem(TOKEN_KEY) : null;

  useEffect(() => {
    if (!token) return;
    apiFetch(API + "/api/projects", { headers: { Authorization: "Bearer " + token } })
      .then((r) => r.json())
      .then((data) => setProjects(Array.isArray(data) ? data : []))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [token]);

  useEffect(() => {
    if (!token) return;
    apiFetch(API + "/api/auth/me/plan", { headers: { Authorization: "Bearer " + token } })
      .then((r) => r.json())
      .then((data) => setPlan(data))
      .catch(() => {});
  }, [token]);

  function openNewAnalysisModal() {
    setNewTitle("");
    setNewIndustry("sales");
    setNewLang(uiLang);
    setNewFile(null);
    setError("");
    setShowModal(true);
  }

  async function handleCreate() {
    if (!newTitle.trim() || !newFile) return;
    setCreating(true); setError("");
    try {
      // 1. Create project
      const r1 = await fetch(API + "/api/projects", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
        body: JSON.stringify({ title: newTitle, industry: newIndustry, language: newLang }),
      });
      if (!r1.ok) throw new Error(T("home.createProjectFailed"));
      const project = await r1.json();

      // 2. Upload file
      const fd = new FormData();
      fd.append("file", newFile);
      const r2 = await fetch(API + "/api/upload", {
        method: "POST",
        headers: { Authorization: "Bearer " + token },
        body: fd,
      });
      if (!r2.ok) throw new Error(T("home.uploadFailed"));
      const upload = await r2.json();

      // 3. Link file to project
      const r3 = await fetch(API + "/api/projects/" + project.id + "/file", {
        method: "PATCH",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
        body: JSON.stringify({ original_filename: upload.original_filename, saved_filename: upload.saved_filename }),
      });
      if (!r3.ok) {
        const payload = await r3.json().catch(() => null);
        const detail = payload?.detail;
        const guard = detail?.guard_result;
        if (Array.isArray(guard?.sheet_options) && guard.sheet_options.length) {
          setPendingLink({ projectId: project.id, savedFilename: upload.saved_filename });
          setSheetOptions(guard.sheet_options);
          setSelectedSheet(guard.sheet_options[0]?.name || "");
          setError("请选择包含业务数据的 Sheet 后继续。");
          return;
        }
        const reason = detail?.context_result?.reasons?.[0] || guard?.reasons?.[0] || "文件未通过业务相关性检查。";
        throw new Error(reason);
      }

      trackGrowthEvent(
        "project_created",
        { industry: newIndustry, locale: newLang },
        { projectId: project.id, eventId: `project-created-${project.id}` },
      );
      trackGrowthEvent(
        "workbook_uploaded",
        { filename_size: newFile.size },
        { projectId: project.id, eventId: `workbook-uploaded-${upload.saved_filename}` },
      );

      setShowModal(false);
      router.push(localeHref(uiLang, "/project/" + project.id));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : T("home.createFailed"));
    } finally {
      setCreating(false);
    }
  }

  async function confirmSelectedSheet() {
    if (!pendingLink || !selectedSheet || !token) return;
    setCreating(true); setError("");
    try {
      const response = await fetch(`${API}/api/projects/${pendingLink.projectId}/file`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({
          original_filename: newFile?.name || "workbook.xlsx",
          saved_filename: pendingLink.savedFilename,
          sheet_name: selectedSheet,
          relevance_confirmed: true,
        }),
      });
      if (!response.ok) throw new Error("所选 Sheet 仍未通过业务相关性检查。");
      setShowModal(false);
      setPendingLink(null);
      setSheetOptions([]);
      setSelectedSheet("");
      router.push(localeHref(uiLang, `/project/${pendingLink.projectId}`));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "文件未通过业务相关性检查。");
    } finally {
      setCreating(false);
    }
  }

  // Show landing page for unauthenticated visitors
  if (!authLoading && !user) {
    return (
      <>
        <BetaBanner lang={uiLang} />
        <header className="sticky top-0 z-40 border-b border-border bg-surface/92 shadow-[0_1px_12px_rgba(15,23,42,0.05)] backdrop-blur-md">
          <div className="mx-auto flex max-w-6xl flex-col gap-3 px-4 py-3.5 md:flex-row md:items-center md:justify-between md:gap-6 md:px-6">
            <Link href={localeHref(forcedLang, "/")} className="flex min-w-0 items-center gap-2">
              <img src={monoLogo.src} alt="Lytio" className="h-9 w-auto shrink-0 md:h-10" />
            </Link>
            <nav aria-label="Primary" className="flex min-w-0 flex-wrap items-center justify-start gap-2 md:justify-end md:gap-3">
              <LanguageSelector lang={uiLang} onChange={handleUiLangChange} />
              <Link href={localeHref(forcedLang, "/login")} className="inline-flex h-9 items-center rounded-control px-3 text-sm text-secondary transition-colors hover:bg-canvas hover:text-ink">{T("home.login")}</Link>
              <Link href="/admin/feedback" className="hidden h-9 items-center rounded-control px-3 text-sm text-secondary transition-colors hover:bg-canvas hover:text-ink sm:inline-flex">{T("feedback.button")}</Link>
              <Link href={localeHref(forcedLang, "/register")} className="inline-flex h-9 shrink-0 items-center rounded-control bg-ink px-4 text-sm font-medium text-white transition-colors hover:bg-ink-hover">{T("home.signup")}</Link>
            </nav>
            </div>
        </header>
        <LandingPage lang={uiLang} />
      </>
    );
  }

  if (authLoading || loading) {
    return <main className="flex min-h-screen items-center justify-center bg-canvas"><p className="text-sm text-secondary">{T("home.loading")}</p></main>;
  }

  return (
    <main className="editorial-page min-h-screen overflow-x-clip">
      <BetaBanner lang={uiLang} />
      <header className="editorial-band editorial-band--warm sticky top-0 z-40 border-b border-[#CFC4B4] bg-[#FBF8F1]/95 shadow-[0_1px_12px_rgba(18,38,61,0.05)] backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl flex-col gap-3 px-4 py-3.5 md:flex-row md:items-center md:justify-between md:gap-6 md:px-6">
          <div>
            <img src={monoLogo.src} alt="Lytio" className="h-[44px] w-auto md:h-[48px]" />
            <p className="mt-0.5 text-sm text-secondary">{T("home.subtitle")}</p>
          </div>
          <div className="flex min-w-0 flex-wrap items-center justify-start gap-2 md:justify-end md:gap-3">
            <LanguageSelector lang={uiLang} onChange={handleUiLangChange} />
            <Link href={localeHref(uiLang, "/workspace")} className="text-sm text-secondary transition-colors hover:text-ink">{T("home.workspaceV2")}</Link>
            {plan && (
              <span className={`hidden rounded-full px-2.5 py-1 text-caption font-semibold sm:inline ${
                plan.plan === "pro" ? "bg-ink text-white" : "bg-warning/10 text-warning"
              }`}>
                {plan.plan === "pro" ? T("home.planPro") : T("home.planTrial", { n: plan.remaining_days })}
              </span>
            )}
            <Link href={localeHref(uiLang, "/settings")} className="text-sm text-secondary transition-colors hover:text-ink">{T("home.settings")}</Link>
            <Link href="/admin/feedback" className="text-sm text-secondary transition-colors hover:text-ink">{T("feedback.button")}</Link>
            {user && <span className="hidden text-sm font-medium text-ink sm:inline">{user.name}</span>}
            <button onClick={logout} className="text-sm text-secondary transition-colors hover:text-ink">{T("home.logout")}</button>
          </div>
        </div>
      </header>

      <div className="editorial-container max-w-5xl space-y-12 px-4 py-12 md:px-8">
        {/* Security Notice */}
        <SecurityNotice lang={uiLang} />

        {/* Welcome */}
        <SectionTitle
          title={user ? T("home.welcomeBackName", { name: user.name.split(" ")[0] }) : T("home.welcomeBack")}
          description={T("home.welcomeDesc")}
          action={<Button onClick={openNewAnalysisModal}>{T("home.newAnalysis")}</Button>}
        />

        {/* Projects */}
        {projects.length === 0 ? (
          <div className="overflow-hidden rounded-card border border-border bg-surface">
            <div className="px-6 py-12 text-center md:px-12 md:py-16">
              <span aria-hidden className="mx-auto flex h-14 w-14 items-center justify-center rounded-control bg-accent-soft text-2xl">
                &#x1F4CA;
              </span>
              <h2 className="mt-5 text-h2 text-ink">{T("activation.title")}</h2>
              <p className="mx-auto mt-2 max-w-[560px] text-body leading-relaxed text-secondary">
                {T("activation.subtitle")}
              </p>
              <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
                <Button onClick={openNewAnalysisModal} className="w-full px-8 sm:w-auto">
                  {T("activation.upload")}
                </Button>
                <Button variant="secondary" onClick={() => router.push(localeHref(uiLang, "/demo"))} className="w-full px-8 sm:w-auto">
                  {T("activation.demo")}
                </Button>
              </div>
              <p className="mt-5 text-sm text-secondary">
                {T("activation.fileSupport")} · {T("activation.privacy")}
              </p>
            </div>
            <div className="border-t border-border bg-muted px-6 py-6">
              <div className="mx-auto grid max-w-2xl gap-3 sm:grid-cols-3">
                {[
                  T("activation.value1"),
                  T("activation.value2"),
                  T("activation.value3"),
                ].map((v, i) => (
                  <div key={i} className="flex items-center justify-center gap-2 text-sm text-ink">
                    <span aria-hidden className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-success-soft text-xs font-semibold text-success">✓</span>
                    {v}
                  </div>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {projects.map((p) => (
            <Link key={p.id} href={localeHref(uiLang, `/project/${p.id}`)} className="group block h-full">
                <Card variant="editorial" className="flex h-full flex-col">
                  <div className="flex items-start justify-between gap-3">
                    <h3 className="text-base font-semibold text-ink">{p.title}</h3>
                    <span className="shrink-0 rounded-full bg-canvas px-2.5 py-1 text-xs font-medium capitalize text-secondary">{p.industry}</span>
                  </div>
                  <p className="mt-2 truncate text-sm text-secondary">{p.original_filename || T("home.noFile")}</p>
                  <div className="mt-auto flex items-center justify-between pt-4">
                    <span className="flex flex-col gap-0.5">
                      <span className="text-caption text-secondary">{T("home.recentAnalysis")}</span>
                      <span className="text-caption font-medium text-ink">{timeAgo(p.last_opened_at, uiLang)}</span>
                    </span>
                    <span className="inline-flex h-9 items-center rounded-control bg-ink px-3.5 text-sm font-medium text-white transition-colors group-hover:bg-ink-hover">{T("home.continue")}</span>
                  </div>
                </Card>
              </Link>
            ))}
          </div>
        )}
      </div>

      {/* New Analysis Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4">
          <div className="w-full max-w-md space-y-5 rounded-[2px] border border-[#CFC4B4] bg-[#FFFDF9] p-6 shadow-[0_4px_16px_rgba(18,38,61,0.12)]">
            <h3 className="text-lg font-semibold text-ink">{T("home.modalTitle")}</h3>
            {error && <div className="rounded-control border border-danger/20 bg-danger/5 px-3 py-2 text-sm text-danger">{error}</div>}
            <div>
              <label className="mb-1.5 block text-sm font-medium text-ink">{T("home.projectName")}</label>
              <input type="text" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} className={inputClasses} placeholder={T("home.projectNamePlaceholder")} />
            </div>
            <div>
              <label className="mb-1.5 block text-sm font-medium text-ink">{T("home.industry")}</label>
              <select value={newIndustry} onChange={(e) => setNewIndustry(e.target.value)} className={inputClasses}>
                <option value="sales">{T("home.industrySales")}</option>
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-sm font-medium text-ink">{T("home.reportLanguage")}</label>
              <select value={newLang} onChange={(e) => setNewLang(e.target.value)} className={inputClasses}>
                <option value="zh">中文</option>
                <option value="en">English</option>
                <option value="ja">日本語</option>
                <option value="de">Deutsch</option>
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-sm font-medium text-ink">{T("home.excelFile")}</label>
              <label className="flex w-full cursor-pointer items-center justify-between gap-3 rounded-control border border-border bg-surface px-3 py-2 text-sm text-secondary hover:bg-canvas">
                <span className="truncate">{newFile?.name || T("home.noFileChosen")}</span>
                <span className="shrink-0 rounded-control border border-border bg-surface px-3 py-1.5 text-sm font-medium text-ink">{T("home.chooseFile")}</span>
                <input type="file" accept=".xlsx,.xls" onChange={(e) => setNewFile(e.target.files?.[0] || null)} className="hidden" />
              </label>
            </div>
            {sheetOptions.length > 0 && (
              <div>
                <label className="mb-1.5 block text-sm font-medium text-ink">选择业务 Sheet</label>
                <select
                  value={selectedSheet}
                  onChange={(event) => setSelectedSheet(event.target.value)}
                  className={inputClasses}
                >
                  {sheetOptions.map((sheet) => (
                    <option key={sheet.name} value={sheet.name}>
                      {sheet.name}{typeof sheet.row_count === "number" ? ` (${sheet.row_count})` : ""}
                    </option>
                  ))}
                </select>
              </div>
            )}
            <div className="flex justify-end gap-3 pt-2">
              {pendingLink && selectedSheet ? (
                <Button onClick={confirmSelectedSheet} disabled={creating}>
                  继续分析
                </Button>
              ) : null}
              <Button variant="secondary" onClick={() => setShowModal(false)}>{T("home.cancel")}</Button>
              <Button onClick={handleCreate} disabled={creating || !newTitle.trim() || !newFile}>
                {creating ? T("home.creating") : T("home.createAnalysis")}
              </Button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
}
