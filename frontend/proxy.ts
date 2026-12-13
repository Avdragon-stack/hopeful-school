import {NextRequest, NextResponse} from "next/server";

export function proxy(request:NextRequest) {
  const loggedIn=Boolean(request.cookies.get("access_token")||request.cookies.get("refresh_token"));
  const accountStatus=request.cookies.get("account_status")?.value;
  const path=request.nextUrl.pathname;
  if(!loggedIn){
    if(path==="/login")return NextResponse.next();
    return NextResponse.redirect(new URL("/login",request.url));
  }
  if(path==="/login")return NextResponse.redirect(new URL(accountStatus==="active"?"/dashboard":"/onboarding",request.url));
  if(path==="/onboarding"&&accountStatus==="active")return NextResponse.redirect(new URL("/dashboard",request.url));
  if(path!=="/onboarding"&&accountStatus&&accountStatus!=="active")return NextResponse.redirect(new URL("/onboarding",request.url));
  return NextResponse.next();
}
export const config={matcher:["/dashboard/:path*","/students/:path*","/attendance/:path*","/finance/:path*","/admissions/:path*","/approvals/:path*","/photo-reviews/:path*","/digital-id/:path*","/guardian-consent/:path*","/gate/:path*","/staff/:path*","/academics/:path*","/timetable/:path*","/exams/:path*","/assignments/:path*","/communication/:path*","/library/:path*","/transport/:path*","/inventory/:path*","/reports/:path*","/settings/:path*","/control-center/:path*","/api-reference/:path*","/onboarding","/login"]};
