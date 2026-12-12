import type { Run, Round } from "./schema";
import { api, ApiError, base, errorText } from "./api";
export type Step = Partial<
  Pick<
    Round,
    | "verdict"
    | "route"
    | "repair_ids"
    | "decision_reason"
    | "decision_code"
    | "round_limit"
  >
> & {
  run_id: string;
  iteration: number;
  node: string;
  agent: string;
};
export const active = (run: Run) =>
  run.status === "running" || run.status === "queued";
type Callbacks = {
  started: () => void;
  step: (s: Step) => void;
  finish: (r: Run) => void;
  notice: (msg: string) => void;
};

export function watch(id: string, cb: Callbacks) {
  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout>,
    stream: EventSource | undefined,
    polling = false,
    cursor = 0;
  const url = "runs/" + id;
  const fallback = "Поток событий недоступен. Проверяем состояние на сервере.";
  async function poll() {
    if (controller.signal.aborted) return;
    try {
      const run = await api<Run>(url, "GET", undefined, controller.signal);
      if (controller.signal.aborted) return;
      if (!active(run)) {
        cb.notice("");
        cb.finish(run);
        return;
      }
      if (run.status === "running") cb.started();
      cb.notice(fallback);
    } catch (e) {
      if (controller.signal.aborted) return;
      cb.notice(errorText(e));
      if (e instanceof ApiError && [401, 403, 404].includes(e.status)) return;
    }
    timer = setTimeout(poll, 2300);
  }
  function read(failed = false) {
    if (polling || controller.signal.aborted) return;
    polling = true;
    stream?.close();
    if (failed) cb.notice(fallback);
    void poll();
  }
  try {
    stream = new EventSource(base + url + "/events");
    stream.onerror = () => read(true);
    for (const kind of ["started", "step", "done", "failed", "cancelled"]) {
      stream.addEventListener(kind, (event) => {
        if (polling || controller.signal.aborted) return;
        const { data, lastEventId } = event as MessageEvent;
        if (lastEventId && Number(lastEventId) <= cursor) return;

        try {
          const item = JSON.parse(data);
          if (item.run_id !== id) return;
          cursor = Number(lastEventId) || cursor;
          if (kind === "started") cb.started();
          else if (kind === "step") cb.step(item);
          else read();
        } catch {
          read(true);
        }
      });
    }
  } catch {
    read(true);
  }
  return () => {
    controller.abort();
    clearTimeout(timer);
    stream?.close();
  };
}
