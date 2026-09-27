import {NextRequest,NextResponse} from "next/server";
import {cookiesAreSecure,publicOrigin,trustedClientAddress} from "@/lib/server-security";

const BACKEND_URL=process.env.BACKEND_URL||"http://127.0.0.1:8000";
function clearOAuth(response:NextResponse){for(const name of ["google_oauth_state","google_oauth_nonce","google_oauth_verifier"])response.cookies.delete(name)}

export async function GET(request:NextRequest){
 let origin:string;
 try { origin=publicOrigin(request); }
 catch { return NextResponse.json({message:"Application origin is not configured safely."},{status:503}); }
 const code=request.nextUrl.searchParams.get("code"),state=request.nextUrl.searchParams.get("state");
 const expectedState=request.cookies.get("google_oauth_state")?.value,nonce=request.cookies.get("google_oauth_nonce")?.value,verifier=request.cookies.get("google_oauth_verifier")?.value;
 if(!code||!state||!expectedState||state!==expectedState||!nonce||!verifier){const response=NextResponse.redirect(new URL("/login?google=invalid",origin));clearOAuth(response);return response}
 const redirectUri=`${origin}/api/auth/google/callback`;
 const clientAddress=trustedClientAddress(request);
 try {
  const upstream=await fetch(`${BACKEND_URL}/api/v1/auth/google/complete/`,{
   method:"POST",headers:{"Content-Type":"application/json",...(clientAddress?{"X-Forwarded-For":clientAddress}:{})},
   body:JSON.stringify({code,code_verifier:verifier,redirect_uri:redirectUri,nonce}),cache:"no-store",
  });
  const data=await upstream.json().catch(()=>({}));
  if(!upstream.ok){const response=NextResponse.redirect(new URL("/login?google=failed",origin));clearOAuth(response);return response}
  const secure=cookiesAreSecure(request);
  if(data.requires_2fa){const response=NextResponse.redirect(new URL("/login?two_factor=1",origin));response.cookies.set("two_factor_challenge",data.challenge,{httpOnly:true,secure,sameSite:"strict",path:"/api/auth/two-factor",maxAge:5*60});clearOAuth(response);return response}
  const destination=data.user.account_status==="active"?"/dashboard":"/onboarding";
  const response=NextResponse.redirect(new URL(destination,origin));
  response.cookies.set("access_token",data.access,{httpOnly:true,secure,sameSite:"lax",path:"/",maxAge:15*60});
  response.cookies.set("refresh_token",data.refresh,{httpOnly:true,secure,sameSite:"strict",path:"/",maxAge:7*24*60*60});
  response.cookies.set("account_status",data.user.account_status,{httpOnly:true,secure,sameSite:"lax",path:"/",maxAge:7*24*60*60});
  clearOAuth(response);return response;
 } catch {
  const response=NextResponse.redirect(new URL("/login?google=failed",origin));clearOAuth(response);return response;
 }
}
