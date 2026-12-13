"use client";
import {Globe2,ShieldCheck} from "lucide-react";
import {Brand} from "./Brand";
import {useI18n} from "@/lib/i18n";
export function AuthCard({children}:{children:React.ReactNode}){const {language,setLanguage,t}=useI18n();return <main className="min-h-screen bg-[#f5f8f6] px-4 py-8 dark:bg-[#0d1613] sm:py-12"><div className="mx-auto w-full max-w-lg"><div className="mb-8 flex items-center justify-between"><Brand/><button onClick={()=>setLanguage(language==="en"?"am":"en")} className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-bold text-slate-600 shadow-sm dark:border-white/10 dark:bg-white/5 dark:text-slate-200"><Globe2 size={15}/>{language==="en"?"አማ":"EN"}</button></div><section className="card p-6 shadow-float sm:p-8">{children}</section><div className="mt-6 flex items-center justify-center gap-2 text-center text-[11px] text-slate-400"><ShieldCheck size={14}/>{t("auth.security")}</div></div></main>}
