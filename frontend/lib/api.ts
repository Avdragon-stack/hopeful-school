type ApiErrorBody={message?:string;detail?:string;details?:Record<string,unknown>};

async function responseError(response:Response):Promise<Error>{
  const body=await response.json().catch(()=>({})) as ApiErrorBody;
  const details=body.details?Object.entries(body.details).flatMap(([field,value])=>(Array.isArray(value)?value:[value]).map(item=>`${field.replaceAll("_"," ")}: ${String(item)}`)).join(" · "):"";
  return new Error(details||body.message||body.detail||"Request failed");
}

function handleUnauthorized(response:Response){
  if(response.status===401){
    window.location.assign("/login?expired=1");
    throw new Error("Session expired");
  }
}

export async function api<T>(path:string, init?:RequestInit):Promise<T> {
  const response = await fetch(`/api/backend/${path.replace(/^\//, "")}`, {
    ...init,
    headers: {"Content-Type":"application/json", ...(init?.headers || {})},
    cache: "no-store",
  });
  handleUnauthorized(response);
  if(!response.ok)throw await responseError(response);
  return response.json() as Promise<T>;
}

export async function apiDownload(path:string,fallbackFilename:string):Promise<string>{
  const response=await fetch(`/api/backend/${path.replace(/^\//,"")}`,{cache:"no-store"});
  handleUnauthorized(response);
  if(!response.ok)throw await responseError(response);
  const disposition=response.headers.get("content-disposition")||"";
  const encoded=/filename\*=UTF-8''([^;]+)/i.exec(disposition)?.[1];
  const quoted=/filename="([^"]+)"/i.exec(disposition)?.[1];
  const filename=(encoded?decodeURIComponent(encoded):quoted)||fallbackFilename;
  const blob=await response.blob();
  const url=URL.createObjectURL(blob);
  const link=document.createElement("a");
  link.href=url;link.download=filename;link.style.display="none";
  document.body.appendChild(link);link.click();link.remove();
  window.setTimeout(()=>URL.revokeObjectURL(url),0);
  return filename;
}
