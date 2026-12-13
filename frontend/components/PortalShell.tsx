"use client";
import {useEffect,useState} from "react";
import {api} from "@/lib/api";
import type {User} from "@/lib/types";
import {Sidebar} from "./Sidebar";
import {Topbar} from "./Topbar";
export function PortalShell({children}:{children:React.ReactNode}) {
  const [menu,setMenu]=useState(false),[collapsed,setCollapsed]=useState(false),[user,setUser]=useState<User|null>(null);
  useEffect(()=>{api<User>("auth/me/").then(setUser).catch(()=>{})},[]);
  return <div className="min-h-screen"><Sidebar open={menu} onClose={()=>setMenu(false)} collapsed={collapsed} onCollapse={()=>setCollapsed(!collapsed)} user={user}/><div className={collapsed?"lg:pl-[82px]":"lg:pl-[268px]"}><Topbar onMenu={()=>setMenu(true)} user={user}/><main className="mx-auto max-w-[1680px] p-4 md:p-7 lg:p-8">{children}</main></div></div>;
}
