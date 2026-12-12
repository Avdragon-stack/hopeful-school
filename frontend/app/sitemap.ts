import type {MetadataRoute} from "next";
import {absoluteUrl} from "@/lib/site";

export const dynamic="force-dynamic";

export default function sitemap():MetadataRoute.Sitemap{
  return [{
    url:absoluteUrl("/apply"),
    changeFrequency:"weekly",
    priority:1,
  }];
}
