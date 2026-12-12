"use client";

import { apiFetch } from "@/lib/apiFetch";

const ATTRIBUTION_KEY = "lytio.growth.attribution.v1";
const GROWTH_SESSION_KEY = "lytio.growth.session";
const API = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export type GrowthEventName =
  | "page_view"
  | "landing_view"
  | "register"
  | "login"
  | "demo_open"
  | "demo_completed"
  | "project_created"
  | "workbook_uploaded"
  | "analysis_started"
  | "analysis_failed"
  | "analysis_result_viewed"
  | "feedback_submitted"
  | "action_executed"
  | "verification_completed"
  | "product_returned";

export interface GrowthAttribution {
  source: string | null;
  medium: string | null;
  campaign: string | null;
  content: string | null;
  term: string | null;
  referrer: string | null;
  landing_page: string;
  captured_at: string;
}

function safeUrl(value: string | null): string | null {
  if (!value) return null;
  try {
    const parsed = new URL(value);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return null;
    return `${parsed.protocol}//${parsed.host}${parsed.pathname}`;
  } catch {
    return null;
  }
}

function clean(value: string | null | undefined, max = 120): string | null {
  if (!value) return null;
  const result = value.trim();
  if (!result || result.length > max) return null;
  return result;
}

export function captureAttribution(search: string = window.location.search): GrowthAttribution | null {
  const params = new URLSearchParams(search);
  const current = safeUrl(window.location.href) || "/";
  const attribution: GrowthAttribution = {
    source: clean(params.get("utm_source")),
    medium: clean(params.get("utm_medium")),
    campaign: clean(params.get("utm_campaign")),
    content: clean(params.get("utm_content")),
    term: clean(params.get("utm_term")),
    referrer: safeUrl(params.get("referrer") || document.referrer),
    landing_page: current,
    captured_at: new Date().toISOString(),
  };
  const hasCampaign = !!(attribution.source || attribution.campaign || attribution.content);
  const existing = readAttribution();
  const next = hasCampaign ? attribution : existing;
  if (!next) return null;
  try {
    localStorage.setItem(ATTRIBUTION_KEY, JSON.stringify(next));
  } catch {
    /* attribution is non-critical */
  }
  return next;
}

export function readAttribution(): GrowthAttribution | null {
  try {
    const raw = localStorage.getItem(ATTRIBUTION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? parsed as GrowthAttribution : null;
  } catch {
    return null;
  }
}

function clientId(prefix: string): string {
  const random = typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID().replace(/-/g, "")
    : `${Math.random().toString(36).slice(2)}${Date.now().toString(36)}`;
  return `${prefix}_${Date.now().toString(36)}_${random}`.slice(0, 100);
}

export function getGrowthSessionId(): string {
  if (typeof window === "undefined") return "";
  try {
    const existing = window.sessionStorage.getItem(GROWTH_SESSION_KEY);
    if (existing) return existing;
    const next = clientId("session");
    window.sessionStorage.setItem(GROWTH_SESSION_KEY, next);
    return next;
  } catch {
    return clientId("session");
  }
}

function isTestEnvironment(): boolean {
  if (typeof window === "undefined") return false;
  if (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") return true;
  try {
    return localStorage.getItem("lytio.growth.test") === "1";
  } catch {
    return false;
  }
}

export function trackGrowthEvent(
  eventName: GrowthEventName,
  properties: Record<string, string | number | boolean | null> = {},
  options: { projectId?: number | null; eventId?: string } = {},
): void {
  if (typeof window === "undefined") return;
  const attribution = readAttribution() || captureAttribution("");
  // Send only documented attribution dimensions; the API contract rejects extra fields.
  const attributionPayload = attribution
    ? {
        source: attribution.source,
        medium: attribution.medium,
        campaign: attribution.campaign,
        content: attribution.content,
        term: attribution.term,
        referrer: attribution.referrer,
        landing_page: attribution.landing_page,
      }
    : {};
  const nextSessionId = getGrowthSessionId();
  const payload = {
    client_event_id: options.eventId || clientId("evt"),
    event_name: eventName,
    ...attributionPayload,
    session_id: nextSessionId,
    anonymous_id: localStorage.getItem("lytio.growth.anonymous") || null,
    project_id: options.projectId ?? null,
    is_test: isTestEnvironment(),
    occurred_at: new Date().toISOString(),
    properties: {
      ...properties,
      medium: attribution?.medium ?? null,
      term: attribution?.term ?? null,
    },
  };
  try {
    const anonymousId = localStorage.getItem("lytio.growth.anonymous") || clientId("anon");
    localStorage.setItem("lytio.growth.anonymous", anonymousId);
  } catch { /* ignore */ }

  // Fire-and-forget by design. Analytics must never break the product path.
  apiFetch(`${API}/api/growth/events`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    keepalive: true,
  }).catch(() => {});
}
