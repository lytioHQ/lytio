"use client";

import { useEffect, useState } from "react";
import { persistUiLang, readStoredUiLang, swapLocalePath, UILanguage } from "@/lib/i18n";
import { useRouter } from "next/navigation";
import { useInitialUiLang } from "@/lib/InitialUiLangContext";

/**
 * Shared UI-language state for client pages (M2.3.2).
 * Mirrors the uiLang handling inside useAnalysisPipeline without touching it:
 * - initialize from localStorage -> browser -> IP cookie -> zh
 * - persist manual choices to localStorage + cookie + <html lang>
 */
export function useUiLang(initialLang?: UILanguage) {
  const initialUiLang = useInitialUiLang();
  const router = useRouter();
  const [uiLang, setUiLang] = useState<UILanguage>(
    () => initialLang ?? initialUiLang,
  );

  useEffect(() => {
    if (initialLang) persistUiLang(initialLang);
    else {
      // Router-cache restores can resurface a stale mount-time language on
      // history navigation; stored preference is the source of truth for
      // locale-less pages.
      const stored = readStoredUiLang();
      if (stored && stored !== uiLang) {
        setUiLang(stored);
        persistUiLang(stored);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function handleUiLangChange(lang: UILanguage) {
    setUiLang(lang);
    persistUiLang(lang);
    // Every supported UI language has an explicit URL route; switching keeps
    // the current path and query string so URL and UI always match.
    if (typeof window !== "undefined") {
      const swapped = swapLocalePath(window.location.pathname, lang);
      if (swapped && swapped !== window.location.pathname) {
        router.push(`${swapped}${window.location.search}`);
      }
    }
  }

  return { uiLang, handleUiLangChange };
}
