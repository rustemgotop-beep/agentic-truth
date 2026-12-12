import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { allowed, forward } from "../lib/gateway";

const id = "a1234567-0000-4000-8000-012345678901";
const host = "notebook.test";
const origin = "https://" + host;
const basic = "Basic " + Buffer.from("reader:temporary").toString("base64");
const headers = { host, origin, authorization: basic };
const endpoint = origin + "/api/v1/";
const previous = { ...process.env };
test.afterEach(() => {
  process.env = { ...previous };
});
test.beforeEach(() => {
  process.env.WORKSPACE_USER = "reader";
  process.env.WORKSPACE_PASSWORD = "temporary";
  process.env.BACKEND_TOKEN = "internal-test-token";
  process.env.BACKEND_URL = "https://api.test";
});
test("Методы и пути совпадают с OpenAPI", () => {
  const spec = JSON.parse(readFileSync("../docs/openapi.json", "utf8"));
  for (const [key, methods] of Object.entries(spec.paths)) {
    const path = key
      .slice("/api/v1/".length)
      .replace(/\{[^}]+\}/, id)
      .split("/");
    for (const method of ["GET", "POST", "DELETE", "PUT", "PATCH"]) {
      assert.equal(
        allowed(method, path),
        Object.hasOwn(methods as object, method.toLowerCase()),
        method + " " + key,
      );
    }
  }
  for (const bad of [
    ["chats", ":id"],
    ["materials/search"],
    ["runs", "..", "events"],
    ["openapi.json"],
    ["health", ""],
    ["health?foo"],
    ["chats", "bad"],
    ["runs", id, "cancel"],
  ]) {
    assert.equal(allowed("GET", bad), false);
  }
});
test("Запрос без пароля и чужой origin не передаются в API", async (t) => {
  const mock = t.mock.method(globalThis, "fetch", async () => new Response());
  const path = ["health"],
    url = endpoint + "health";
  assert.equal(
    (await forward(new Request(url, { headers: { host } }), path)).status,
    401,
  );
  assert.equal(
    (
      await forward(
        new Request(url, {
          headers: { ...headers, origin: "https://other.test" },
        }),
        path,
      )
    ).status,
    403,
  );
  delete process.env.WORKSPACE_USER;
  assert.equal(
    (await forward(new Request(url, { headers }), path)).status,
    503,
  );
  assert.equal(mock.mock.callCount(), 0);
});
test("Прокси сохраняет поток SSE и курсор. Куки и пароль не уходят в API", async (t) => {
  const path = ["runs", id, "events"];
  const url = endpoint + path.join("/") + "?after=3";
  const stream = new TransformStream<Uint8Array>();
  const mock = t.mock.method(
    globalThis,
    "fetch",
    async (target: URL, options: RequestInit) => {
      assert.equal(String(target), url.replace(origin, "https://api.test"));
      const h = new Headers(options.headers);
      assert.equal(h.get("authorization"), "Bearer internal-test-token");
      assert.equal(h.get("last-event-id"), "3");
      for (const k of ["host", "origin", "cookie"])
        assert.equal(h.get(k), null);
      return new Response(stream.readable, {
        headers: {
          "content-type": "text/event-stream",
          "set-cookie": "private=1",
        },
      });
    },
  );
  const response = await forward(
    new Request(url, {
      headers: { ...headers, cookie: "test=1", "last-event-id": "3" },
    }),
    path,
  );
  assert.equal(response.headers.get("content-type"), "text/event-stream");
  assert.equal(response.headers.has("set-cookie"), false);
  assert.equal(response.body, stream.readable);
  assert.equal(mock.mock.callCount(), 1);
  await response.body?.cancel();
});
test("429 и detail передаются без повтора POST", async (t) => {
  const mock = t.mock.method(globalThis, "fetch", async () =>
    Response.json({ detail: "Очередь заполнена." }, { status: 429 }),
  );
  const request = new Request(endpoint + "runs", {
    headers: { ...headers, "content-type": "application/json" },
    method: "POST",
    body: JSON.stringify({ query: "Lean: 2+3*4=14" }),
  });
  const response = await forward(request, ["runs"]);
  assert.equal(response.status, 429);
  assert.deepEqual(await response.json(), { detail: "Очередь заполнена." });
  assert.equal(mock.mock.callCount(), 1);
});
test("PDF передаётся вместе с диапазоном и повторяющимися selected_ids", async (t) => {
  const body = new FormData();
  body.append(
    "file",
    new File(["%PDF-1"], "file.pdf", { type: "application/pdf" }),
  );
  for (const [key, value] of [
    ["first", "2"],
    ["last", "3"],
    ["selected_ids", "a"],
    ["selected_ids", "b"],
  ])
    body.append(key, value);
  t.mock.method(globalThis, "fetch", async (url: URL, options: RequestInit) => {
    const data = await new Request(url, options).formData();
    assert.deepEqual(data.getAll("selected_ids"), ["a", "b"]);
    assert.equal(data.get("first"), "2");
    assert.equal(data.get("last"), "3");
    assert.equal((data.get("file") as File).name, "file.pdf");
    return Response.json({ added: 2 });
  });
  const response = await forward(
    new Request(endpoint + "pdf/import", { headers, method: "POST", body }),
    ["pdf", "import"],
  );
  assert.deepEqual(await response.json(), { added: 2 });
});
test("Остановка без Content-Type проходит даже с пустым потоком", async (t) => {
  const mock = t.mock.method(globalThis, "fetch", async () =>
    Response.json({ status: "cancelled" }),
  );
  const path = ["runs", id, "cancel"];
  const request = new Request(endpoint + path.join("/"), {
    method: "POST",
    headers,
    body: new Uint8Array(),
  });
  const response = await forward(request, path);
  assert.equal(response.status, 200);
  assert.equal(mock.mock.callCount(), 1);
  assert.equal(mock.mock.calls[0].arguments[1]?.body, undefined);
});
