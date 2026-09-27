import type {Metadata, Viewport} from "next";
import "./globals.css";
import {I18nProvider} from "@/lib/i18n";
import {PWARegister} from "@/components/PWARegister";

export const metadata:Metadata = {
  title:{default:"Hopeful Generation Academy", template:"%s | Hopeful Generation Academy"},
  description:"Secure school identity, fee collection and management portal for Hopeful Generation Academy.",
  manifest:"/manifest.json",
  icons:{icon:[{url:"/branding/hga-crest-64.png",sizes:"64x64",type:"image/png"}],apple:[{url:"/branding/hga-crest-192.png",sizes:"192x192",type:"image/png"}]},
  robots:{index:false, follow:false}
};
export const viewport:Viewport = {themeColor:"#123C32", width:"device-width", initialScale:1};
export default function RootLayout({children}:{children:React.ReactNode}) {
  return <html lang="en" suppressHydrationWarning><body><I18nProvider><PWARegister/>{children}</I18nProvider></body></html>;
}
