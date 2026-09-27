"use client";
import {createContext, useCallback, useContext, useEffect, useMemo, useState} from "react";
import en from "@/public/locales/en.json";
import am from "@/public/locales/am.json";

type Language = "en" | "am";
type Dictionary = typeof en;
type I18nContextValue = {language:Language; setLanguage:(language:Language)=>void; t:(key:string)=>string};
const dictionaries: Record<Language, Dictionary> = {en, am};
const I18nContext = createContext<I18nContextValue | null>(null);

function getPath(source: unknown, path: string): string {
  let value: unknown = source;
  for (const part of path.split(".")) {
    if (!value || typeof value !== "object") return path;
    value = (value as Record<string, unknown>)[part];
  }
  return typeof value === "string" ? value : path;
}

export function I18nProvider({children}:{children:React.ReactNode}) {
  const [language, updateLanguage] = useState<Language>("en");
  useEffect(() => {
    const match = document.cookie.match(/(?:^|; )language=(en|am)/);
    if (match) updateLanguage(match[1] as Language);
  }, []);
  const setLanguage = useCallback((value:Language) => {
    updateLanguage(value);
    document.cookie = `language=${value}; path=/; max-age=31536000; samesite=lax`;
    document.documentElement.lang = value;
  }, []);
  const value = useMemo(() => ({language, setLanguage, t:(key:string)=>getPath(dictionaries[language], key)}), [language, setLanguage]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}
export function useI18n() {
  const context = useContext(I18nContext);
  if (!context) throw new Error("useI18n must be used inside I18nProvider");
  return context;
}
