import {cookies} from "next/headers";
import {NextRequest, NextResponse} from "next/server";
import {cookiesAreSecure,hasSameOrigin,trustedClientAddress} from "@/lib/server-security";

const BACKEND_URL = process.env.BACKEND_URL || "http://127.0.0.1:8000";
const SAFE_SEGMENT=/^[A-Za-z0-9._~-]+$/;

async function forward(request:NextRequest, context:{params:Promise<{path:string[]}>}) {
  if (!["GET", "HEAD", "OPTIONS"].includes(request.method) && !hasSameOrigin(request)) {
    return NextResponse.json({message:"Cross-origin state change rejected."},{status:403});
  }
  const {path} = await context.params;
  if (!path.length || path.some(segment=>!SAFE_SEGMENT.test(segment))) {
    return NextResponse.json({message:"Invalid API path."},{status:400});
  }
  const jar = await cookies();
  let access = jar.get("access_token")?.value;
  const refresh = jar.get("refresh_token")?.value;
  const target = `${BACKEND_URL}/api/v1/${path.join("/")}/${request.nextUrl.search}`;
  const body = ["GET", "HEAD"].includes(request.method) ? undefined : await request.arrayBuffer();
  const clientAddress=trustedClientAddress(request);
  const call = (token?:string) => fetch(target, {
    method:request.method, body,
    headers:{
      "Content-Type":request.headers.get("content-type") || "application/json",
      ...(token?{Authorization:`Bearer ${token}`}:{}) ,
      ...(clientAddress?{"X-Forwarded-For":clientAddress}:{}),
      ...(request.headers.get("x-request-id")?{"X-Request-ID":request.headers.get("x-request-id")!}:{}),
    },
    cache:"no-store",
  });
  let upstream = await call(access);
  let rotatedRefresh:string|undefined;
  let refreshFailed=false;
  if (upstream.status === 401 && refresh) {
    const refreshed = await fetch(`${BACKEND_URL}/api/v1/auth/token/refresh/`, {
      method:"POST", headers:{"Content-Type":"application/json",...(clientAddress?{"X-Forwarded-For":clientAddress}:{})},
      body:JSON.stringify({refresh}), cache:"no-store",
    });
    if (refreshed.ok) {
      const tokens = await refreshed.json(); access = tokens.access; rotatedRefresh = tokens.refresh;
      upstream = await call(access);
    } else refreshFailed=true;
  }
  const payload = await upstream.arrayBuffer();
  const responseHeaders = new Headers({
    "Content-Type":upstream.headers.get("content-type") || "application/json",
    "Cache-Control":upstream.headers.get("cache-control") || "no-store",
    "X-Content-Type-Options":upstream.headers.get("x-content-type-options") || "nosniff",
  });
  for(const name of ["content-disposition","x-request-id"]){const value=upstream.headers.get(name);if(value)responseHeaders.set(name,value)}
  const response = new NextResponse(payload, {status:upstream.status, headers:responseHeaders});
  const secure = cookiesAreSecure(request);
  if (access && access !== jar.get("access_token")?.value) response.cookies.set("access_token", access, {httpOnly:true, secure, sameSite:"lax", path:"/", maxAge:15*60});
  if (rotatedRefresh) response.cookies.set("refresh_token", rotatedRefresh, {httpOnly:true, secure, sameSite:"strict", path:"/", maxAge:7*24*60*60});
  if(refreshFailed){response.cookies.delete("access_token");response.cookies.delete("refresh_token");response.cookies.delete("account_status")}
  if (upstream.ok && path.join("/") === "auth/me") {
    try {
      const profile=JSON.parse(new TextDecoder().decode(payload));
      if(profile.account_status)response.cookies.set("account_status",profile.account_status,{httpOnly:true,secure,sameSite:"lax",path:"/",maxAge:7*24*60*60});
    } catch {}
  }
  return response;
}
export const GET=forward; export const POST=forward; export const PUT=forward; export const PATCH=forward; export const DELETE=forward;
