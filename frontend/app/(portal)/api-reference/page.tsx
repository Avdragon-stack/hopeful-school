"use client";
import Link from "next/link";
import {useI18n} from "@/lib/i18n";
import {ArrowLeft,BookOpen,ExternalLink} from "lucide-react";
const groups=[
 ["Authentication",["POST /api/v1/auth/token/","POST /api/v1/auth/token/refresh/","GET /api/v1/auth/me/"]],
 ["Students",["GET · POST /api/v1/students/","GET · POST /api/v1/enrollments/","GET · POST /api/v1/applications/"]],
 ["Academics",["GET /api/v1/classes/","GET · POST /api/v1/exams/","GET · POST /api/v1/results/"]],
 ["Operations",["POST /api/v1/attendance/records/bulk/","GET · POST /api/v1/invoices/","GET · POST /api/v1/payments/"]]
];
export default function APIReferencePage(){const {t}=useI18n();return <div className="animate-rise space-y-5"><div><h1 className="page-title">{t("common.apiReference")}</h1><p className="mt-1 text-[13px] text-slate-500">{t("common.apiSubtitle")}</p></div><div className="card p-5 md:p-7"><div className="grid gap-4 md:grid-cols-2">{groups.map(([name,endpoints])=><section key={name as string} className="rounded-2xl border border-slate-100 p-5 dark:border-white/10"><div className="flex items-center gap-2 text-sm font-bold"><BookOpen size={16} className="text-forest-600"/>{name}</div><div className="mt-4 space-y-2">{(endpoints as string[]).map(endpoint=><code key={endpoint} className="block rounded-lg bg-slate-50 px-3 py-2 text-[10px] text-slate-600 dark:bg-white/5 dark:text-slate-300">{endpoint}</code>)}</div></section>)}</div><div className="mt-6 flex flex-wrap gap-3"><Link href="/dashboard" className="btn-secondary"><ArrowLeft size={16}/>{t("common.back")}</Link><a href="/api/backend/health" className="btn-primary">{t("common.checkHealth")}<ExternalLink size={14}/></a></div></div></div>}
