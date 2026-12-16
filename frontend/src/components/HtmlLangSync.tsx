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
    // Explicit language routes own their language; the URL-declared locale
    // wins over the stored preference after hydration.
    const urlLocale = window.location.pathname.match(/^\/(zh|en|ja|de)(?=\/|$)/)?.[1];
    if (urlLocale) {
      document.documentElement.lang = urlLocale;
      return;
    }
    document.documentElement.lang = initialUiLang;
  }, [initialUiLang]);
  return null;
}
