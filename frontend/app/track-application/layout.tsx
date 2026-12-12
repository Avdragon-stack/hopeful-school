import type {Metadata} from "next";

export const metadata:Metadata={
  title:"Track Your Application",
  description:"Securely check the status of a Hopeful Generation Academy admission application.",
  alternates:{canonical:"/track-application"},
  robots:{index:false,follow:false,nocache:true},
};

export default function TrackApplicationLayout({children}:{children:React.ReactNode}){return children}
