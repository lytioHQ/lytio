"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";
import { trackGrowthEvent } from "@/lib/growthTracking";

function pageType(pathname: string): string {
  if (pathname === "/" || pathname.startsWith("/zh") || pathname.startsWith("/en")) return "landing";
  if (pathname.startsWith("/demo")) return "demo";
  if (pathname.includes("/login")) return "auth";
  if (pathname.includes("/register")) return "auth";
  if (pathname.startsWith("/workspace")) return "workspace";
  if (pathname.startsWith("/project")) return "project";
  return "other";
}

export default function PageViewTracker() {
  const pathname = usePathname();

  useEffect(() => {
    if (!pathname || pathname.startsWith("/admin/")) return;
    trackGrowthEvent("page_view", { page_type: pageType(pathname) });
  }, [pathname]);

  return null;
}
