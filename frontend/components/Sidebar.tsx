"use client";
import Link from "next/link";
import {usePathname} from "next/navigation";
import {BookOpen, Bus, CalendarDays, ChevronLeft, ClipboardCheck, CreditCard, FileBarChart, GraduationCap, IdCard, LayoutDashboard, Library, Megaphone, PackageOpen, ScanFace, ScanLine, Settings, ShieldCheck, SlidersHorizontal, UserCheck, UserRoundPlus, UsersRound, X, type LucideIcon} from "lucide-react";
import clsx from "clsx";
import {Brand} from "./Brand";
import {useI18n} from "@/lib/i18n";
import type {User} from "@/lib/types";

type NavItem={label:string; href:string; icon:LucideIcon; permission?:string};
const sections:{title:string; items:NavItem[]}[]=[
  {title:"nav.overview",items:[{label:"nav.dashboard",href:"/dashboard",icon:LayoutDashboard}]},
  {title:"nav.people",items:[{label:"nav.approvals",href:"/approvals",icon:UserCheck,permission:"accounts.approve"},{label:"nav.photoReviews",href:"/photo-reviews",icon:ScanFace,permission:"photos.review"},{label:"nav.students",href:"/students",icon:UsersRound,permission:"students.view"},{label:"nav.admissions",href:"/admissions",icon:UserRoundPlus,permission:"admissions.view"},{label:"nav.staff",href:"/staff",icon:GraduationCap,permission:"staff.view"}]},
  {title:"nav.identity",items:[{label:"nav.digitalId",href:"/digital-id",icon:IdCard,permission:"idcards.view_self"},{label:"nav.guardianConsent",href:"/guardian-consent",icon:ShieldCheck,permission:"consents.record_linked"},{label:"nav.gate",href:"/gate",icon:ScanLine,permission:"idcards.verify_gate"}]},
  {title:"nav.academics",items:[{label:"nav.classes",href:"/academics",icon:BookOpen,permission:"academics.view"},{label:"nav.timetable",href:"/timetable",icon:CalendarDays,permission:"timetable.view"},{label:"nav.attendance",href:"/attendance",icon:ClipboardCheck,permission:"attendance.manage"},{label:"nav.exams",href:"/exams",icon:FileBarChart,permission:"exams.view"},{label:"nav.assignments",href:"/assignments",icon:BookOpen,permission:"assignments.view"}]},
  {title:"nav.operations",items:[{label:"nav.finance",href:"/finance",icon:CreditCard,permission:"payments.view"},{label:"nav.communication",href:"/communication",icon:Megaphone,permission:"announcements.view"},{label:"nav.library",href:"/library",icon:Library,permission:"library.view"},{label:"nav.transport",href:"/transport",icon:Bus,permission:"transport.view"}]},
  {title:"nav.more",items:[{label:"nav.controlCenter",href:"/control-center",icon:SlidersHorizontal,permission:"modules.manage"},{label:"nav.inventory",href:"/inventory",icon:PackageOpen,permission:"inventory.view"},{label:"nav.reports",href:"/reports",icon:FileBarChart,permission:"reports.view"},{label:"nav.settings",href:"/settings",icon:Settings,permission:"settings.manage"}]}
];
export function Sidebar({open,onClose,collapsed,onCollapse,user}:{open:boolean;onClose:()=>void;collapsed:boolean;onCollapse:()=>void;user:User|null}) {
  const path=usePathname(); const {t}=useI18n();
  const allowed=(item:NavItem)=>!item.permission||Boolean(user&&(user.permissions.includes("*")||user.permissions.includes(item.permission)));
  return <>
    {open&&<button aria-label="Close navigation" className="fixed inset-0 z-40 bg-black/40 backdrop-blur-sm lg:hidden" onClick={onClose}/>}
    <aside className={clsx("fixed inset-y-0 left-0 z-50 flex flex-col border-r border-white/10 bg-forest-900 text-white transition-all duration-300 lg:translate-x-0",open?"translate-x-0":"-translate-x-full",collapsed?"lg:w-[82px]":"w-[268px] lg:w-[268px]")}>
      <div className="flex h-[76px] items-center justify-between border-b border-white/10 px-5"><Brand compact={collapsed} light/><button onClick={onClose} className="rounded-lg p-2 text-white/60 hover:bg-white/10 hover:text-white lg:hidden"><X size={19}/></button></div>
      <nav className="flex-1 overflow-y-auto px-3 py-5">
        {sections.map(section=><div key={section.title} className="mb-5">
          {!collapsed&&<div className="mb-2 px-3 text-[9px] font-bold uppercase tracking-[.2em] text-white/35">{t(section.title)}</div>}
          <div className="space-y-1">{section.items.filter(allowed).map(item=>{const active=path===item.href||path.startsWith(item.href+"/"); const Icon=item.icon; return <Link key={item.href} href={item.href} onClick={onClose} title={collapsed?t(item.label):undefined} className={clsx("group flex h-10 items-center rounded-xl text-[13px] font-medium transition",collapsed?"justify-center px-0":"gap-3 px-3",active?"bg-white/[.12] text-white shadow-inner":"text-white/58 hover:bg-white/[.07] hover:text-white")}><Icon size={18} strokeWidth={active?2.25:1.8}/>{!collapsed&&<span>{t(item.label)}</span>}{active&&!collapsed&&<span className="ml-auto h-1.5 w-1.5 rounded-full bg-gold-400"/>}</Link>})}</div>
        </div>)}
      </nav>
      <div className="border-t border-white/10 p-3"><button onClick={onCollapse} className={clsx("hidden h-10 w-full items-center rounded-xl text-[12px] text-white/45 transition hover:bg-white/[.07] hover:text-white lg:flex",collapsed?"justify-center":"gap-3 px-3")}><ChevronLeft size={17} className={clsx("transition",collapsed&&"rotate-180")}/>{!collapsed&&t("nav.collapse")}</button></div>
    </aside>
  </>;
}
