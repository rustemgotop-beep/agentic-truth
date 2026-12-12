import { access } from "./access";
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;
const paths: Record<string, string[]> = {
  GET: [
    "health",
    "chats",
    "chats/:id",
    "runs/:id",
    "runs/:id/events",
    "materials",
    "materials/categories",
    "materials/search",
    "metrics",
    "reports",
  ],
  POST: ["runs", "runs/:id/cancel", "materials", "pdf/preview", "pdf/import"],
  PATCH: ["chats/:id"],
  DELETE: ["chats/:id"],
};
export function allowed(method: string, path: string[]) {
  if (
    !Object.hasOwn(paths, method) ||
    path.some((p) => !p || p.includes("/") || p.includes(":"))
  )
    return false;
  return paths[method].includes(
    path.map((p) => (uuid.test(p) ? ":id" : p)).join("/"),
  );
}
const fail = (status: number, detail: string) =>
  Response.json({ detail }, { status });
export async function forward(req: Request, path: string[]) {
  const denied = access(req);
  if (denied) return denied;
  if (!allowed(req.method, path)) return fail(404, "Неизвестный маршрут.");
  const origin = req.headers.get("origin");
  if (
    req.headers.get("sec-fetch-site") === "cross-site" ||
    (origin &&
      !["https://", "http://"].some(
        (s) => origin === s + req.headers.get("host"),
      ))
  )
    return fail(403, "Другой источник запроса.");
  const headers = new Headers();
  const last = req.headers.get("last-event-id");
  if (last) headers.set("Last-Event-ID", last);
  const token = process.env.BACKEND_TOKEN;
  if (token) headers.set("Authorization", "Bearer " + token);
  let body: ArrayBuffer | undefined;
  // Next can supply an empty stream for a bodyless POST /cancel.
  const acceptsBody =
    path.at(-1) !== "cancel" &&
    (req.method === "POST" || req.method === "PATCH");
  if (req.body && acceptsBody) {
    const content = req.headers.get("content-type") || "";
    if (
      !(
        path[0] === "pdf"
          ? /^multipart\/form-data\s*;/i
          : /^application\/json(?:\s*;|$)/i
      ).test(content)
    )
      return fail(415, "Неверный формат данных.");
    headers.set("Content-Type", content);
    const max =
      path[0] === "pdf"
        ? process.env.VERCEL
          ? 4_400_000
          : 21 * 1024 ** 2
        : 512 * 1024;
    if (Number(req.headers.get("content-length")) > max)
      return fail(413, "Слишком большой файл или запрос.");
    const reader = req.body.getReader();
    const chunks: Uint8Array[] = [];
    let size = 0;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      size += value.length;
      if (size > max) {
        void reader.cancel();
        return fail(413, "Слишком большой файл или запрос.");
      }
      chunks.push(value);
    }
    const data = new Uint8Array(size);
    let i = 0;
    for (const chunk of chunks) {
      data.set(chunk, i);
      i += chunk.length;
    }
    body = data.buffer;
  }
  try {
    const target = new URL(process.env.BACKEND_URL || "http://127.0.0.1:8000");
    if (
      !["localhost", "127.0.0.1", "[::1]"].includes(target.hostname) &&
      (!token || target.protocol !== "https:")
    )
      return fail(503, "Проверьте HTTPS и ключ внешнего API.");
    target.pathname = "/api/v1/" + path.join("/");
    target.search = new URL(req.url).search;
    const response = await fetch(target, {
      method: req.method,
      body,
      headers,
      cache: "no-store",
      redirect: "error",
      signal: req.signal,
    });
    const out = new Headers({
      "Cache-Control": "private, no-store, no-transform",
      "X-Accel-Buffering": "no",
      "X-Content-Type-Options": "nosniff",
    });
    for (const key of ["content-type", "last-event-id", "retry-after"]) {
      const v = response.headers.get(key);
      if (v) out.set(key, v);
    }
    return new Response(response.body, {
      status: response.status,
      headers: out,
    });
  } catch {
    return fail(502, "Нет соединения с FastAPI. Проверьте, запущен ли сервер.");
  }
}
