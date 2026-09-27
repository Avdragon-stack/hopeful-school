import {cookies} from "next/headers";
import {redirect} from "next/navigation";
export default async function Home() {
  const jar = await cookies();
  if (!jar.get("access_token") && !jar.get("refresh_token")) redirect("/login");
  redirect(jar.get("account_status")?.value === "active" ? "/dashboard" : "/onboarding");
}
