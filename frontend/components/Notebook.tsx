"use client";
import { useState, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import { CopyPlus, RotateCcw, Square } from "lucide-react";
import { useWorkspace } from "./Shell";
import Editor from "./Editor";
import ResultView from "./Result";
import { api, useData, errorText } from "../lib/api";
import { active, watch, type Step } from "../lib/watch";
import type { Conversation, Run, Start } from "../lib/schema";
import { Notice, Loading, MathText } from "./ui";

import { Timeline, History } from "./Timeline";
function Question({
  initial,
  retry,
  insert,
  busy,
}: {
  initial: Run;
  retry: () => void;
  insert: () => void;
  busy: boolean;
}) {
  const [run, set] = useState(initial),
    [steps, record] = useState<Step[]>([]),
    [started, begin] = useState(false);
  const [error, warn] = useState(""),
    [message, tell] = useState(""),
    [stopping, stop] = useState(false);
  const running = active(run);
  useEffect(() => {
    if (!running) return;
    record([]);
    let incomplete = false;
    return watch(run.id, {
      started: () => begin(true),
      step: (s) => {
        begin(true);
        record((list) => [...list, s]);
      },
      finish: (finished) => {
        // After polling, the local list may only contain the first few events.
        // Let the disclosure replay the complete stream on demand.
        if (incomplete) record([]);
        set(finished);
      },
      notice: (message) => {
        if (message) incomplete = true;
        tell(message);
      },
    });
  }, [run.id, running]);
  async function cancel() {
    stop(true);
    warn("");
    try {
      set(await api<Run>("runs/" + run.id + "/cancel", "POST"));
    } catch (e) {
      warn(errorText(e));
    } finally {
      stop(false);
    }
  }
  return (
    <article className="panel question stack">
      <div className="row flex-wrap">
        <h2>Условие</h2>
        <button className="tool ml-auto" onClick={insert} disabled={busy}>
          <CopyPlus />
          Вставить условие
        </button>
        {!running && (
          <button className="tool" disabled={busy} onClick={retry}>
            <RotateCcw />
            Повторить
          </button>
        )}
      </div>
      <MathText>{run.query}</MathText>
      {running ? (
        <div className="stack progress">
          <div className="row">
            <strong role="status">
              {started || run.status === "running"
                ? "Идёт проверка"
                : "В очереди"}
            </strong>
            <button
              className="secondary ml-auto"
              onClick={cancel}
              disabled={stopping}
            >
              <Square size={14} />
              Остановить
            </button>
          </div>
          <Timeline steps={steps} live />
          {message && (
            <p className="muted" role="status">
              {message}
            </p>
          )}
          <Notice error={error} />
        </div>
      ) : (
        <>
          {run.status === "failed" && (
            <Notice error={run.error || "Ошибка проверки."} />
          )}
          {run.status === "cancelled" && (
            <p className="muted">
              Проверка остановлена. Текущий вызов модели может завершиться
              позже.
            </p>
          )}
          {run.result && <ResultView result={run.result} />}
          {(steps.length > 0 || run.status === "completed") && (
            <History id={run.id} steps={steps} />
          )}
        </>
      )}
    </article>
  );
}
export default function Notebook({ id }: { id?: string }) {
  const router = useRouter(),
    { refresh, title } = useWorkspace();
  const { data, error, reload } = useData<Conversation>(
    id ? "chats/" + id : null,
  );
  const [added, append] = useState<Run[]>([]),
    [draft, set] = useState(""),
    [busy, setBusy] = useState(false),
    [failure, warn] = useState("");
  const [editorId, edit] = useState(0);
  const latest = useRef<HTMLDivElement>(null);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const saved = data?.runs || [];
  const runs = [
    ...saved,
    ...added.filter((run) => !saved.some((s) => s.id === run.id)),
  ];
  useEffect(() => {
    if (runs.length > 1) latest.current?.scrollIntoView({ block: "start" });
  }, [runs.length]);
  async function send(query: string) {
    if (busy || !query.trim()) return;
    setBusy(true);
    warn("");
    try {
      const run = await api<Run>("runs", "POST", {
        query: query.trim(),
        chat_id: id || null,
      } satisfies Start);
      refresh();
      if (!mounted.current) return;
      if (!id) {
        set("");
        router.push("/chats/" + run.chat_id);
        return;
      }
      append((x) => [...x, run]);
      if (query === draft) set("");
    } catch (e) {
      warn(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  if (id && !data)
    return (
      <div className="page">
        {error ? <Notice error={error} retry={reload} /> : <Loading />}
      </div>
    );
  function insert(text: string) {
    set(text + "\n\n" + draft);
    edit((n) => n + 1);
    requestAnimationFrame(() => {
      const el = document.querySelector<HTMLTextAreaElement>(
        ".follow:not([hidden]) textarea",
      );
      el?.focus();
      el?.setSelectionRange(el.value.length, el.value.length);
    });
  }
  const editor = (
    <Editor
      key={editorId}
      home={!id}
      value={draft}
      set={set}
      send={send}
      busy={busy}
      error={failure}
    />
  );
  if (!id) return <div className="home">{editor}</div>;
  return (
    <div className="page stack">
      <h1 className="chat-title">
        {(title || data?.title) === runs[0]?.query.slice(0, 80)
          ? "Разбор задачи"
          : title || data?.title}
      </h1>
      {runs.map((r, i) => (
        <div ref={i === runs.length - 1 ? latest : null} key={r.id}>
          <Question
            initial={r}
            retry={() => send(r.query)}
            insert={() => insert(r.query)}
            busy={busy}
          />
        </div>
      ))}
      {editor}
    </div>
  );
}
