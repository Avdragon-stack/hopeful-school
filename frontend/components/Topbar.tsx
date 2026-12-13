"use client";

import Link from "next/link";
import {useCallback,useEffect,useRef,useState} from "react";
import {Bell,Check,ChevronDown,Globe2,Menu,Moon,Plus,Search,Sun,UserRound,X} from "lucide-react";
import {api} from "@/lib/api";
import {useI18n} from "@/lib/i18n";
import type {Page,User} from "@/lib/types";

type SearchResult={type:string;id:string;title:string;subtitle:string;url:string};
type PortalNotification={
  id:string;notification_type:string;title:string;message:string;channel:string;
  status:"queued"|"sent"|"delivered"|"failed"|"read";action_url:string;
  created_at:string;updated_at:string;sent_at:string|null;read_at:string|null;
};

function SearchControl({compact=false}:{compact?:boolean}){
  const {t}=useI18n();
  const [active,setActive]=useState(false),[query,setQuery]=useState(""),[results,setResults]=useState<SearchResult[]>([]);
  const [searching,setSearching]=useState(false),[error,setError]=useState("");
  const root=useRef<HTMLDivElement>(null);
  const trimmed=query.trim();

  useEffect(()=>{
    const close=(event:MouseEvent)=>{if(root.current&&!root.current.contains(event.target as Node))setActive(false)};
    document.addEventListener("mousedown",close);
    return()=>document.removeEventListener("mousedown",close);
  },[]);
  useEffect(()=>{
    if(trimmed.length<2){setResults([]);setSearching(false);setError("");return}
    let current=true;
    const timeout=window.setTimeout(async()=>{
      setSearching(true);setError("");
      try{
        const data=await api<{results:SearchResult[]}>(`search/?q=${encodeURIComponent(trimmed)}`);
        if(current)setResults(data.results);
      }catch(e){
        if(current){setResults([]);setError(e instanceof Error?e.message:t("topbar.searchError"))}
      }finally{if(current)setSearching(false)}
    },280);
    return()=>{current=false;window.clearTimeout(timeout)};
  },[trimmed,t]);

  const clear=()=>{setQuery("");setResults([]);setError("")};
  const input=<div className="relative">
    <Search className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" size={17}/>
    <input
      autoFocus={compact&&active}
      value={query}
      onFocus={()=>setActive(true)}
      onChange={event=>{setQuery(event.target.value);setActive(true)}}
      onKeyDown={event=>{if(event.key==="Escape"){clear();setActive(false)}}}
      role="combobox"
      aria-expanded={active&&trimmed.length>=2}
      aria-controls={`global-search-results-${compact?"mobile":"desktop"}`}
      aria-autocomplete="list"
      className="h-10 w-full rounded-xl border border-slate-200 bg-slate-50/80 pl-10 pr-10 text-[13px] outline-none transition focus:border-forest-500 focus:bg-white focus:ring-4 focus:ring-forest-50 dark:border-white/10 dark:bg-white/5 dark:text-white dark:focus:ring-forest-900/30"
      placeholder={t("topbar.search")}
    />
    {query&&<button onClick={clear} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400" aria-label={t("common.close")}><X size={15}/></button>}
  </div>;
  const panel=active&&trimmed.length>=2&&<div id={`global-search-results-${compact?"mobile":"desktop"}`} role="listbox" className="card absolute left-0 right-0 top-12 max-h-[min(26rem,70vh)] overflow-y-auto p-2 shadow-float">
    {searching?<div className="px-3 py-6 text-center text-xs text-slate-400">{t("common.loading")}</div>:
      error?<div role="alert" className="px-3 py-5 text-center text-xs text-red-600">{error}</div>:
      results.length?results.map(result=><a onClick={()=>{clear();setActive(false)}} href={result.url} key={`${result.type}-${result.id}`} role="option" aria-selected="false" className="flex items-center gap-3 rounded-xl px-3 py-2.5 hover:bg-slate-50 dark:hover:bg-white/5">
        <div className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-forest-50 text-forest-700 dark:bg-forest-900 dark:text-forest-100"><Search size={14}/></div>
        <div className="min-w-0"><div className="truncate text-sm font-semibold text-slate-800 dark:text-slate-100">{result.title}</div><div className="truncate text-[11px] text-slate-400">{result.subtitle}</div></div>
        <span className="ml-auto text-[9px] font-bold uppercase tracking-wider text-slate-300">{result.type}</span>
      </a>):<div className="px-3 py-6 text-center text-xs text-slate-400">{t("common.noData")}</div>}
  </div>;

  if(compact)return <div ref={root} className="relative md:hidden">
    <button onClick={()=>setActive(value=>!value)} className="grid h-10 w-10 place-items-center rounded-xl text-slate-500 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/5" aria-label={t("topbar.search")} aria-expanded={active}><Search size={19}/></button>
    {active&&<div className="fixed left-3 right-3 top-[70px] z-50">{input}{panel}</div>}
  </div>;
  return <div ref={root} className="relative hidden w-full max-w-[480px] md:block">{input}{panel}</div>;
}

function NotificationControl(){
  const {t,language}=useI18n();
  const [open,setOpen]=useState(false),[loading,setLoading]=useState(false),[working,setWorking]=useState(false);
  const [items,setItems]=useState<PortalNotification[]>([]),[unread,setUnread]=useState(0),[error,setError]=useState("");

  const refresh=useCallback(async()=>{
    setLoading(true);setError("");
    try{
      const [page,count]=await Promise.all([
        api<Page<PortalNotification>>("notifications/?page_size=8&ordering=-created_at"),
        api<{count:number}>("notifications/unread-count/"),
      ]);
      setItems(page.results);setUnread(count.count);
    }catch(e){setError(e instanceof Error?e.message:t("topbar.notificationError"))}
    finally{setLoading(false)}
  },[t]);
  useEffect(()=>{api<{count:number}>("notifications/unread-count/").then(data=>setUnread(data.count)).catch(()=>{})},[]);
  useEffect(()=>{if(open)void refresh()},[open,refresh]);

  async function markRead(item:PortalNotification){
    setWorking(true);setError("");
    try{
      const updated=await api<PortalNotification>(`notifications/${item.id}/mark-read/`,{method:"POST",body:"{}"});
      setItems(current=>current.map(value=>value.id===updated.id?updated:value));
      if(item.status!=="read")setUnread(value=>Math.max(0,value-1));
      const destination=updated.action_url;
      if(destination.startsWith("/")&&!destination.startsWith("//"))window.location.assign(destination);
    }catch(e){setError(e instanceof Error?e.message:t("topbar.notificationError"))}
    finally{setWorking(false)}
  }
  async function markAllRead(){
    setWorking(true);setError("");
    try{
      await api<{updated:number;unread_count:number}>("notifications/mark-all-read/",{method:"POST",body:"{}"});
      const now=new Date().toISOString();
      setItems(current=>current.map(item=>item.status==="read"?item:{...item,status:"read",read_at:now}));setUnread(0);
    }catch(e){setError(e instanceof Error?e.message:t("topbar.notificationError"))}
    finally{setWorking(false)}
  }
  return <div className="relative">
    <button onClick={()=>setOpen(value=>!value)} className="relative grid h-10 w-10 place-items-center rounded-xl text-slate-500 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/5" aria-label={t("topbar.notifications")} aria-expanded={open}>
      <Bell size={19}/>
      {unread>0&&<span className="absolute right-0 top-0 min-w-4 rounded-full bg-gold-500 px-1 text-center text-[9px] font-extrabold leading-4 text-white ring-2 ring-white dark:ring-[#111c18]">{unread>99?"99+":unread}</span>}
    </button>
    {open&&<div className="card absolute right-0 top-12 w-[min(22rem,calc(100vw-1.5rem))] overflow-hidden shadow-float">
      <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3 dark:border-white/10">
        <div><div className="text-sm font-bold">{t("topbar.notifications")}</div><div className="mt-0.5 text-[10px] text-slate-400">{unread} {t("topbar.unread")}</div></div>
        {unread>0&&<button disabled={working} onClick={()=>void markAllRead()} className="text-[10px] font-bold text-forest-700 disabled:opacity-50 dark:text-forest-300"><Check size={13} className="mr-1 inline"/>{t("topbar.markAllRead")}</button>}
      </div>
      <div className="max-h-[24rem] overflow-y-auto p-2">
        {loading?<div className="px-3 py-8 text-center text-xs text-slate-400">{t("common.loading")}</div>:
          error?<div role="alert" className="m-2 rounded-xl bg-red-50 p-3 text-xs text-red-700 dark:bg-red-500/10 dark:text-red-300">{error}</div>:
          items.length?items.map(item=><button disabled={working} onClick={()=>void markRead(item)} key={item.id} className={`block w-full rounded-xl px-3 py-3 text-left transition hover:bg-slate-50 disabled:opacity-60 dark:hover:bg-white/5 ${item.status!=="read"?"bg-forest-50/60 dark:bg-forest-900/20":""}`}>
            <div className="flex gap-2"><span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${item.status!=="read"?"bg-gold-500":"bg-slate-200 dark:bg-slate-600"}`}/><div className="min-w-0"><div className="text-xs font-bold text-slate-800 dark:text-slate-100">{item.title}</div><p className="mt-1 line-clamp-2 text-[11px] leading-4 text-slate-500 dark:text-slate-400">{item.message}</p><div className="mt-1.5 text-[9px] text-slate-400">{new Date(item.created_at).toLocaleString(language==="am"?"am-ET":"en-ET",{dateStyle:"medium",timeStyle:"short"})}</div></div></div>
          </button>):<div className="px-3 py-8 text-center text-xs text-slate-400">{t("topbar.noNotifications")}</div>}
      </div>
    </div>}
  </div>;
}

export function Topbar({onMenu,user}:{onMenu:()=>void;user:User|null}) {
  const {t,language,setLanguage}=useI18n();
  const [dark,setDark]=useState(false),[profile,setProfile]=useState(false),[quick,setQuick]=useState(false);
  const can=(permission:string)=>Boolean(user&&(user.permissions.includes("*")||user.permissions.includes(permission)));
  const hasQuickActions=can("students.create")||can("attendance.manage")||can("payments.create");
  useEffect(()=>{const enabled=document.cookie.includes("theme=dark");setDark(enabled);document.documentElement.classList.toggle("dark",enabled)},[]);
  const toggleTheme=()=>{const next=!dark;setDark(next);document.documentElement.classList.toggle("dark",next);document.cookie=`theme=${next?"dark":"light"}; path=/; max-age=31536000; samesite=lax`};
  const logout=async()=>{await fetch("/api/auth/logout",{method:"POST"});window.location.assign("/login")};
  return <header className="sticky top-0 z-30 flex h-[76px] items-center border-b border-slate-200/80 bg-white/90 px-4 backdrop-blur-xl dark:border-white/10 dark:bg-[#111c18]/90 md:px-7">
    <button onClick={onMenu} className="mr-3 rounded-xl p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/5 lg:hidden" aria-label="Open navigation"><Menu size={21}/></button>
    {can("search.use")&&<SearchControl/>}
    <div className="ml-auto flex items-center gap-1.5 md:gap-2">
      {can("search.use")&&<SearchControl compact/>}
      {hasQuickActions&&<div className="relative hidden sm:block"><button onClick={()=>setQuick(!quick)} className="btn-primary !h-10 !px-3.5" aria-expanded={quick}><Plus size={17}/><span className="hidden xl:inline">{t("topbar.quickAdd")}</span></button>{quick&&<div className="card absolute right-0 top-12 w-48 p-2 shadow-float">{can("students.create")&&<Link onClick={()=>setQuick(false)} href="/students?action=new" className="block rounded-lg px-3 py-2 text-sm hover:bg-slate-50 dark:hover:bg-white/5">{t("dashboard.addStudent")}</Link>}{can("attendance.manage")&&<Link onClick={()=>setQuick(false)} href="/attendance" className="block rounded-lg px-3 py-2 text-sm hover:bg-slate-50 dark:hover:bg-white/5">{t("dashboard.takeAttendance")}</Link>}{can("payments.create")&&<Link onClick={()=>setQuick(false)} href="/finance?action=payment" className="block rounded-lg px-3 py-2 text-sm hover:bg-slate-50 dark:hover:bg-white/5">{t("dashboard.recordPayment")}</Link>}</div>}</div>}
      <button onClick={toggleTheme} className="grid h-10 w-10 place-items-center rounded-xl text-slate-500 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/5" aria-label="Toggle theme">{dark?<Sun size={18}/>:<Moon size={18}/>}</button>
      <button onClick={()=>setLanguage(language==="en"?"am":"en")} className="hidden h-10 items-center gap-1.5 rounded-xl px-2.5 text-xs font-bold text-slate-500 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/5 sm:flex"><Globe2 size={17}/>{language.toUpperCase()}</button>
      {can("notifications.view")&&<NotificationControl/>}
      <div className="relative ml-1 border-l border-slate-200 pl-3 dark:border-white/10"><button onClick={()=>setProfile(!profile)} className="flex items-center gap-2 rounded-xl p-1 hover:bg-slate-50 dark:hover:bg-white/5" aria-expanded={profile}><div className="grid h-9 w-9 place-items-center rounded-xl bg-forest-100 text-sm font-extrabold text-forest-800 dark:bg-forest-800 dark:text-white">{user?.first_name?.[0]||<UserRound size={17}/>}</div><div className="hidden max-w-[130px] text-left xl:block"><div className="truncate text-xs font-bold text-slate-800 dark:text-white">{user?.full_name||"—"}</div><div className="truncate text-[10px] text-slate-400">{user?.roles?.[0]||"—"}</div></div><ChevronDown size={14} className="hidden text-slate-400 xl:block"/></button>{profile&&<div className="card absolute right-0 top-12 w-56 p-2 shadow-float"><div className="border-b border-slate-100 px-3 py-2.5 dark:border-white/10"><div className="truncate text-sm font-bold">{user?.full_name}</div><div className="truncate text-[11px] text-slate-400">{user?.email}</div></div><button onClick={()=>window.location.assign("/settings")} className="mt-1 block w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-slate-50 dark:hover:bg-white/5">{t("topbar.profile")}</button><button onClick={logout} className="block w-full rounded-lg px-3 py-2 text-left text-sm font-medium text-red-600 hover:bg-red-50 dark:hover:bg-red-950/30">{t("topbar.signout")}</button></div>}</div>
    </div>
  </header>;
}
