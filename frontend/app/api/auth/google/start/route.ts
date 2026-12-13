import {createHash,randomBytes} from "node:crypto";
import {NextRequest,NextResponse} from "next/server";
import {cookiesAreSecure,publicOrigin} from "@/lib/server-security";

function base64url(value:Buffer){return value.toString("base64url")}

export async function GET(request:NextRequest){
 const clientId=process.env.GOOGLE_CLIENT_ID;
 let origin:string;
 try { origin=publicOrigin(request); }
 catch { return NextResponse.json({message:"Application origin is not configured safely."},{status:503}); }
 if(!clientId)return NextResponse.redirect(new URL("/login?google=unavailable",origin));
 const state=base64url(randomBytes(32)),nonce=base64url(randomBytes(32)),verifier=base64url(randomBytes(64));
 const challenge=base64url(createHash("sha256").update(verifier).digest());
 const redirectUri=`${origin}/api/auth/google/callback`;
 const params=new URLSearchParams({client_id:clientId,redirect_uri:redirectUri,response_type:"code",scope:"openid email profile",state,nonce,code_challenge:challenge,code_challenge_method:"S256",prompt:"select_account"});
 const response=NextResponse.redirect(`https://accounts.google.com/o/oauth2/v2/auth?${params}`);
 const options={httpOnly:true,secure:cookiesAreSecure(request),sameSite:"lax" as const,path:"/api/auth/google/callback",maxAge:10*60};
 response.cookies.set("google_oauth_state",state,options);
 response.cookies.set("google_oauth_nonce",nonce,options);
 response.cookies.set("google_oauth_verifier",verifier,options);
 return response;
}
