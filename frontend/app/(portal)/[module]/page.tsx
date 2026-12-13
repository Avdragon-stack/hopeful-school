"use client";

import {useCallback,useDeferredValue,useEffect,useMemo,useState} from "react";
import {useParams} from "next/navigation";
import {AlertTriangle,BookOpen,Database,RefreshCw,Search,ShieldCheck} from "lucide-react";
import {api} from "@/lib/api";
import {useI18n} from "@/lib/i18n";
import type {DashboardData,Page} from "@/lib/types";

type Row=Record<string,unknown>;
type Column={field:string;label:string;kind?:"date"|"money"|"boolean"|"status"|"number"};
type Resource={label:string;endpoint:string;columns:Column[];search?:boolean};
type ModuleConfig={title:string;description:string;resources:Resource[]};

const modules:Record<string,ModuleConfig>={
 admissions:{title:"nav.admissions",description:"modules.admissions",resources:[
  {label:"modules.applications",endpoint:"applications/",search:true,columns:[{field:"application_number",label:"moduleFields.reference"},{field:"first_name|middle_name|last_name",label:"moduleFields.name"},{field:"applying_grade_name",label:"moduleFields.grade"},{field:"status",label:"moduleFields.status",kind:"status"},{field:"created_at",label:"moduleFields.date",kind:"date"}]},
 ]},
 staff:{title:"nav.staff",description:"modules.staff",resources:[
  {label:"modules.staffDirectory",endpoint:"staff/",search:true,columns:[{field:"employee_id",label:"moduleFields.reference"},{field:"full_name",label:"moduleFields.name"},{field:"email",label:"moduleFields.email"},{field:"contract_type",label:"moduleFields.type",kind:"status"},{field:"is_active",label:"moduleFields.active",kind:"boolean"}]},
 ]},
 academics:{title:"nav.classes",description:"modules.academics",resources:[
  {label:"modules.classes",endpoint:"classes/",search:true,columns:[{field:"name",label:"moduleFields.name"},{field:"grade_name",label:"moduleFields.grade"},{field:"section_name",label:"moduleFields.section"},{field:"shift",label:"moduleFields.shift",kind:"status"},{field:"enrolled_count",label:"moduleFields.learners",kind:"number"}]},
  {label:"modules.subjects",endpoint:"subjects/",search:true,columns:[{field:"code",label:"moduleFields.reference"},{field:"name",label:"moduleFields.name"},{field:"department",label:"moduleFields.department"},{field:"is_active",label:"moduleFields.active",kind:"boolean"}]},
  {label:"modules.academicYears",endpoint:"academic-years/",columns:[{field:"name",label:"moduleFields.name"},{field:"start_date",label:"moduleFields.start",kind:"date"},{field:"end_date",label:"moduleFields.end",kind:"date"},{field:"status",label:"moduleFields.status",kind:"status"},{field:"is_current",label:"moduleFields.current",kind:"boolean"}]},
 ]},
 timetable:{title:"nav.timetable",description:"modules.timetable",resources:[
  {label:"modules.schedule",endpoint:"timetable/",columns:[{field:"day_of_week",label:"moduleFields.day",kind:"status"},{field:"starts_at",label:"moduleFields.start"},{field:"ends_at",label:"moduleFields.end"},{field:"subject_name",label:"moduleFields.subject"},{field:"teacher_name",label:"moduleFields.teacher"}]},
 ]},
 exams:{title:"nav.exams",description:"modules.exams",resources:[
  {label:"modules.exams",endpoint:"exams/",search:true,columns:[{field:"title",label:"moduleFields.name"},{field:"subject_name",label:"moduleFields.subject"},{field:"exam_type",label:"moduleFields.type",kind:"status"},{field:"exam_date",label:"moduleFields.date",kind:"date"},{field:"is_published",label:"moduleFields.published",kind:"boolean"}]},
  {label:"modules.results",endpoint:"results/",columns:[{field:"student_name",label:"moduleFields.learner"},{field:"percentage",label:"moduleFields.score",kind:"number"},{field:"letter_grade",label:"moduleFields.grade"},{field:"is_passing",label:"moduleFields.passing",kind:"boolean"},{field:"approved_at",label:"moduleFields.approved",kind:"date"}]},
 ]},
 assignments:{title:"nav.assignments",description:"modules.assignments",resources:[
  {label:"modules.assignments",endpoint:"assignments/",search:true,columns:[{field:"title",label:"moduleFields.name"},{field:"due_at",label:"moduleFields.due",kind:"date"},{field:"maximum_mark",label:"moduleFields.maximum",kind:"number"},{field:"published_at",label:"moduleFields.published",kind:"date"}]},
  {label:"modules.submissions",endpoint:"assignment-submissions/",columns:[{field:"submitted_at",label:"moduleFields.submitted",kind:"date"},{field:"mark",label:"moduleFields.score",kind:"number"},{field:"feedback",label:"moduleFields.feedback"},{field:"graded_at",label:"moduleFields.graded",kind:"date"}]},
 ]},
 communication:{title:"nav.communication",description:"modules.communication",resources:[
  {label:"modules.announcements",endpoint:"announcements/",search:true,columns:[{field:"title",label:"moduleFields.name"},{field:"audience",label:"moduleFields.audience",kind:"status"},{field:"author_name",label:"moduleFields.owner"},{field:"published_at",label:"moduleFields.published",kind:"date"},{field:"is_pinned",label:"moduleFields.pinned",kind:"boolean"}]},
  {label:"modules.events",endpoint:"events/",search:true,columns:[{field:"title",label:"moduleFields.name"},{field:"event_type",label:"moduleFields.type",kind:"status"},{field:"starts_at",label:"moduleFields.start",kind:"date"},{field:"location",label:"moduleFields.location"},{field:"audience",label:"moduleFields.audience",kind:"status"}]},
 ]},
 library:{title:"nav.library",description:"modules.library",resources:[
  {label:"modules.catalogue",endpoint:"library/books/",search:true,columns:[{field:"title",label:"moduleFields.name"},{field:"isbn",label:"moduleFields.reference"},{field:"publisher",label:"moduleFields.publisher"},{field:"publication_year",label:"moduleFields.year",kind:"number"},{field:"available_copies",label:"moduleFields.available",kind:"number"}]},
  {label:"modules.loans",endpoint:"library/loans/",columns:[{field:"book_title",label:"moduleFields.book"},{field:"borrower_name",label:"moduleFields.borrower"},{field:"borrowed_at",label:"moduleFields.start",kind:"date"},{field:"due_at",label:"moduleFields.due",kind:"date"},{field:"returned_at",label:"moduleFields.returned",kind:"date"},{field:"fine_amount",label:"moduleFields.fine",kind:"money"}]},
 ]},
 transport:{title:"nav.transport",description:"modules.transport",resources:[
  {label:"modules.routes",endpoint:"transport/routes/",columns:[{field:"code",label:"moduleFields.reference"},{field:"name",label:"moduleFields.name"},{field:"monthly_fee",label:"moduleFields.monthlyFee",kind:"money"},{field:"estimated_minutes",label:"moduleFields.duration",kind:"number"}]},
  {label:"modules.vehicles",endpoint:"transport/vehicles/",columns:[{field:"plate_number",label:"moduleFields.reference"},{field:"make_model",label:"moduleFields.name"},{field:"capacity",label:"moduleFields.capacity",kind:"number"},{field:"driver_name",label:"moduleFields.driver"},{field:"is_active",label:"moduleFields.active",kind:"boolean"}]},
 ]},
 inventory:{title:"nav.inventory",description:"modules.inventory",resources:[
  {label:"modules.assets",endpoint:"inventory/",search:true,columns:[{field:"asset_code",label:"moduleFields.reference"},{field:"name",label:"moduleFields.name"},{field:"quantity",label:"moduleFields.quantity",kind:"number"},{field:"condition",label:"moduleFields.condition",kind:"status"},{field:"location",label:"moduleFields.location"}]},
 ]},
 settings:{title:"nav.settings",description:"modules.settings",resources:[
  {label:"modules.schoolProfile",endpoint:"settings/",columns:[{field:"name",label:"moduleFields.name"},{field:"email",label:"moduleFields.email"},{field:"phone",label:"moduleFields.phone"},{field:"timezone",label:"moduleFields.timezone"},{field:"default_language",label:"moduleFields.language",kind:"status"}]},
  {label:"modules.backups",endpoint:"backups/",columns:[{field:"backup_type",label:"moduleFields.type",kind:"status"},{field:"status",label:"moduleFields.status",kind:"status"},{field:"started_at",label:"moduleFields.start",kind:"date"},{field:"completed_at",label:"moduleFields.end",kind:"date"},{field:"size_bytes",label:"moduleFields.size",kind:"number"}]},
 ]},
};

function valueAt(row:Row,path:string):unknown{return path.split(".").reduce<unknown>((value,key)=>value&&typeof value==="object"?(value as Row)[key]:undefined,row)}
function textValue(row:Row,field:string):string{
 const values=field.split("|").map(path=>valueAt(row,path)).filter(value=>value!==null&&value!==undefined&&String(value).trim());
 return values.map(String).join(" ")||"—";
}
function displayValue(row:Row,column:Column,locale:string){
 const raw=valueAt(row,column.field.split("|")[0]);
 if(raw===null||raw===undefined||raw==="")return <span className="text-slate-300">—</span>;
 if(column.kind==="boolean")return <span className={`rounded-full px-2 py-1 text-[10px] font-bold ${raw?"bg-emerald-50 text-emerald-700":"bg-slate-100 text-slate-500"}`}>{raw?"✓":"—"}</span>;
 if(column.kind==="status")return <span className="rounded-full bg-blue-50 px-2 py-1 text-[10px] font-bold capitalize text-blue-700 dark:bg-blue-500/10 dark:text-blue-200">{String(raw).replaceAll("_"," ")}</span>;
 if(column.kind==="date"){
  const date=new Date(String(raw));return Number.isNaN(date.getTime())?String(raw):new Intl.DateTimeFormat(locale,{dateStyle:"medium",...(String(raw).includes("T")?{timeStyle:"short" as const}:{})}).format(date);
 }
 if(column.kind==="money")return `ETB ${new Intl.NumberFormat(locale,{maximumFractionDigits:2}).format(Number(raw))}`;
 if(column.kind==="number")return new Intl.NumberFormat(locale,{maximumFractionDigits:2}).format(Number(raw));
 return textValue(row,column.field);
}

export default function ModulePage(){
 const {module}=useParams<{module:string}>();
 const {t,language}=useI18n();
 const config=modules[module];
 const [resourceIndex,setResourceIndex]=useState(0),[rows,setRows]=useState<Row[]>([]),[count,setCount]=useState(0),[page,setPage]=useState(1),[query,setQuery]=useState(""),[loading,setLoading]=useState(true),[error,setError]=useState("");
 const deferredQuery=useDeferredValue(query);
 const resource=config?.resources[resourceIndex];
 const locale=language==="am"?"am-ET":"en-ET";
 const load=useCallback(async()=>{
  if(!resource)return;
  setLoading(true);setError("");
  try{
   const params=new URLSearchParams({page:String(page)});if(deferredQuery.trim())params.set("search",deferredQuery.trim());
   const data=await api<Page<Row>>(`${resource.endpoint}?${params}`);
   setRows(data.results||[]);setCount(data.count||0);
  }catch(reason){setRows([]);setCount(0);setError(reason instanceof Error?reason.message:t("modules.loadError"))}
  finally{setLoading(false)}
 },[deferredQuery,page,resource,t]);
 useEffect(()=>{void load()},[load]);
 useEffect(()=>{setPage(1);setQuery("")},[resourceIndex]);
 const totalPages=Math.max(1,Math.ceil(count/25));
 const title=useMemo(()=>config?t(config.title):t("common.comingSoon"),[config,t]);
 if(module==="reports")return <ReportsPage/>;
 if(!config)return <div className="card p-8"><AlertTriangle className="text-amber-500"/><h1 className="mt-4 text-xl font-bold">{t("common.comingSoon")}</h1></div>;
 return <div className="animate-rise space-y-5">
  <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><div className="eyebrow">{t("modules.secureWorkspace")}</div><h1 className="page-title mt-2">{title}</h1><p className="mt-1 max-w-2xl text-[13px] text-slate-500">{t(config.description)}</p></div><button onClick={()=>void load()} disabled={loading} className="btn-secondary"><RefreshCw size={15} className={loading?"animate-spin":""}/>{t("modules.refresh")}</button></header>
  <section className="card overflow-hidden">
   <div className="flex flex-col gap-3 border-b border-slate-100 p-4 dark:border-white/10 lg:flex-row lg:items-center lg:justify-between">
    <div className="flex flex-wrap gap-2">{config.resources.map((item,index)=><button key={item.endpoint} onClick={()=>setResourceIndex(index)} className={`rounded-xl px-3 py-2 text-xs font-bold transition ${resourceIndex===index?"bg-forest-700 text-white":"bg-slate-100 text-slate-500 hover:bg-slate-200 dark:bg-white/5"}`}>{t(item.label)}</button>)}</div>
    {resource.search&&<label className="relative block"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"/><input value={query} onChange={event=>{setPage(1);setQuery(event.target.value)}} className="input !w-full !py-2 !pl-9 sm:!w-72" placeholder={t("modules.search")}/></label>}
   </div>
   {error?<div role="alert" className="grid min-h-72 place-items-center p-8 text-center"><div><AlertTriangle size={28} className="mx-auto text-red-500"/><h2 className="mt-3 font-bold">{t("modules.loadError")}</h2><p className="mt-1 text-xs text-slate-500">{error}</p><button onClick={()=>void load()} className="btn-primary mt-4"><RefreshCw size={15}/>{t("modules.retry")}</button></div></div>:
   loading?<div className="space-y-3 p-5">{[1,2,3,4,5].map(item=><div key={item} className="skeleton h-14 rounded-xl"/>)}</div>:
   rows.length?<div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left"><thead><tr className="bg-slate-50/80 text-[9px] uppercase tracking-wider text-slate-400 dark:bg-white/[.025]">{resource.columns.map(column=><th key={column.field} className="px-5 py-3 font-bold">{t(column.label)}</th>)}</tr></thead><tbody className="divide-y divide-slate-100 dark:divide-white/10">{rows.map((row,index)=><tr key={String(row.id||index)} className="transition hover:bg-slate-50/70 dark:hover:bg-white/[.025]">{resource.columns.map((column,columnIndex)=><td key={column.field} className={`max-w-xs px-5 py-3 text-[11px] ${columnIndex===0?"font-semibold text-slate-800 dark:text-white":"text-slate-500 dark:text-slate-300"}`}>{displayValue(row,column,locale)}</td>)}</tr>)}</tbody></table></div>:
   <div className="grid min-h-72 place-items-center text-center"><div><Database size={30} className="mx-auto text-slate-300"/><h2 className="mt-3 text-sm font-bold">{t("modules.empty")}</h2><p className="mt-1 text-xs text-slate-400">{t("modules.emptyHelp")}</p></div></div>}
   <footer className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-[10px] text-slate-400 dark:border-white/10"><span>{t("modules.showing")} {rows.length} / {count}</span><div className="flex items-center gap-2"><button disabled={page<=1||loading} onClick={()=>setPage(value=>value-1)} className="rounded-lg border border-slate-200 px-3 py-1.5 font-bold disabled:opacity-40 dark:border-white/10">{t("modules.previous")}</button><span>{page} / {totalPages}</span><button disabled={page>=totalPages||loading} onClick={()=>setPage(value=>value+1)} className="rounded-lg border border-slate-200 px-3 py-1.5 font-bold disabled:opacity-40 dark:border-white/10">{t("modules.next")}</button></div></footer>
  </section>
  <div className="flex items-center gap-2 rounded-xl border border-emerald-100 bg-emerald-50 p-3 text-[10px] font-semibold text-emerald-700 dark:border-emerald-500/20 dark:bg-emerald-500/10 dark:text-emerald-200"><ShieldCheck size={15}/>{t("modules.scopeNotice")}</div>
 </div>
}

function ReportsPage(){
 const {t,language}=useI18n();const [data,setData]=useState<DashboardData|null>(null),[error,setError]=useState("");
 useEffect(()=>{api<DashboardData>("dashboard/summary/").then(setData).catch(reason=>setError(reason instanceof Error?reason.message:t("modules.loadError")))},[t]);
 const locale=language==="am"?"am-ET":"en-ET";
 if(error)return <div className="card p-8 text-center text-sm text-red-600">{error}</div>;
 if(!data)return <div className="space-y-3">{[1,2,3].map(item=><div key={item} className="skeleton h-28 rounded-2xl"/>)}</div>;
 const metrics=[
  ["dashboard.students",data.metrics.active_students],["dashboard.teachers",data.metrics.teachers],["dashboard.attendance",data.metrics.present_today],["dashboard.outstanding",`ETB ${Number(data.metrics.outstanding_tuition).toLocaleString(locale)}`],["dashboard.monthlyRevenue",`ETB ${Number(data.metrics.monthly_revenue).toLocaleString(locale)}`],["dashboard.average",`${data.metrics.average_score||0}%`],
 ];
 return <div className="animate-rise space-y-5"><header><div className="eyebrow">{t("modules.secureWorkspace")}</div><h1 className="page-title mt-2">{t("nav.reports")}</h1><p className="mt-1 text-[13px] text-slate-500">{t("modules.reports")}</p></header><div className="grid grid-cols-2 gap-3 lg:grid-cols-3">{metrics.map(([label,value])=><div key={String(label)} className="card p-5"><BookOpen size={18} className="text-forest-600"/><div className="mt-4 text-2xl font-bold">{value}</div><div className="mt-1 text-[11px] text-slate-400">{t(String(label))}</div></div>)}</div><div className="grid gap-4 lg:grid-cols-2"><section className="card p-5"><h2 className="font-bold">{t("dashboard.systemAlerts")}</h2><div className="mt-4 space-y-3 text-sm"><ReportRow label={t("dashboard.overdue")} value={data.alerts.overdue_invoices}/><ReportRow label={t("dashboard.applications")} value={data.alerts.pending_applications}/><ReportRow label={t("dashboard.identity")} value={data.alerts.pending_identity_reviews}/></div></section><section className="card p-5"><h2 className="font-bold">{t("dashboard.enrollment")}</h2><div className="mt-4 space-y-3">{data.charts.enrollment_by_grade.map(row=><ReportRow key={row["enrollments__classroom__grade__name"]} label={row["enrollments__classroom__grade__name"]} value={row.count}/>)}</div></section></div><div className="rounded-xl border border-emerald-100 bg-emerald-50 p-3 text-[10px] font-semibold text-emerald-700"><ShieldCheck size={15} className="mr-2 inline"/>{t("modules.scopeNotice")}</div></div>
}
function ReportRow({label,value}:{label:string;value:string|number}){return <div className="flex items-center justify-between rounded-xl bg-slate-50 px-4 py-3 dark:bg-white/5"><span className="text-xs text-slate-500">{label}</span><b>{value}</b></div>}
