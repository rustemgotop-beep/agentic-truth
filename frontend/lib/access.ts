import { createHash, timingSafeEqual } from "node:crypto";

const digest = (s: string) => createHash("sha256").update(s).digest();
export function access(request: Request) {
  const { WORKSPACE_USER: user, WORKSPACE_PASSWORD: password } = process.env;
  const host = request.headers.get("host")?.toLowerCase();
  if (!user || !password) {
    if (
      !user &&
      !password &&
      process.env.NODE_ENV === "development" &&
      !process.env.VERCEL &&
      /^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/.test(host || "")
    )
      return;
    return Response.json(
      { detail: "Настройте доступ к рабочему пространству." },
      { status: 503 },
    );
  }
  const expected =
    "Basic " + Buffer.from(user + ":" + password).toString("base64");
  if (
    !timingSafeEqual(
      digest(request.headers.get("authorization") || ""),
      digest(expected),
    )
  ) {
    return new Response("Войдите в Agentic Truth.", {
      status: 401,
      headers: {
        "WWW-Authenticate": 'Basic realm="Agentic Truth", charset="UTF-8"',
        "Cache-Control": "no-store",
      },
    });
  }
}
