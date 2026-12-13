import type {Metadata, Viewport} from "next";
import "./globals.css";
import {I18nProvider} from "@/lib/i18n";
import {PWARegister} from "@/components/PWARegister";
import {SITE_DESCRIPTION,SITE_NAME,siteUrl} from "@/lib/site";

const googleVerification=process.env.GOOGLE_SITE_VERIFICATION;

export const metadata:Metadata = {
  metadataBase:siteUrl(),
  applicationName:SITE_NAME,
  title:{default:SITE_NAME,template:`%s | ${SITE_NAME}`},
  description:SITE_DESCRIPTION,
  keywords:[
    "Hopeful Generation Academy","school in Addis Ababa","secondary school Ethiopia",
    "Grade 9 admission","Grade 10 admission","Grade 11 admission","Grade 12 admission",
    "Natural Science","Social Science","online school admission",
  ],
  category:"education",
  creator:SITE_NAME,
  publisher:SITE_NAME,
  referrer:"strict-origin-when-cross-origin",
  manifest:"/manifest.json",
  icons:{
    icon:[{url:"/branding/hga-crest-64.png",sizes:"64x64",type:"image/png"}],
    apple:[{url:"/branding/hga-crest-192.png",sizes:"192x192",type:"image/png"}],
  },
  openGraph:{
    type:"website",siteName:SITE_NAME,title:SITE_NAME,description:SITE_DESCRIPTION,
    locale:"en_ET",alternateLocale:["am_ET"],images:[{url:"/opengraph-image",width:1200,height:630,alt:`${SITE_NAME} admissions`}],
  },
  twitter:{card:"summary_large_image",title:SITE_NAME,description:SITE_DESCRIPTION,images:["/opengraph-image"]},
  robots:{
    index:true,follow:true,
    googleBot:{index:true,follow:true,"max-image-preview":"large","max-snippet":-1,"max-video-preview":-1},
  },
  verification:googleVerification?{google:googleVerification}:undefined,
  appleWebApp:{capable:true,title:SITE_NAME,statusBarStyle:"default"},
  formatDetection:{telephone:false,email:false,address:false},
};

export const viewport:Viewport = {themeColor:"#123C32",colorScheme:"light dark",width:"device-width",initialScale:1};

export default function RootLayout({children}:{children:React.ReactNode}) {
  return <html lang="en" suppressHydrationWarning><body><I18nProvider><PWARegister/>{children}</I18nProvider></body></html>;
}
