"use client";

import Link from "next/link";
import {Languages, LogIn} from "lucide-react";
import {Brand} from "./Brand";
import {useI18n} from "@/lib/i18n";

export function PublicAdmissionHeader() {
  const {language, setLanguage, t} = useI18n();
  return <header className="border-b border-white/10 bg-[#102f29] text-white">
    <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-4 sm:px-6">
      <Link href="/apply" aria-label={t("brand.school")}><Brand light/></Link>
      <nav className="flex items-center gap-1 sm:gap-3" aria-label={t("publicAdmission.publicNavigation")}>
        <Link className="rounded-xl px-3 py-2 text-xs font-semibold text-white/70 transition hover:bg-white/10 hover:text-white" href="/track-application">{t("publicAdmission.track")}</Link>
        <button className="flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold text-white/70 transition hover:bg-white/10 hover:text-white" onClick={()=>setLanguage(language === "en" ? "am" : "en")}><Languages size={15}/>{language === "en" ? "አማ" : "EN"}</button>
        <Link className="hidden items-center gap-1.5 rounded-xl border border-white/15 px-3 py-2 text-xs font-semibold text-white/80 transition hover:bg-white/10 sm:flex" href="/login"><LogIn size={14}/>{t("publicAdmission.staffLogin")}</Link>
      </nav>
    </div>
  </header>;
}

export function PublicAdmissionShell({children}:{children:React.ReactNode}) {
  const {t}=useI18n();
  return <div className="min-h-screen bg-[#f4f7fb] dark:bg-[#0d1613]"><PublicAdmissionHeader/>{children}<footer className="border-t border-slate-200 bg-white px-4 py-8 text-center text-xs text-slate-500 dark:border-white/10 dark:bg-[#14201c]">© {new Date().getFullYear()} {t("publicAdmission.footer")}</footer></div>;
}
