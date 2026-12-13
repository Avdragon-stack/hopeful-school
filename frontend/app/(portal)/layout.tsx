import type {Metadata} from "next";
import {PortalShell} from "@/components/PortalShell";

export const metadata:Metadata={
  title:"School Portal",
  robots:{index:false,follow:false,nocache:true},
};

export default function PortalLayout({children}:{children:React.ReactNode}){return <PortalShell>{children}</PortalShell>}
