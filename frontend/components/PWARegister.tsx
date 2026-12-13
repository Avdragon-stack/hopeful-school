"use client";
import {useEffect} from "react";
export function PWARegister(){
 useEffect(()=>{if("serviceWorker" in navigator&&process.env.NODE_ENV==="production")navigator.serviceWorker.register("/sw.js",{scope:"/"}).catch(()=>undefined)},[]);
 return null;
}
