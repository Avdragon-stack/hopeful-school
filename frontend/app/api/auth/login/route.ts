import {NextRequest, NextResponse} from "next/server";
import {cookiesAreSecure, hasSameOrigin, trustedClientAddress} from "@/lib/server-security";

const BACKEND_URL = process.env.BACKEND_URL || "http://127.0.0.1:8000";

export async function POST(request:NextRequest) {
  if (!hasSameOrigin(request)) return NextResponse.json({message:"Cross-origin sign-in rejected."},{status:403});
  try {
    const body = await request.json();
    const clientAddress = trustedClientAddress(request);
    const upstream = await fetch(`${BACKEND_URL}/api/v1/auth/token/`, {
      method:"POST", headers:{"Content-Type":"application/json", ...(clientAddress?{"X-Forwarded-For":clientAddress}:{})},
      body:JSON.stringify(body), cache:"no-store",
    });
    const data = await upstream.json();
    if (!upstream.ok) return NextResponse.json(data, {status:upstream.status});
    const secure = cookiesAreSecure(request);
    if (data.requires_2fa) {
      const pending = NextResponse.json({requires_2fa:true,user:data.user});
      pending.cookies.set("two_factor_challenge", data.challenge, {httpOnly:true, secure, sameSite:"strict", path:"/api/auth/two-factor", maxAge:5*60});
      return pending;
    }
    const response = NextResponse.json({user:data.user});
    response.cookies.set("access_token", data.access, {httpOnly:true, secure, sameSite:"lax", path:"/", maxAge:15*60});
    response.cookies.set("refresh_token", data.refresh, {httpOnly:true, secure, sameSite:"strict", path:"/", maxAge:7*24*60*60});
    response.cookies.set("account_status", data.user.account_status, {httpOnly:true, secure, sameSite:"lax", path:"/", maxAge:7*24*60*60});
    return response;
  } catch {
    return NextResponse.json({message:"Authentication service is unavailable."}, {status:503});
  }
}
