import {cookies} from "next/headers";
import {NextRequest,NextResponse} from "next/server";
import {hasSameOrigin,trustedClientAddress} from "@/lib/server-security";

const BACKEND_URL=process.env.BACKEND_URL||"http://127.0.0.1:8000";

export async function POST(request:NextRequest) {
  if(!hasSameOrigin(request))return NextResponse.json({message:"Cross-origin sign-out rejected."},{status:403});
  const jar=await cookies();
  let access=jar.get("access_token")?.value;
  let refresh=jar.get("refresh_token")?.value;
  const clientAddress=trustedClientAddress(request);
  const headers=()=>({"Content-Type":"application/json",...(access?{Authorization:`Bearer ${access}`}:{}) ,...(clientAddress?{"X-Forwarded-For":clientAddress}:{})});
  if(refresh){
    try {
      let upstream=await fetch(`${BACKEND_URL}/api/v1/auth/logout/`,{method:"POST",headers:headers(),body:JSON.stringify({refresh}),cache:"no-store"});
      if(upstream.status===401){
        const rotated=await fetch(`${BACKEND_URL}/api/v1/auth/token/refresh/`,{method:"POST",headers:{"Content-Type":"application/json",...(clientAddress?{"X-Forwarded-For":clientAddress}:{})},body:JSON.stringify({refresh}),cache:"no-store"});
        if(rotated.ok){const tokens=await rotated.json();access=tokens.access;refresh=tokens.refresh;upstream=await fetch(`${BACKEND_URL}/api/v1/auth/logout/`,{method:"POST",headers:headers(),body:JSON.stringify({refresh}),cache:"no-store"})}
      }
    } catch { /* Local cookies are still cleared; server sessions expire or can be revoked with logout-all. */ }
  }
  const response=NextResponse.json({ok:true});
  for(const name of ["access_token","refresh_token","account_status","two_factor_challenge"])response.cookies.delete(name);
  return response;
}
