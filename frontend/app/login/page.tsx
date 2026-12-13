"use client";
import Link from "next/link";
import {FormEvent,useEffect,useState} from "react";
import {AlertCircle,CheckCircle2,Eye,EyeOff,Globe2,KeyRound,LockKeyhole,ShieldCheck,Sparkles} from "lucide-react";
import {Brand} from "@/components/Brand";
import {useI18n} from "@/lib/i18n";

export default function LoginPage() {
  const demo=process.env.NEXT_PUBLIC_DEMO_MODE==="true";
  const {t,language,setLanguage}=useI18n();
  const [expired,setExpired]=useState(false);
  const [email,setEmail]=useState(demo?"admin@demo.edumanage.et":""),[password,setPassword]=useState(demo?"ChangeMe!2026":""),[visible,setVisible]=useState(false),[loading,setLoading]=useState(false),[error,setError]=useState(""),[twoFactor,setTwoFactor]=useState(false),[code,setCode]=useState("");
  useEffect(()=>{const params=new URLSearchParams(window.location.search);setExpired(params.has("expired"));setTwoFactor(params.has("two_factor"));if(params.get("google")==="unavailable")setError(t("auth.googleUnavailable"));if(params.get("google")==="invalid"||params.get("google")==="failed")setError(t("auth.googleFailed"))},[t]);
  async function submit(event:FormEvent){event.preventDefault();setLoading(true);setError("");try{const response=await fetch(twoFactor?"/api/auth/two-factor":"/api/auth/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(twoFactor?{code}:{email,password})});const data=await response.json().catch(()=>({}));if(!response.ok){setError(data.message||t("auth.invalid"));return}if(data.requires_2fa){setTwoFactor(true);return}window.location.assign(data.user?.account_status==="active"?"/dashboard":"/onboarding")}catch{setError(t("auth.invalid"))}finally{setLoading(false)}}
  return <main className="grid min-h-screen bg-[#f5f8f6] dark:bg-[#0d1613] lg:grid-cols-[1.08fr_.92fr]">
    <section className="relative hidden overflow-hidden bg-forest-900 px-14 py-12 text-white lg:flex lg:flex-col xl:px-20">
      <div className="absolute inset-0 opacity-[.13]" style={{backgroundImage:"radial-gradient(circle at 1px 1px, white 1px, transparent 0)",backgroundSize:"32px 32px"}}/>
      <div className="absolute -left-36 bottom-[-220px] h-[520px] w-[520px] rounded-full border-[95px] border-gold-400/10"/><div className="absolute -right-28 top-24 h-80 w-80 rounded-full bg-forest-500/20 blur-3xl"/>
      <div className="relative"><Brand light/></div>
      <div className="relative my-auto max-w-xl pb-12">
        <div className="mb-7 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[.06] px-3 py-1.5 text-[11px] font-semibold text-white/70"><Sparkles size={13} className="text-gold-400"/>{t("auth.heroBadge")}</div>
        <h1 className="text-[48px] font-bold leading-[1.07] tracking-[-.045em] xl:text-[58px]">{t("auth.heroTitle")}<br/><span className="text-gold-400">{t("auth.heroAccent")}</span></h1>
        <p className="mt-6 max-w-lg text-[16px] leading-7 text-white/58">{t("auth.heroText")}</p>
        <div className="mt-10 grid grid-cols-2 gap-3">
          {[t("auth.featurePermissions"),t("auth.featureFayda"),t("auth.featurePayments"),t("auth.featureLanguages")].map(text=><div key={text} className="flex items-center gap-2.5 text-xs font-medium text-white/70"><CheckCircle2 size={15} className="shrink-0 text-gold-400"/>{text}</div>)}
        </div>
      </div>
      <div className="relative flex items-center gap-2 text-[10px] uppercase tracking-[.13em] text-white/35"><ShieldCheck size={14}/>{t("auth.enterprise")}</div>
    </section>
    <section className="relative flex min-h-screen items-center justify-center p-5 sm:p-10">
      <button onClick={()=>setLanguage(language==="en"?"am":"en")} className="absolute right-5 top-5 flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-bold text-slate-600 shadow-sm dark:border-white/10 dark:bg-white/5 dark:text-slate-200 sm:right-8 sm:top-8"><Globe2 size={15}/>{language==="en"?"አማ":"EN"}</button>
      <div className="w-full max-w-[420px] animate-rise">
        <div className="mb-9 lg:hidden"><Brand/></div>
        <div className="mb-8"><div className="mb-3 inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-forest-100 text-forest-800 dark:bg-forest-900 dark:text-forest-100"><LockKeyhole size={20}/></div><h2 className="text-[30px] font-bold tracking-[-.035em] text-slate-900 dark:text-white">{t("auth.welcome")}</h2><p className="mt-2 text-sm text-slate-500 dark:text-slate-400">{t("auth.subtitle")}</p></div>
        {(error||expired)&&<div role="alert" className="mb-5 flex gap-3 rounded-xl border border-red-100 bg-red-50 p-3.5 text-xs leading-5 text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-300"><AlertCircle className="mt-0.5 shrink-0" size={16}/>{error||t("auth.sessionExpired")}</div>}
        {demo&&<div className="mb-5 rounded-xl border border-gold-100 bg-gold-50 p-3.5 dark:border-gold-500/20 dark:bg-gold-500/10"><div className="text-xs font-bold text-gold-600">{t("auth.demo")}</div><p className="mt-1 text-[11px] leading-4 text-slate-500 dark:text-slate-400">{t("auth.demoHint")}</p></div>}
        {!twoFactor&&<><a href="/api/auth/google/start" className="btn-secondary mb-5 h-12 w-full"><span className="grid h-5 w-5 place-items-center rounded-full bg-white text-sm font-extrabold text-blue-600 shadow-sm">G</span>{t("auth.google")}</a><div className="mb-5 flex items-center gap-3 text-[10px] font-semibold uppercase tracking-wider text-slate-300"><span className="h-px flex-1 bg-slate-200 dark:bg-white/10"/>{t("auth.or")}<span className="h-px flex-1 bg-slate-200 dark:bg-white/10"/></div></>}
        <form onSubmit={submit} className="space-y-5">
          {twoFactor?<div className="rounded-2xl border border-forest-100 bg-forest-50 p-4 dark:border-forest-500/20 dark:bg-forest-500/10"><div className="flex items-center gap-2 text-sm font-bold text-forest-800 dark:text-forest-100"><KeyRound size={17}/>{t("auth.twoFactorTitle")}</div><p className="mt-1.5 text-xs leading-5 text-slate-500 dark:text-slate-300">{t("auth.twoFactorHelp")}</p><input required inputMode="numeric" pattern="[0-9]{6}" maxLength={6} autoFocus value={code} onChange={e=>setCode(e.target.value.replace(/\D/g,""))} className="input mt-4 !h-12 text-center font-mono text-xl tracking-[.5em]" aria-label={t("auth.twoFactorCode")}/></div>:<>
          <label className="block"><span className="mb-2 block text-xs font-semibold text-slate-700 dark:text-slate-200">{t("auth.email")}</span><input required type="email" autoComplete="username" value={email} onChange={e=>setEmail(e.target.value)} className="input !h-12" placeholder="name@school.edu.et"/></label>
          <label className="block"><div className="mb-2 flex justify-between"><span className="text-xs font-semibold text-slate-700 dark:text-slate-200">{t("auth.password")}</span><Link href="/forgot-password" className="text-[11px] font-semibold text-forest-600 hover:underline dark:text-forest-100">{t("auth.forgot")}</Link></div><div className="relative"><input required minLength={8} type={visible?"text":"password"} autoComplete="current-password" value={password} onChange={e=>setPassword(e.target.value)} className="input !h-12 !pr-12"/><button type="button" onClick={()=>setVisible(!visible)} className="absolute right-3.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600" aria-label={t("auth.showPassword")}>{visible?<EyeOff size={18}/>:<Eye size={18}/>}</button></div></label>
          <label className="flex items-center gap-2.5 text-xs text-slate-500"><input type="checkbox" className="h-4 w-4 rounded border-slate-300 accent-forest-700"/>{t("auth.remember")}</label></>}
          <button disabled={loading} className="btn-primary h-12 w-full">{loading?<><span className="h-4 w-4 animate-spin rounded-full border-2 border-white/30 border-t-white"/>{t("auth.signing")}</>:twoFactor?t("auth.verifyCode"):t("auth.signin")}</button>
          {twoFactor?<button type="button" onClick={()=>{setTwoFactor(false);setCode("");setError("")}} className="w-full text-xs font-semibold text-slate-400 hover:text-slate-600">{t("auth.backToSignIn")}</button>:<div className="text-center text-xs text-slate-500">{t("auth.noAccount")} <Link href="/signup" className="font-bold text-forest-700 hover:underline dark:text-forest-100">{t("auth.createAccount")}</Link></div>}
        </form>
        <div className="mt-7 flex items-center justify-center gap-2 text-center text-[11px] leading-5 text-slate-400"><ShieldCheck size={14}/>{t("auth.security")}</div>
      </div>
    </section>
  </main>;
}
