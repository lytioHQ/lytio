"use client";

import { createContext, useContext, type ReactNode } from "react";
import type { UILanguage } from "./i18n";

const InitialUiLangContext = createContext<UILanguage>("zh");

export function InitialUiLangProvider({
  initialUiLang,
  children,
}: {
  initialUiLang: UILanguage;
  children: ReactNode;
}) {
  return (
    <InitialUiLangContext.Provider value={initialUiLang}>
      {children}
    </InitialUiLangContext.Provider>
  );
}

export function useInitialUiLang(): UILanguage {
  return useContext(InitialUiLangContext);
}
