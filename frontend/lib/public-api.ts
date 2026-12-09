type ApiErrorBody = {message?:string;detail?:string;details?:Record<string, unknown>};

function detailText(details:Record<string, unknown>|undefined):string {
  if (!details) return "";
  return Object.entries(details).flatMap(([field,value]) => {
    const values=Array.isArray(value)?value:[value];
    return values.map(item=>`${field.replaceAll("_"," ")}: ${String(item)}`);
  }).join(" · ");
}

export async function publicApi<T>(path:string, init?:RequestInit):Promise<T> {
  const response=await fetch(`/api/backend/${path.replace(/^\//,"")}`,{...init,cache:"no-store"});
  if(!response.ok){
    const body=await response.json().catch(()=>({})) as ApiErrorBody;
    throw new Error(detailText(body.details)||body.message||body.detail||"The request could not be completed.");
  }
  return response.json() as Promise<T>;
}
