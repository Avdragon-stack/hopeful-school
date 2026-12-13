export const SITE_NAME="Hopeful Generation Academy";
export const SITE_DESCRIPTION="Grades 9–12 education and secure online admissions for Hopeful Generation Academy in Addis Ababa, Ethiopia.";

export function siteUrl():URL{
  const configured=process.env.NEXT_PUBLIC_SITE_URL||process.env.APP_ORIGIN||process.env.FRONTEND_URL||"http://localhost:3000";
  try{
    const parsed=new URL(configured);
    if(!["http:","https:"].includes(parsed.protocol))throw new Error("unsupported protocol");
    return new URL(parsed.origin);
  }catch{
    return new URL("http://localhost:3000");
  }
}

export function absoluteUrl(path="/"):string{
  return new URL(path,siteUrl()).toString();
}
