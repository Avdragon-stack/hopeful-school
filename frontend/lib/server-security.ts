import "server-only";
import {isIP} from "node:net";
import type { NextRequest } from "next/server";

export function cookiesAreSecure(request: NextRequest): boolean {
  return process.env.NODE_ENV === "production" ||
    request.headers.get("x-forwarded-proto") === "https" ||
    request.nextUrl.protocol === "https:";
}

export function publicOrigin(request: NextRequest): string {
  const configured = process.env.APP_ORIGIN?.replace(/\/$/, "");
  if (configured) {
    const parsed = new URL(configured);
    if (!(["http:", "https:"].includes(parsed.protocol)) || parsed.username || parsed.password || parsed.pathname !== "/" || parsed.search || parsed.hash) {
      throw new Error("APP_ORIGIN must be an HTTP(S) origin without credentials or a path.");
    }
    if (process.env.NODE_ENV === "production" && parsed.protocol !== "https:") {
      throw new Error("Production APP_ORIGIN must use HTTPS.");
    }
    return parsed.origin;
  }
  if (process.env.NODE_ENV === "production") {
    throw new Error("APP_ORIGIN is required in production.");
  }
  return request.nextUrl.origin;
}

export function hasSameOrigin(request: NextRequest): boolean {
  const origin = request.headers.get("origin");
  if (!origin) return true;
  try {
    return new URL(origin).origin === publicOrigin(request);
  } catch {
    return false;
  }
}

export function trustedClientAddress(request: NextRequest): string | undefined {
  if (process.env.TRUST_PROXY_HEADERS !== "true") return undefined;
  const chain = request.headers.get("x-forwarded-for")?.split(",").map(value => value.trim()).filter(Boolean) || [];
  const candidate = chain.at(-1);
  return candidate && isIP(candidate) ? candidate : undefined;
}
