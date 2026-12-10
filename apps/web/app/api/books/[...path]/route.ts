import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const base = process.env.FINTESSERA_API_URL ?? "http://127.0.0.1:8088";
  const route = path.join("/");
  const oidcStart = route === "auth/oidc/start";
  const oidcCallback = route === "auth/oidc/callback";
  if (route === "auth/oidc/complete") return NextResponse.json({detail:"Route unavailable."}, {status:404});
  const upstream = oidcCallback ? "auth/oidc/complete" : path.map(encodeURIComponent).join("/");
  const target = new URL(upstream, base.replace(/\/?$/, "/"));
  target.search = new URL(request.url).search;
  const headers = new Headers();
  for (const name of ["authorization", "content-type", "x-fintessera-company"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }

  const login = route === "auth/login";
  const invite = route === "auth/accept-invitation";
  const logout = route === "auth/logout";
  const cookie = "fintessera_session";
  const session = request.cookies.get(cookie)?.value;
  const cookiesUsed = !headers.has("authorization") && !!session;
  const origin = process.env.FINTESSERA_WEB_ORIGIN ?? new URL(request.url).origin;
  if ((login || invite || oidcStart || logout || cookiesUsed) && request.method !== "GET" &&
      request.headers.get("origin") !== origin) {
    return NextResponse.json({ detail: "Request origin could not be verified." }, { status: 403 });
  }
  if (cookiesUsed && !login) {
    headers.set("authorization", "Bearer " + session);
  }
  const sessionCookie = { httpOnly: true, sameSite: "strict" as const, path: "/api/books",
    secure: origin.startsWith("https://") || process.env.FINTESSERA_SECURE_COOKIES === "1" };
  const oidcCookie = { httpOnly: true, sameSite: "lax" as const, secure: true, path: "/api/books/auth/oidc/callback" };
  const browserCookie = "fintessera_oidc";
  function callbackResponse(access?: {token: string; expires: number}) {
    const result = NextResponse.redirect(new URL(access ? "/workspace" : "/workspace?oidc=failed", origin), 303);
    result.headers.set("cache-control", "no-store");
    result.headers.set("referrer-policy", "no-referrer");
    result.cookies.set(browserCookie, "", { ...oidcCookie, maxAge: 0 });
    if (access) result.cookies.set(cookie, access.token, { ...sessionCookie, expires: new Date(access.expires * 1000) });
    return result;
  }

  const intake = ["documents/reviews", "documents/invoice-workbook", "invoices/reconcile-statement-workbook"].includes(route);
  const limit = intake ? 2 * 1024 * 1024 : 131072;
  let body: ArrayBuffer | undefined;
  let method = request.method;
  if (request.method === "POST" || request.method === "PUT") {
    const reader = request.body?.getReader();
    const chunks: Uint8Array[] = [];
    let size = 0;
    if (reader) {
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        size += value.byteLength;
        if (size > limit) {
          await reader.cancel();
          return Response.json({ detail: "Upload exceeds the allowed file size" }, { status: 413 });
        }
        chunks.push(value);
      }
    }
    const bytes = new Uint8Array(size);
    let offset = 0;
    for (const chunk of chunks) {
      bytes.set(chunk, offset);
      offset += chunk.byteLength;
    }
    body = bytes.buffer;
    headers.set("content-length", String(size));
  }
  if (oidcCallback) {
    if (request.method !== "GET" || !origin.startsWith("https://")) return callbackResponse();
    const params = target.searchParams;
    const browserKey = request.cookies.get(browserCookie)?.value;
    if (!browserKey || params.has("error") || params.getAll("code").length !== 1
        || params.getAll("state").length !== 1 || params.getAll("iss").length > 1) return callbackResponse();
    const payload = JSON.stringify({ state: params.get("state"), code: params.get("code"),
      browser_key: browserKey, issuer: params.get("iss") });
    body = new TextEncoder().encode(payload).buffer;
    target.search = "";
    method = "POST";
    headers.delete("authorization");
    headers.set("content-type", "application/json");
    headers.set("content-length", String(body.byteLength));
  }
  if (oidcStart && !origin.startsWith("https://")) {
    return NextResponse.json({detail:"Identity provider sign-in requires an HTTPS workspace."}, {status:403});
  }

  // Redirects are disabled so workspace credentials stay with the configured API.
  try {
    const response = await fetch(target, { method, headers, body, redirect: "manual",
      cache: "no-store", signal: AbortSignal.timeout(route === "assistant/runs" && request.method === "POST"
        ? 65000 : intake ? 22000 : 10000) });
    if (oidcStart && response.ok) {
      const start = await response.json() as { authorization_url: string; browser_key: string };
      if (typeof start.authorization_url !== "string" || !/^https:\/\//.test(start.authorization_url)
          || !/^[A-Za-z0-9_-]{43}$/.test(start.browser_key)) {
        return NextResponse.json({detail:"Invalid identity provider response."}, {status:502});
      }
      const result = NextResponse.json({ authorization_url: start.authorization_url }, { headers: {"cache-control": "no-store"} });
      result.cookies.set(browserCookie, start.browser_key, { ...oidcCookie, maxAge: 300 });
      return result;
    }
    if (oidcCallback && !response.ok) return callbackResponse();
    if ((login || oidcCallback) && response.ok) {
      const access = await response.json() as { token: string; expires: number };
      if (!access.token || !Number.isSafeInteger(access.expires)) {
        if (oidcCallback) return callbackResponse();
        return NextResponse.json({detail:"Invalid session response."}, {status:502});
      }
      if (oidcCallback) return callbackResponse(access);
      const result = NextResponse.json({ signed_in: true }, { headers: { "cache-control": "no-store" } });
      result.cookies.set(cookie, access.token, { ...sessionCookie, expires: new Date(access.expires * 1000) });
      return result;
    }
    if (logout && (response.ok || response.status === 401)) {
      const result = NextResponse.json({ signed_out: true }, { headers: { "cache-control": "no-store" } });
      result.cookies.set(cookie, "", { ...sessionCookie, maxAge: 0 });
      return result;
    }
    if (response.status >= 300 && response.status < 400) {
      return Response.json({ detail: "Unexpected API redirect" }, { status: 502 });
    }
    const csv = response.ok && response.headers.get("content-type")?.startsWith("text/csv") &&
      /^reports\/(aging|journals|exceptions)\.csv$/.test(route);
    const responseHeaders = new Headers({
      "content-type": csv ? "text/csv; charset=utf-8" : "application/json",
      "cache-control": "no-store", "x-content-type-options": "nosniff",
    });
    if (csv) responseHeaders.set("Content-Disposition", response.headers.get("Content-Disposition") ?? "attachment");
    return new Response(response.body, { status: response.status, headers: responseHeaders });
  } catch {
    if (oidcCallback) return callbackResponse();
    return Response.json({ detail: "The accounting API is unavailable. Check that it is running." }, { status: 503 });
  }
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
