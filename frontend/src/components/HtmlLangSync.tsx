"use client";

import { useEffect } from "react";
import { useInitialUiLang } from "@/lib/InitialUiLangContext";

/**
 * M2.3: keeps <html lang> in sync with the resolved UI language after hydration.
 * Server sets the initial lang from the IP-detect cookie; this effect applies the
 * full client resolution (localStorage -> navigator -> cookie -> zh) once mounted.
 */
export default function HtmlLangSync() {
  const initialUiLang = useInitialUiLang();
  useEffect(() => {
    // Explicit language routes own their language; the stored preference must
    // not override the URL-declared locale after hydration.
    if (/^\/(zh|en)(\/|$)/.test(window.location.pathname)) return;
    document.documentElement.lang = initialUiLang;
  }, [initialUiLang]);
  return null;
}
