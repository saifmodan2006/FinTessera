export const runtime = "nodejs";

async function proxy(request: Request, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const base = process.env.FINTESSERA_API_URL ?? "http://127.0.0.1:8088";
  const target = new URL(path.map(encodeURIComponent).join("/"), base.replace(/\/?$/, "/"));
  target.search = new URL(request.url).search;
  const headers = new Headers();
  for (const name of ["authorization", "content-type"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }

  let body: ArrayBuffer | undefined;
  if (request.method === "POST") {
    const reader = request.body?.getReader();
    const chunks: Uint8Array[] = [];
    let size = 0;
    if (reader) {
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        size += value.byteLength;
        if (size > 131072) {
          await reader.cancel();
          return Response.json({ detail: "Upload exceeds 128 KiB" }, { status: 413 });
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

  // Redirects are disabled so workspace credentials stay with the configured API.
  try {
    const response = await fetch(target, { method: request.method, headers, body, redirect: "manual",
      cache: "no-store", signal: AbortSignal.timeout(10000) });
    if (response.status >= 300 && response.status < 400) {
      return Response.json({ detail: "Unexpected API redirect" }, { status: 502 });
    }
    return new Response(response.body, { status: response.status, headers: {
      "content-type": "application/json", "cache-control": "no-store", "x-content-type-options": "nosniff"
    } });
  } catch {
    return Response.json({ detail: "The accounting API is unavailable. Check that it is running." }, { status: 503 });
  }
}

export const GET = proxy;
export const POST = proxy;
