"use client";
import Image from "next/image";
import {useI18n} from "@/lib/i18n";

export function Brand({compact=false, light=false}:{compact?:boolean; light?:boolean}) {
  const {t}=useI18n();
  return <div className="flex items-center gap-3">
    <div className={`grid h-12 w-12 shrink-0 place-items-center overflow-hidden rounded-xl ${light?"bg-white":"bg-white shadow-sm ring-1 ring-slate-100 dark:ring-white/10"}`}>
      <Image src="/branding/hga-crest-192.png" alt={t("brand.logoAlt")} width={48} height={48} className="h-full w-full object-contain" priority/>
    </div>
    {!compact&&<div className="leading-tight"><div className={`text-[16px] font-extrabold tracking-tight ${light?"text-white":"text-slate-900 dark:text-white"}`}>{t("brand.name")} <span className="font-medium text-gold-500">{t("brand.country")}</span></div><div className={`mt-0.5 text-[9px] font-semibold uppercase tracking-[.17em] ${light?"text-white/50":"text-slate-400"}`}>{t("brand.system")}</div></div>}
  </div>;
}
