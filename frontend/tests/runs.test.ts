import test from "node:test";
import assert from "node:assert/strict";
import { watch } from "../lib/watch";
import { layout } from "../lib/graph";
import { display } from "../components/Stats";

class Stream extends EventTarget {
  static current: Stream;
  closed = false;
  onerror?: () => void;
  constructor(public url: string) {
    super();
    Stream.current = this;
  }
  close() {
    this.closed = true;
  }
  send(kind: string, id: number) {
    this.dispatchEvent(
      new MessageEvent(kind, {
        lastEventId: String(id),
        data: JSON.stringify({
          run_id: "one",
          node: "lean",
          agent: "Prover",
          iteration: 1,
        }),
      }),
    );
  }
}
for (const [kind, status] of [
  ["done", "completed"],
  ["cancelled", "cancelled"],
  ["failed", "failed"],
  ["network", "completed"],
]) {
  test("Обработка " + kind, { timeout: 2500 }, async (t) => {
    const old = Object.getOwnPropertyDescriptor(globalThis, "EventSource");
    Object.defineProperty(globalThis, "EventSource", {
      value: Stream,
      configurable: true,
    });
    t.after(() => {
      if (old) Object.defineProperty(globalThis, "EventSource", old);
      else Reflect.deleteProperty(globalThis, "EventSource");
    });
    const request = t.mock.method(globalThis, "fetch", async () =>
      Response.json({ id: "one", status }),
    );
    const steps: string[] = [];
    const finished = Promise.withResolvers<string>();
    const close = watch("one", {
      started() {},
      step: (s) => steps.push(s.node),
      notice() {},
      finish: (r) => finished.resolve(r.status),
    });
    t.after(close);
    const stream = Stream.current;
    assert.equal(stream.url, "/api/v1/runs/one/events");
    stream.send("started", 1);
    stream.send("step", 2);
    stream.send("step", 2);
    if (kind === "network") stream.onerror?.();
    else stream.send(kind, 3);
    assert.equal(stream.closed, true);
    assert.equal(await finished.promise, status);
    assert.deepEqual(steps, ["lean"]);
    assert.equal(request.mock.callCount(), 1);
    assert.equal(request.mock.calls[0].arguments[0], "/api/v1/runs/one");
  });
}
test("Граф сохраняет узлы даже при цикле", () => {
  const nodes = ["A", "B", "C"].map((id) => ({ id, label: id, type: "step" }));
  const edges = [
    { from: "B", to: "A", relation: "requires" },
    { from: "A", to: "B", relation: "requires" },
  ];
  const result = layout({ nodes, edges, metadata: {} });
  assert.equal(result.length, 3);
  assert.equal(new Set(result.map((n) => JSON.stringify(n.position))).size, 3);
});
test("Отсутствующее измерение и измеренный ноль различаются", () => {
  assert.equal(display(null), "нет данных");
  assert.equal(display(0), "0");
});
