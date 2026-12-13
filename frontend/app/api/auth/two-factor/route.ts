import {NextRequest,NextResponse} from "next/server";
import {cookiesAreSecure,hasSameOrigin,trustedClientAddress} from "@/lib/server-security";

const BACKEND_URL=process.env.BACKEND_URL||"http://127.0.0.1:8000";

export async function POST(request:NextRequest){
 if(!hasSameOrigin(request))return NextResponse.json({message:"Cross-origin verification rejected."},{status:403});
 const challenge=request.cookies.get("two_factor_challenge")?.value;
 if(!challenge)return NextResponse.json({message:"The sign-in challenge expired. Start again."},{status:400});
 try {
  const {code}=await request.json();
  const clientAddress=trustedClientAddress(request);
  const upstream=await fetch(`${BACKEND_URL}/api/v1/auth/two-factor/login/`,{
   method:"POST",headers:{"Content-Type":"application/json",...(clientAddress?{"X-Forwarded-For":clientAddress}:{})},
   body:JSON.stringify({challenge,code}),cache:"no-store",
  });
  const data=await upstream.json();
  if(!upstream.ok)return NextResponse.json(data,{status:upstream.status});
  const secure=cookiesAreSecure(request);
  const response=NextResponse.json({user:data.user});
  response.cookies.delete("two_factor_challenge");
  response.cookies.set("access_token",data.access,{httpOnly:true,secure,sameSite:"lax",path:"/",maxAge:15*60});
  response.cookies.set("refresh_token",data.refresh,{httpOnly:true,secure,sameSite:"strict",path:"/",maxAge:7*24*60*60});
  response.cookies.set("account_status",data.user.account_status,{httpOnly:true,secure,sameSite:"lax",path:"/",maxAge:7*24*60*60});
  return response;
 } catch {
  return NextResponse.json({message:"Authentication service is unavailable."},{status:503});
 }
}
