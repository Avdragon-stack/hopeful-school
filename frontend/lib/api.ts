export async function api<T>(path:string, init?:RequestInit):Promise<T> {
  const response = await fetch(`/api/backend/${path.replace(/^\//, "")}`, {
    ...init,
    headers: {"Content-Type":"application/json", ...(init?.headers || {})},
    cache: "no-store",
  });
  if (response.status === 401) {
    window.location.assign("/login?expired=1");
    throw new Error("Session expired");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as {message?:string;detail?:string;details?:Record<string,unknown>};
    const details=body.details?Object.entries(body.details).flatMap(([field,value])=>(Array.isArray(value)?value:[value]).map(item=>`${field.replaceAll("_"," ")}: ${String(item)}`)).join(" · "):"";
    throw new Error(details || body.message || body.detail || "Request failed");
  }
  return response.json() as Promise<T>;
}
