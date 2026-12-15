"use client";

import { useEffect, useState } from "react";
import { persistUiLang, readStoredUiLang, UILanguage } from "@/lib/i18n";
import { useInitialUiLang } from "@/lib/InitialUiLangContext";

/**
 * Shared UI-language state for client pages (M2.3.2).
 * Mirrors the uiLang handling inside useAnalysisPipeline without touching it:
 * - initialize from localStorage -> browser -> IP cookie -> zh
 * - persist manual choices to localStorage + cookie + <html lang>
 */
export function useUiLang(initialLang?: UILanguage) {
  const initialUiLang = useInitialUiLang();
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
  }

  return { uiLang, handleUiLangChange };
}
