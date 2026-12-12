import type {MetadataRoute} from "next";
import {absoluteUrl,siteUrl} from "@/lib/site";

export const dynamic="force-dynamic";

export default function robots():MetadataRoute.Robots{
  return {
    rules:[{
      userAgent:"*",
      allow:["/","/apply","/track-application","/branding/"],
      disallow:[
        "/api/","/dashboard","/students","/admissions","/approvals","/attendance",
        "/control-center","/digital-id","/finance","/gate","/guardian-consent",
        "/photo-reviews","/staff","/academics","/timetable","/exams","/assignments",
        "/communication","/library","/transport","/inventory","/reports","/settings",
        "/login","/signup","/onboarding","/forgot-password","/reset-password",
        "/verify-email","/student-activation",
      ],
    }],
    sitemap:absoluteUrl("/sitemap.xml"),
    host:siteUrl().origin,
  };
}
