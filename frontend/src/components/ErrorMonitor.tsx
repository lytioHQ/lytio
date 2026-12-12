"use client";

import { useEffect, useRef } from "react";
import { useAuth } from "@/lib/AuthContext";

const API = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";
const THROTTLE_MS = 60_000;

export default function ErrorMonitor() {
  const { user } = useAuth();
  const sentAt = useRef<Record<string, number>>({});

  useEffect(() => {
    if (!user) return;

    function report(category: string, message: string) {
      const key = `${category}:${message}`;
      const now = Date.now();
      if (sentAt.current[key] && now - sentAt.current[key] < THROTTLE_MS) return;
      sentAt.current[key] = now;
      const token = localStorage.getItem("excelpilot_token");
      if (!token) return;
      fetch(`${API}/api/error-reports`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ category, message, route: window.location.href }),
        keepalive: true,
      }).catch(() => {});
    }

    function handleError(event: ErrorEvent) {
      report("system", event.message || "Unhandled client error");
    }
    function handleRejection(event: PromiseRejectionEvent) {
      const reason = event.reason;
      const message = reason instanceof Error ? reason.message : String(reason ?? "Unhandled promise rejection");
      report(message.includes("fetch") ? "network" : "system", message);
    }

    window.addEventListener("error", handleError);
    window.addEventListener("unhandledrejection", handleRejection);
    return () => {
      window.removeEventListener("error", handleError);
      window.removeEventListener("unhandledrejection", handleRejection);
    };
  }, [user]);

  return null;
}
