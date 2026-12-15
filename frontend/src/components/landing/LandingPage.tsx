"use client";

import Link from "next/link";
import { useEffect } from "react";
import { localeHref, t, UILanguage } from "@/lib/i18n";
import { captureAttribution, trackGrowthEvent } from "@/lib/growthTracking";
import { formatNumber } from "@/lib/formatNumber";
import primaryDarkLogo from "../../../../public/logo/lytio-primary-dark.svg";
import BusinessHealthCard from "@/components/business/BusinessHealthCard";
import MetricGrid from "@/components/business/MetricGrid";
import InsightList from "@/components/business/InsightList";
import RecommendationList from "@/components/business/RecommendationList";
import {
  buildDemoHealthCard,
  buildDemoInsights,
  buildDemoMetricGrid,
  buildDemoRecs,
  DEMO_PERIOD_COUNT,
  demoCurrencyForLang,
  demoLatestPeriod,
  demoPeriodAt,
  formatMetricValue,
} from "@/lib/demo";

const container = "mx-auto w-full max-w-[1180px] px-4 sm:px-6 md:px-8";
const darkEyebrow =
  "text-[11px] font-semibold uppercase tracking-[0.22em] text-[#D4B181]";
const lightEyebrow =
  "text-[11px] font-semibold uppercase tracking-[0.22em] text-[#785B37]";

function TrustIcon({ kind }: { kind: "play" | "lock" | "file" }) {
  if (kind === "play") {
    return (
      <svg viewBox="0 0 24 24" fill="currentColor" className="h-3.5 w-3.5" aria-hidden>
        <path d="M8 5.14v13.72a1 1 0 0 0 1.5.86l11-6.86a1 1 0 0 0 0-1.72l-11-6.86A1 1 0 0 0 8 5.14z" />
      </svg>
    );
  }

  if (kind === "lock") {
    return (
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
        className="h-3.5 w-3.5"
        aria-hidden
      >
        <rect x="4" y="10" width="16" height="11" rx="2" />
        <path d="M8 10V7a4 4 0 0 1 8 0v3" />
      </svg>
    );
  }

  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="h-3.5 w-3.5"
      aria-hidden
    >
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <path d="M14 2v6h6M8 14h8M8 18h5" />
    </svg>
  );
}

function SecurityIcon({ kind }: { kind: "privacy" | "scope" | "evidence" }) {
  if (kind === "privacy") {
    return (
      <svg
        viewBox="0 0 32 32"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
        className="h-7 w-7"
        aria-hidden
      >
        <path d="M16 3 27 7v8c0 7.2-4.6 11.8-11 14-6.4-2.2-11-6.8-11-14V7z" />
        <path d="M12 16.5 15 19l6-6" />
      </svg>
    );
  }

  if (kind === "scope") {
    return (
      <svg
        viewBox="0 0 32 32"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
        className="h-7 w-7"
        aria-hidden
      >
        <path d="M5 8.5h9l2 3h11v14H5z" />
        <path d="M5 8.5v18M10 17h12M10 21h8" />
      </svg>
    );
  }

  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.4"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="h-7 w-7"
      aria-hidden
    >
      <path d="M16 4a12 12 0 1 0 12 12" />
      <path d="M16 10v7l5 3M23 4l1.3 3.7L28 9l-3.7 1.3L23 14l-1.3-3.7L18 9l3.7-1.3z" />
    </svg>
  );
}

export default function LandingPage({ lang }: { lang: UILanguage }) {
  const T = (key: string, params?: Record<string, string | number>) =>
    t(lang, key, params);

  useEffect(() => {
    captureAttribution();
    trackGrowthEvent("landing_view");
  }, []);

  // Single source of truth: the same demo snapshot used by /demo.
  const latest = demoLatestPeriod();
  const demoCurrency = demoCurrencyForLang(lang);
  const previewInsights = buildDemoInsights(latest, T).slice(0, 2);
  const previewRecs = buildDemoRecs(latest, T).slice(0, 2);

  const problems = [
    {
      title: T("landing.problem.salesDecline"),
      desc: T("landing.problem.salesDeclineDesc"),
    },
    {
      title: T("landing.problem.regionalRisks"),
      desc: T("landing.problem.regionalRisksDesc"),
    },
    {
      title: T("landing.problem.productGaps"),
      desc: T("landing.problem.productGapsDesc"),
    },
    {
      title: T("landing.problem.inefficiency"),
      desc: T("landing.problem.inefficiencyDesc"),
    },
  ];

  const steps = [
    { title: T("landing.how.step1Title"), desc: T("landing.how.step1Desc") },
    { title: T("landing.how.step2Title"), desc: T("landing.how.step2Desc") },
    { title: T("landing.how.step3Title"), desc: T("landing.how.step3Desc") },
    { title: T("landing.how.step4Title"), desc: T("landing.how.step4Desc") },
    { title: T("landing.how.step5Title"), desc: T("landing.how.step5Desc") },
  ];

  const differentiators = [
    {
      title: T("landing.diff.businessHealth"),
      desc: T("landing.diff.businessHealthDesc"),
    },
    { title: T("landing.diff.evidence"), desc: T("landing.diff.evidenceDesc") },
    {
      title: T("landing.diff.executiveReports"),
      desc: T("landing.diff.executiveReportsDesc"),
    },
    { title: T("landing.diff.timeline"), desc: T("landing.diff.timelineDesc") },
    { title: T("landing.diff.impact"), desc: T("landing.diff.impactDesc") },
    {
      title: T("landing.diff.workspace"),
      desc: T("landing.diff.workspaceDesc"),
    },
  ];

  const securityItems = [
    {
      kind: "privacy" as const,
      title: T("landing.security.privateWorkspace"),
      desc: T("landing.security.privateWorkspaceDesc"),
    },
    {
      kind: "scope" as const,
      title: T("landing.security.userScoped"),
      desc: T("landing.security.userScopedDesc"),
    },
    {
      kind: "evidence" as const,
      title: T("landing.security.explainable"),
      desc: T("landing.security.explainableDesc"),
    },
  ];

  return (
    <main className="landing-page min-h-screen overflow-x-clip bg-[#FBF8F1] text-[#12263D]">
      {/* Hero: editorial thesis + real product evidence */}
      <section className="relative overflow-hidden bg-[#0A1834] text-[#FAF7EF]">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 opacity-80"
          style={{
            backgroundImage:
              "radial-gradient(70% 80% at 84% 8%, rgba(122,157,174,0.18) 0%, rgba(13,33,56,0) 62%), radial-gradient(54% 62% at 8% 92%, rgba(99,129,112,0.15) 0%, rgba(13,33,56,0) 70%)",
          }}
        />
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 opacity-[0.14]"
          style={{
            backgroundImage:
              "repeating-linear-gradient(102deg, rgba(255,255,255,0.13) 0px, rgba(255,255,255,0.13) 1px, rgba(255,255,255,0) 2px, rgba(255,255,255,0) 10px)",
          }}
        />
        <div
          aria-hidden
          className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[#C79C66]/80 to-transparent"
        />

        <div className={`${container} relative pb-16 pt-10 md:pb-24 md:pt-16`}>
          <div className="grid items-start gap-12 lg:grid-cols-[0.82fr_1.18fr] lg:gap-14">
            <div className="min-w-0 lg:pt-3">
              <Link
                href={localeHref(lang, "/")}
                aria-label="Lytio"
                className="relative isolate inline-flex items-center justify-center py-1"
              >
                <img
                  src={primaryDarkLogo.src}
                  alt="Lytio"
                  className="relative h-[53px] w-auto md:h-[67px]"
                />
              </Link>

              <div className="mt-10 flex items-center gap-4">
                <span aria-hidden className="h-px w-12 bg-[#C79C66]" />
                <p className={darkEyebrow}>{T("landing.badge")}</p>
              </div>

              <h1 className="landing-serif mt-6 max-w-[650px] text-balance text-[42px] font-semibold leading-[1.03] tracking-[-0.035em] text-[#FAF7EF] sm:text-[52px] lg:text-[62px]">
                {T("landing.heroTitle")}
              </h1>
              <p className="mt-6 max-w-[590px] text-[16px] leading-8 text-[#D7DFE3] md:text-[18px]">
                {T("landing.heroDesc")}
              </p>

              <div className="mt-8 flex flex-col gap-3 sm:flex-row">
                <Link
                  href={localeHref(lang, "/demo")}
                  className="inline-flex h-12 items-center justify-center rounded-[2px] border border-[#C89D67] bg-[#C89D67] px-7 text-sm font-semibold text-[#10243D] transition-colors hover:bg-[#D9B482] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#D9B482]"
                >
                  {T("landing.tryDemo")}
                </Link>
                <Link
                  href={localeHref(lang, "/register")}
                  className="inline-flex h-12 items-center justify-center rounded-[2px] border border-white/25 bg-white/[0.04] px-7 text-sm font-semibold text-white transition-colors hover:border-white/40 hover:bg-white/[0.09] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white"
                >
                  {T("landing.startAnalysis")}
                </Link>
              </div>
              <p className="mt-4 text-sm text-[#AEBCC4]">
                {T("landing.demoNote")}
              </p>

              <ul className="mt-9 grid gap-px overflow-hidden border-y border-white/10 bg-white/10 sm:grid-cols-3">
                {[
                  {
                    kind: "play" as const,
                    label: T("landing.trust.noSignup"),
                  },
                  {
                    kind: "lock" as const,
                    label: T("landing.trust.private"),
                  },
                  {
                    kind: "file" as const,
                    label: T("landing.trust.evidence"),
                  },
                ].map((item) => (
                  <li
                    key={item.kind}
                    className="flex min-w-0 items-start gap-3 bg-[#0D2138] px-3 py-4 text-sm leading-6 text-[#D7DFE3]"
                  >
                    <span className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-[#C79C66]/35 text-[#D4B181]">
                      <TrustIcon kind={item.kind} />
                    </span>
                    <span className="min-w-0">{item.label}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="relative min-w-0 lg:mt-2">
              <div
                aria-hidden
                className="absolute -left-4 top-10 h-[72%] w-px bg-gradient-to-b from-[#C79C66]/80 via-[#C79C66]/25 to-transparent md:-left-7"
              />
              <div className="relative border border-[#B98D58]/40 bg-[#FBF8F1] p-2 shadow-[0_30px_80px_rgba(0,0,0,0.28)]">
                <div className="flex min-w-0 items-center justify-between gap-3 bg-[#14283F] px-4 py-3.5">
                  <div className="min-w-0">
                    <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-[#D4B181]">
                      {T("landing.previewTitle")}
                    </p>
                    <p className="mt-0.5 truncate text-xs text-[#AEBDC6]">
                      {T("demo.period.label", { n: DEMO_PERIOD_COUNT })}
                    </p>
                  </div>
                  <span className="shrink-0 border border-[#79A487]/40 bg-[#1B3B3C] px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-[#BFD7C5]">
                    {T("demo.demoBadge")}
                  </span>
                </div>
                <div className="landing-paper-grain space-y-5 p-4 md:p-6">
                  <BusinessHealthCard
                    data={buildDemoHealthCard(latest, T, lang, demoCurrency)}
                    lang={lang}
                  />
                  <MetricGrid
                    metrics={buildDemoMetricGrid(latest, T, lang, demoCurrency)}
                    lang={lang}
                  />
                  <InsightList insights={previewInsights} lang={lang} />
                </div>
              </div>
            </div>
          </div>

          <div className="mt-12 border-y border-white/15 md:mt-16">
            <div className="grid sm:grid-cols-3">
              {Array.from({ length: DEMO_PERIOD_COUNT }, (_, idx) => idx).map(
                (idx) => {
                  const period = demoPeriodAt(idx);
                  const sales = period.computed_metrics.find(
                    (metric) => metric.metric_name === "total_sales",
                  );
                  const salesValue =
                    sales &&
                    sales.availability === "available" &&
                    sales.value != null
                      ? formatMetricValue(sales, T, lang, demoCurrency)
                      : "—";

                  return (
                    <div
                      key={idx}
                      className="min-w-0 border-b border-white/15 px-1 py-6 sm:border-b-0 sm:border-r sm:px-6 sm:last:border-r-0"
                    >
                      <div className="flex items-start justify-between gap-4">
                        <div className="min-w-0">
                          <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-[#D4B181]">
                            {T("demo.period.label", { n: idx + 1 })}
                          </p>
                          <p className="mt-2 break-words text-sm font-medium text-[#D7DFE3]">
                            {salesValue}
                          </p>
                          <p className="mt-1 text-xs text-[#91A2AD]">
                            {T("metric.name.total_sales")}
                          </p>
                        </div>
                        <div className="shrink-0 text-right">
                          <p className="landing-serif text-4xl font-semibold tabular-nums text-[#FAF7EF]">
                            {formatNumber(
                              period.health_score.health_score,
                              lang,
                            )}
                          </p>
                          <p className="mt-1 text-[10px] uppercase tracking-[0.12em] text-[#91A2AD]">
                            {T("landing.diff.businessHealth")}
                          </p>
                        </div>
                      </div>
                    </div>
                  );
                },
              )}
            </div>
          </div>
        </div>
      </section>

      {/* Diagnosis: warm editorial ledger */}
      <section
        aria-labelledby="landing-problem-title"
        className="relative overflow-hidden border-b border-[#D8CEBF] bg-[#F5F0E7]"
      >
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 opacity-45"
          style={{
            backgroundImage:
              "radial-gradient(75% 100% at 8% 0%, rgba(255,255,255,0.95) 0%, rgba(255,255,255,0) 60%), linear-gradient(115deg, rgba(180,138,87,0.07), rgba(180,138,87,0) 34%)",
          }}
        />
        <div
          className={`${container} relative grid gap-12 py-16 md:py-24 lg:grid-cols-[0.74fr_1.26fr] lg:gap-20`}
        >
          <div className="min-w-0">
            <div className="flex items-center gap-4">
              <span className={lightEyebrow}>01</span>
              <span aria-hidden className="h-px w-14 bg-[#B48A57]" />
              <p className={lightEyebrow}>{T("landing.problemLabel")}</p>
            </div>
            <h2
              id="landing-problem-title"
              className="landing-serif mt-6 max-w-[480px] text-balance text-[36px] font-semibold leading-[1.08] tracking-[-0.03em] text-[#12263D] md:text-[48px]"
            >
              {T("landing.problemTitle")}
            </h2>
            <p className="mt-6 max-w-[500px] text-[16px] leading-8 text-[#596877]">
              {T("landing.problemDesc")}
            </p>
            <div
              aria-hidden
              className="mt-10 h-24 max-w-[280px] opacity-50"
              style={{
                backgroundImage:
                  "repeating-linear-gradient(104deg, rgba(180,138,87,0.42) 0px, rgba(180,138,87,0.42) 1px, rgba(180,138,87,0) 2px, rgba(180,138,87,0) 9px), linear-gradient(128deg, rgba(255,255,255,0.9), rgba(180,138,87,0.12))",
              }}
            />
          </div>

          <div className="grid min-w-0 gap-x-10 sm:grid-cols-2">
            {problems.map((item, index) => (
              <article
                key={index}
                className="min-w-0 border-t border-[#C8BBAA] py-6 first:border-t-[#B48A57] sm:[&:nth-child(2)]:border-t-[#B48A57]"
              >
                <div className="flex items-baseline justify-between gap-4">
                  <span className="text-[11px] font-semibold tracking-[0.16em] text-[#9A7346]">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <span aria-hidden className="h-px flex-1 bg-[#D7CCBD]" />
                </div>
                <h3 className="mt-5 text-[19px] font-semibold leading-7 text-[#12263D]">
                  {item.title}
                </h3>
                <p className="mt-2 text-[14px] leading-7 text-[#63717C]">
                  {item.desc}
                </p>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* Method: pale blue operating path */}
      <section
        aria-labelledby="landing-how-title"
        className="landing-blue-grid relative overflow-hidden border-b border-[#CBD9DF] bg-[#E8EFF3]"
      >
        <div className={`${container} grid gap-12 py-16 md:py-24 lg:grid-cols-[0.72fr_1.28fr] lg:gap-20`}>
          <div className="min-w-0">
            <div className="flex items-center gap-4">
              <span className={lightEyebrow}>02</span>
              <span aria-hidden className="h-px w-14 bg-[#B48A57]" />
              <p className={lightEyebrow}>{T("landing.howLabel")}</p>
            </div>
            <h2
              id="landing-how-title"
              className="landing-serif mt-6 max-w-[470px] text-balance text-[36px] font-semibold leading-[1.08] tracking-[-0.03em] text-[#12263D] md:text-[48px]"
            >
              {T("landing.howTitle")}
            </h2>
            <div className="mt-10 hidden h-px w-full max-w-[300px] bg-gradient-to-r from-[#B48A57] to-transparent lg:block" />
          </div>

          <ol className="min-w-0 border-l border-[#AFC3CD]">
            {steps.map((item, index) => (
              <li
                key={index}
                className="group relative grid min-w-0 grid-cols-[48px_1fr] gap-4 border-b border-[#C6D5DC] py-6 first:pt-1 md:grid-cols-[70px_1fr] md:gap-6"
              >
                <span className="landing-serif relative z-10 flex h-10 w-10 items-center justify-center rounded-full border border-[#A98355] bg-[#F8FAFA] text-sm font-semibold text-[#7A5B36] md:h-11 md:w-11">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <div className="min-w-0 pt-0.5">
                  <div className="flex flex-col gap-1 md:flex-row md:items-baseline md:justify-between md:gap-6">
                    <h3 className="text-[18px] font-semibold leading-7 text-[#12263D] md:text-[20px]">
                      {item.title}
                    </h3>
                    <span
                      aria-hidden
                      className="hidden text-[#9A805F] transition-transform group-hover:translate-x-1 md:block"
                    >
                      →
                    </span>
                  </div>
                  <p className="mt-2 max-w-[680px] text-[14px] leading-7 text-[#5F707C]">
                    {item.desc}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* Capability matrix: restrained navy contrast */}
      <section
        aria-labelledby="landing-diff-title"
        className="relative overflow-hidden border-b border-[#263C51] bg-[#10243D] text-[#FAF7EF]"
      >
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 opacity-50"
          style={{
            backgroundImage:
              "radial-gradient(52% 60% at 88% 2%, rgba(131,165,181,0.16), transparent 68%), linear-gradient(145deg, rgba(180,138,87,0.08), transparent 36%)",
          }}
        />
        <div className={`${container} relative grid gap-12 py-16 md:py-24 lg:grid-cols-[0.7fr_1.3fr] lg:gap-20`}>
          <div className="min-w-0">
            <div className="flex items-center gap-4">
              <span className={darkEyebrow}>03</span>
              <span aria-hidden className="h-px w-14 bg-[#C79C66]" />
              <p className={darkEyebrow}>{T("landing.diffLabel")}</p>
            </div>
            <h2
              id="landing-diff-title"
              className="landing-serif mt-6 max-w-[460px] text-balance text-[36px] font-semibold leading-[1.08] tracking-[-0.03em] text-[#FAF7EF] md:text-[48px]"
            >
              {T("landing.diffTitle")}
            </h2>
          </div>

          <div className="grid min-w-0 sm:grid-cols-2">
            {differentiators.map((item, index) => (
              <article
                key={index}
                className={`min-w-0 border-t border-white/15 px-0 py-6 sm:px-6 ${
                  index === 0 ? "border-t-[#C79C66]" : ""
                }`}
              >
                <div className="flex items-baseline justify-between gap-4">
                  <span className="text-[10px] font-semibold tracking-[0.18em] text-[#C9A477]">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <span aria-hidden className="h-px flex-1 bg-white/10" />
                </div>
                <h3 className="mt-5 text-[18px] font-semibold leading-7 text-white">
                  {item.title}
                </h3>
                <p className="mt-2 text-[14px] leading-7 text-[#BCC8CF]">
                  {item.desc}
                </p>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* Product evidence: one continuous report sheet */}
      <section
        aria-labelledby="landing-showcase-title"
        className="relative overflow-hidden border-b border-[#DED5C7] bg-[#FBF8F1]"
      >
        <div
          aria-hidden
          className="pointer-events-none absolute right-0 top-0 h-full w-[36%] opacity-35"
          style={{
            backgroundImage:
              "repeating-linear-gradient(100deg, rgba(180,138,87,0.12) 0px, rgba(180,138,87,0.12) 1px, transparent 2px, transparent 12px)",
          }}
        />
        <div className={`${container} relative py-16 md:py-24`}>
          <div className="grid items-end gap-8 lg:grid-cols-[1fr_auto]">
            <div className="min-w-0">
              <div className="flex items-center gap-4">
                <span className={lightEyebrow}>04</span>
                <span aria-hidden className="h-px w-14 bg-[#B48A57]" />
                <p className={lightEyebrow}>{T("landing.showcaseLabel")}</p>
              </div>
              <h2
                id="landing-showcase-title"
                className="landing-serif mt-6 max-w-[700px] text-balance text-[36px] font-semibold leading-[1.08] tracking-[-0.03em] text-[#12263D] md:text-[50px]"
              >
                {T("landing.showcaseTitle")}
              </h2>
              <p className="mt-5 max-w-[720px] text-[16px] leading-8 text-[#5B6A76]">
                {T("landing.showcaseDesc")}
              </p>
            </div>
            <Link
              href={localeHref(lang, "/demo")}
              className="inline-flex h-11 shrink-0 items-center justify-center rounded-[2px] border border-[#17314A] bg-[#17314A] px-6 text-sm font-semibold text-white transition-colors hover:bg-[#25425E]"
            >
              {T("landing.tryDemo")}
            </Link>
          </div>

          <div className="relative mt-12 border border-[#CFC4B4] bg-[#FFFDF9] shadow-[0_24px_70px_rgba(50,40,28,0.11)]">
            <div
              aria-hidden
              className="absolute inset-y-0 left-0 w-1 bg-[#B48A57]"
            />
            <div className="flex flex-col gap-3 border-b border-[#DED5C7] px-5 py-4 sm:flex-row sm:items-center sm:justify-between md:px-8">
              <div className="flex items-center gap-3">
                <span className="h-2 w-2 rounded-full bg-[#6E947A]" />
                <p className="text-xs font-semibold uppercase tracking-[0.16em] text-[#6B665D]">
                  {T("landing.previewTitle")}
                </p>
              </div>
              <span className="w-fit border border-[#8AAC93]/50 bg-[#E8F0E9] px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-[#3F6650]">
                {T("demo.demoBadge")}
              </span>
            </div>
            <div className="min-w-0 space-y-8 p-4 sm:p-6 md:p-10">
              <BusinessHealthCard
                data={buildDemoHealthCard(latest, T, lang, demoCurrency)}
                lang={lang}
              />
              <MetricGrid
                metrics={buildDemoMetricGrid(latest, T, lang, demoCurrency)}
                lang={lang}
              />
              <div className="grid min-w-0 gap-8 border-t border-[#E0D8CC] pt-8 lg:grid-cols-2 lg:gap-12">
                <div className="min-w-0">
                  <InsightList
                    insights={buildDemoInsights(latest, T)}
                    lang={lang}
                  />
                </div>
                <div className="min-w-0">
                  <RecommendationList
                    recs={buildDemoRecs(latest, T)}
                    lang={lang}
                  />
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* CTA: quiet green field, strong editorial close */}
      <section className="relative overflow-hidden border-b border-[#C6D3C8] bg-[#E2EAE3]">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 opacity-45"
          style={{
            backgroundImage:
              "radial-gradient(60% 90% at 12% 10%, rgba(255,255,255,0.9), transparent 65%), radial-gradient(52% 80% at 90% 100%, rgba(111,148,123,0.16), transparent 70%)",
          }}
        />
        <div className={`${container} relative grid gap-10 py-16 md:py-24 lg:grid-cols-[1fr_auto] lg:items-end`}>
          <div className="min-w-0">
            <div className="flex items-center gap-4">
              <span className={lightEyebrow}>05</span>
              <span aria-hidden className="h-px w-14 bg-[#B48A57]" />
              <p className={lightEyebrow}>{T("landing.ctaLabel")}</p>
            </div>
            <h2 className="landing-serif mt-6 max-w-[760px] text-balance text-[36px] font-semibold leading-[1.08] tracking-[-0.03em] text-[#12263D] md:text-[50px]">
              {T("landing.ctaTitle")}
            </h2>
            <p className="mt-5 max-w-[680px] text-[16px] leading-8 text-[#52665A]">
              {T("landing.ctaDesc")}
            </p>
          </div>
          <Link
            href={localeHref(lang, "/demo")}
            className="inline-flex h-12 items-center justify-center gap-3 rounded-[2px] bg-[#12263D] px-8 text-sm font-semibold text-white transition-colors hover:bg-[#213B56]"
          >
            <span>{T("landing.tryDemo")}</span>
            <span aria-hidden>→</span>
          </Link>
        </div>
      </section>

      {/* Security: trust as a concise appendix */}
      <section
        aria-labelledby="landing-security-title"
        className="border-b border-[#DDD5C9] bg-[#FCFAF6]"
      >
        <div className={`${container} py-16 md:py-20`}>
          <div className="grid gap-8 lg:grid-cols-[0.72fr_1.28fr] lg:items-start lg:gap-20">
            <div className="min-w-0">
              <div className="flex items-center gap-4">
                <span className={lightEyebrow}>06</span>
                <span aria-hidden className="h-px w-14 bg-[#B48A57]" />
                <p className={lightEyebrow}>{T("landing.securityLabel")}</p>
              </div>
              <h2
                id="landing-security-title"
                className="landing-serif mt-6 text-balance text-[34px] font-semibold leading-[1.1] tracking-[-0.03em] text-[#12263D] md:text-[42px]"
              >
                {T("landing.securityTitle")}
              </h2>
            </div>
            <div className="grid min-w-0 gap-px overflow-hidden border border-[#D9D0C3] bg-[#D9D0C3] md:grid-cols-3">
              {securityItems.map((item, index) => (
                <article
                  key={index}
                  className="min-w-0 bg-[#FCFAF6] p-5 md:p-6"
                >
                  <span className="flex h-11 w-11 items-center justify-center rounded-full border border-[#AF8A5B]/45 text-[#7B5D39]">
                    <SecurityIcon kind={item.kind} />
                  </span>
                  <h3 className="mt-5 text-[17px] font-semibold leading-6 text-[#12263D]">
                    {item.title}
                  </h3>
                  <p className="mt-2 text-[14px] leading-7 text-[#62717B]">
                    {item.desc}
                  </p>
                </article>
              ))}
            </div>
          </div>
        </div>
      </section>

      <footer className="relative overflow-hidden bg-[#0A1834] text-[#E9EEF0]">
        <div
          aria-hidden
          className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[#C79C66]/75 to-transparent"
        />
        <div className={`${container} py-10 md:py-12`}>
          <div className="flex flex-col gap-8 md:flex-row md:items-center md:justify-between">
            <div className="min-w-0">
              <Link
                href="/"
                aria-label="Lytio"
                className="relative isolate inline-flex items-center justify-center py-1"
              >
                <img
                  src={primaryDarkLogo.src}
                  alt="Lytio"
                  className="relative h-12 w-auto md:h-[53px]"
                />
              </Link>
              <p className="mt-3 max-w-[520px] text-sm leading-6 text-[#AEBCC5]">
                {T("landing.footerBrand")}
              </p>
            </div>
            <nav
              aria-label="Footer"
              className="flex flex-col items-start gap-4 sm:flex-row sm:flex-wrap sm:items-center sm:gap-6"
            >
              <Link
                href={localeHref(lang, "/demo")}
                className="text-sm text-[#D7E0E4] transition-colors hover:text-white"
              >
                {T("landing.footerDemo")}
              </Link>
              <Link
                href={localeHref(lang, "/login")}
                className="text-sm text-[#D7E0E4] transition-colors hover:text-white"
              >
                {T("landing.footerSignIn")}
              </Link>
              <Link
                href={localeHref(lang, "/register")}
                className="inline-flex h-10 items-center justify-center rounded-[2px] border border-[#C79C66] bg-[#C79C66] px-5 text-sm font-semibold text-[#10243D] transition-colors hover:bg-[#D9B482]"
              >
                {T("landing.footerGetStarted")}
              </Link>
            </nav>
          </div>
        </div>
      </footer>
    </main>
  );
}
