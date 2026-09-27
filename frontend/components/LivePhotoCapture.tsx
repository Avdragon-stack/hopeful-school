"use client";

import {useCallback,useEffect,useRef,useState} from "react";
import {AlertTriangle,Camera,CheckCircle2,Clock3,RefreshCw,ShieldCheck,VideoOff} from "lucide-react";
import {api} from "@/lib/api";
import {useI18n} from "@/lib/i18n";

type PhotoStatus="pending_review"|"approved"|"rejected"|"retake_required"|"revoked"|"expired";
type IdentityStatus={
  is_minor:boolean; guardian_consent_required:boolean; guardian_consent_valid:boolean;
  liveness_provider:{provider:string;available:boolean;production_ready:boolean;development_mode:boolean};
  photo:null|{id:string;status:PhotoStatus;captured_at:string;liveness:{result:string;production_grade:boolean}};
  digital_id:null|{card_number:string;status:string};
};
type CaptureSession={token:string;challenge:string[];expires_at:string;notice:string;liveness_provider:IdentityStatus["liveness_provider"]};

export function LivePhotoCapture(){
  const {t}=useI18n();
  const [identity,setIdentity]=useState<IdentityStatus|null>(null);
  const [session,setSession]=useState<CaptureSession|null>(null);
  const [loading,setLoading]=useState(true),[working,setWorking]=useState(false),[error,setError]=useState("");
  const videoRef=useRef<HTMLVideoElement>(null),streamRef=useRef<MediaStream|null>(null);
  const stopCamera=useCallback(()=>{streamRef.current?.getTracks().forEach(track=>track.stop());streamRef.current=null;if(videoRef.current)videoRef.current.srcObject=null},[]);
  const load=useCallback(async()=>{try{setIdentity(await api<IdentityStatus>("identity/status/"))}catch(e){setError(e instanceof Error?e.message:t("identity.loadError"))}finally{setLoading(false)}},[t]);
  useEffect(()=>{load();return stopCamera},[load,stopCamera]);
  async function start(){setError("");setWorking(true);try{
    if(!navigator.mediaDevices?.getUserMedia)throw new Error(t("identity.cameraUnsupported"));
    const next=await api<CaptureSession>("identity/capture-sessions/",{method:"POST",body:"{}"});
    const stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:"user",width:{ideal:1280},height:{ideal:1280}},audio:false});
    streamRef.current=stream;setSession(next);
    requestAnimationFrame(()=>{if(videoRef.current){videoRef.current.srcObject=stream;void videoRef.current.play()}});
  }catch(e){stopCamera();setError(e instanceof Error?e.message:t("identity.captureError"))}finally{setWorking(false)}}
  async function capture(){if(!session||!videoRef.current)return;setWorking(true);setError("");try{
    const video=videoRef.current;if(!video.videoWidth||!video.videoHeight)throw new Error(t("identity.cameraNotReady"));
    const size=Math.min(video.videoWidth,video.videoHeight,1280);const canvas=document.createElement("canvas");canvas.width=size;canvas.height=size;
    const context=canvas.getContext("2d");if(!context)throw new Error(t("identity.captureError"));
    const sx=(video.videoWidth-size)/2,sy=(video.videoHeight-size)/2;context.drawImage(video,sx,sy,size,size,0,0,size,size);
    const image=canvas.toDataURL("image/jpeg",.9);
    const photo=await api<IdentityStatus["photo"]>("identity/captures/submit/",{method:"POST",body:JSON.stringify({token:session.token,image,challenge_evidence:{completed:session.challenge}})});
    stopCamera();setSession(null);setIdentity(current=>current?{...current,photo}:current);
  }catch(e){setError(e instanceof Error?e.message:t("identity.captureError"))}finally{setWorking(false)}}
  if(loading)return <div className="grid h-64 place-items-center"><span className="h-7 w-7 animate-spin rounded-full border-2 border-forest-100 border-t-forest-700"/></div>;
  if(!identity)return <Notice icon={AlertTriangle} title={t("identity.unavailable")} text={error||t("identity.loadError")} danger/>;
  if(identity.guardian_consent_required&&!identity.guardian_consent_valid)return <Notice icon={ShieldCheck} title={t("identity.consentRequired")} text={t("identity.consentHelp")}/>;
  if(identity.photo?.status==="pending_review")return <Notice icon={Clock3} title={t("identity.reviewPending")} text={t("identity.reviewPendingHelp")}/>;
  if(identity.photo?.status==="approved")return <Notice icon={CheckCircle2} title={t("identity.approved")} text={t("identity.approvedHelp")}/>;
  const providerUnavailable=!identity.liveness_provider.available;
  return <div className="space-y-5">
    <div className="rounded-2xl border border-forest-100 bg-forest-50 p-4 dark:border-forest-500/20 dark:bg-forest-500/10">
      <div className="flex items-start gap-3"><ShieldCheck className="mt-0.5 shrink-0 text-forest-700" size={20}/><div><h2 className="text-sm font-bold">{t("identity.liveTitle")}</h2><p className="mt-1 text-xs leading-5 text-slate-500 dark:text-slate-300">{t("identity.liveHelp")}</p></div></div>
    </div>
    {identity.liveness_provider.development_mode&&<div role="alert" className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs leading-5 text-amber-800"><strong>{t("identity.devMode")}</strong> {t("identity.devModeHelp")}</div>}
    {providerUnavailable&&<div role="alert" className="flex gap-2 rounded-xl border border-red-100 bg-red-50 p-3 text-xs leading-5 text-red-700"><VideoOff size={17} className="shrink-0"/><span>{t("identity.providerUnavailable")}</span></div>}
    {error&&<div role="alert" className="flex gap-2 rounded-xl border border-red-100 bg-red-50 p-3 text-xs text-red-700"><AlertTriangle size={16}/>{error}</div>}
    {!session?<button type="button" onClick={start} disabled={working||providerUnavailable} className="btn-primary h-12 w-full disabled:cursor-not-allowed disabled:opacity-50"><Camera size={18}/>{working?t("common.loading"):identity.photo?t("identity.retake"):t("identity.start")}</button>:<div className="space-y-4">
      <div className="relative aspect-square overflow-hidden rounded-2xl bg-slate-950"><video ref={videoRef} playsInline muted className="h-full w-full scale-x-[-1] object-cover" aria-label={t("identity.cameraPreview")}/><div className="pointer-events-none absolute inset-[12%] rounded-[45%] border-2 border-dashed border-white/70"/></div>
      <div className="rounded-xl border border-gold-100 bg-gold-50 p-3 text-xs dark:border-gold-500/20 dark:bg-gold-500/10"><div className="font-bold text-gold-700">{t("identity.challenge")}</div><ol className="mt-2 list-inside list-decimal space-y-1 text-slate-600 dark:text-slate-200">{session.challenge.map(prompt=><li key={prompt}>{t(`identity.prompt_${prompt}`)}</li>)}</ol></div>
      <div className="grid gap-2 sm:grid-cols-2"><button type="button" onClick={()=>{stopCamera();setSession(null)}} className="btn-secondary h-11"><RefreshCw size={16}/>{t("identity.cancel")}</button><button type="button" onClick={capture} disabled={working} className="btn-primary h-11"><Camera size={16}/>{working?t("identity.submitting"):t("identity.capture")}</button></div>
    </div>}
    <p className="text-center text-[11px] leading-5 text-slate-400">{t("identity.noUpload")}</p>
  </div>;
}

function Notice({icon:Icon,title,text,danger=false}:{icon:typeof Clock3;title:string;text:string;danger?:boolean}){return <div className={`rounded-2xl border p-6 text-center ${danger?"border-red-100 bg-red-50":"border-forest-100 bg-forest-50 dark:border-forest-500/20 dark:bg-forest-500/10"}`}><div className={`mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-white shadow-sm dark:bg-white/10 ${danger?"text-red-500":"text-forest-700 dark:text-forest-100"}`}><Icon size={22}/></div><h2 className="mt-4 text-lg font-bold">{title}</h2><p className="mx-auto mt-2 max-w-md text-sm leading-6 text-slate-500 dark:text-slate-300">{text}</p></div>}
