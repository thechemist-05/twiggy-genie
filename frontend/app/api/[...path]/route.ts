/**
 * The browser talks only to this route. It keeps the sign-in token in an httpOnly cookie, which
 * page scripts cannot read, and adds it to each request to the backend. It holds no other logic.
 */
import { NextRequest, NextResponse } from "next/server";

const BACKEND = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";
const COOKIE = "twiggy_session";

export const dynamic = "force-dynamic";

function refuse(status: number, code: string, message: string) {
  return NextResponse.json({ error: { code, message, details: {} } }, { status });
}

/** A cookie is sent by the browser on its own, so changes must come from our own pages. */
function sameSite(request: NextRequest): boolean {
  const origin = request.headers.get("origin");
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  return origin !== null && URL.canParse(origin) && new URL(origin).host === host;
}

/** The entry added by the host's own proxy. Earlier entries can be written by the visitor. */
function visitor(request: NextRequest): string | undefined {
  const hops = request.headers.get("x-forwarded-for")?.split(",") ?? [];
  return hops.at(-Number(process.env.TRUSTED_PROXIES ?? 1))?.trim();
}

async function handle(request: NextRequest): Promise<Response> {
  const { pathname, search } = request.nextUrl;
  const headers = new Headers({ accept: request.headers.get("accept") ?? "*/*" });
  const type = request.headers.get("content-type");
  if (type) headers.set("content-type", type);
  const client = visitor(request);
  if (client && process.env.PROXY_SECRET) {
    headers.set("x-client-address", client); // for the backend's rate limits
    headers.set("x-proxy-secret", process.env.PROXY_SECRET);
  }

  const given = request.headers.get("authorization"); // API clients send their own token
  const cookie = request.cookies.get(COOKIE)?.value;
  if (given) {
    headers.set("authorization", given);
  } else {
    if (request.method !== "GET" && request.headers.has("cookie") && !sameSite(request)) {
      return refuse(403, "FORBIDDEN", "This request did not come from Twiggy Genie.");
    }
    if (cookie) headers.set("authorization", `Bearer ${cookie}`);
  }

  let reply: Response;
  try {
    reply = await fetch(`${BACKEND}${pathname}${search}`, {
      method: request.method,
      headers,
      body: request.method === "GET" ? undefined : await request.arrayBuffer(),
      cache: "no-store",
      redirect: "manual",
      signal: request.signal,
    });
  } catch {
    return refuse(502, "UNREACHABLE", "Twiggy is not reachable right now. Try again shortly.");
  }

  const signingIn = pathname === "/api/auth/login" || pathname === "/api/auth/register";
  if (signingIn && reply.ok) {
    const { token, expires_at } = (await reply.json()) as { token: string; expires_at: string };
    const response = NextResponse.json({ signed_in: true }, { status: reply.status });
    response.cookies.set(COOKIE, token, {
      httpOnly: true,
      sameSite: "lax",
      secure: process.env.NODE_ENV === "production" && process.env.INSECURE_COOKIES !== "true",
      path: "/",
      expires: new Date(expires_at),
    });
    return response;
  }

  const response = new NextResponse(reply.status === 204 ? null : reply.body, {
    status: reply.status,
  });
  for (const name of ["content-type", "x-request-id", "www-authenticate"]) {
    const value = reply.headers.get(name);
    if (value) response.headers.set(name, value);
  }
  response.headers.set("cache-control", "no-store, no-transform");
  if (pathname === "/api/auth/logout" || (reply.status === 401 && !given)) {
    response.cookies.delete(COOKIE);
  }
  return response;
}

export { handle as DELETE, handle as GET, handle as PATCH, handle as POST, handle as PUT };
