import type {Metadata} from "next";
import {absoluteUrl,SITE_NAME} from "@/lib/site";

const title="Grades 9–12 Admissions";
const description="Apply securely to Hopeful Generation Academy in Addis Ababa for Grades 9–12, including General, Natural Science and Social Science streams.";

export const metadata:Metadata={
  title,
  description,
  alternates:{canonical:"/apply"},
  robots:{index:true,follow:true},
  openGraph:{title:`${title} | ${SITE_NAME}`,description,url:"/apply",type:"website",images:[{url:"/opengraph-image",width:1200,height:630,alt:`${SITE_NAME} admissions`}]},
  twitter:{card:"summary_large_image",title:`${title} | ${SITE_NAME}`,description,images:["/opengraph-image"]},
};

const structuredData={
  "@context":"https://schema.org",
  "@graph":[
    {
      "@type":"EducationalOrganization",
      "@id":`${absoluteUrl("/apply")}#school`,
      name:SITE_NAME,
      url:absoluteUrl("/apply"),
      logo:absoluteUrl("/branding/hga-crest-512.png"),
      description,
      address:{"@type":"PostalAddress",addressLocality:"Addis Ababa",addressCountry:"ET"},
      areaServed:{"@type":"Country",name:"Ethiopia"},
    },
    {
      "@type":"WebPage",
      "@id":absoluteUrl("/apply"),
      url:absoluteUrl("/apply"),
      name:`${title} | ${SITE_NAME}`,
      description,
      isPartOf:{"@type":"WebSite","@id":`${absoluteUrl("/")}#website`,name:SITE_NAME,url:absoluteUrl("/")},
      about:{"@id":`${absoluteUrl("/apply")}#school`},
      inLanguage:["en","am"],
    },
  ],
};

export default function ApplyLayout({children}:{children:React.ReactNode}){
  return <><script type="application/ld+json" dangerouslySetInnerHTML={{__html:JSON.stringify(structuredData).replaceAll("<","\\u003c")}}/>{children}</>;
}
