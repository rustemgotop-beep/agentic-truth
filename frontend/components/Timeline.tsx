"use client";
import { useEffect, useState } from "react";
import {
  Check,
  ChevronDown,
  Compass,
  PenLine,
  Search,
  Scale,
  BookCheck,
} from "lucide-react";
import { watch, type Step } from "../lib/watch";

import { requestText, reason, verdictText } from "../lib/rounds";
import { MathText } from "./ui";

const roles: Record<string, [string, typeof Compass]> = {
  Orchestrator: ["Координатор", Compass],
  Prover: ["Доказатель", PenLine],
  Skeptic: ["Скептик", Search],
  Judge: ["Судья", Scale],
};
const stages: Record<string, string> = {
  coordinator: "Разбор задачи",
  clarify: "Запрос уточнения",
  revision: "Пересмотр решения",
  decompose_conditions_node: "Анализ условий",
  retrieve_lemmas: "Поиск лемм",
  synthesize_proof_node: "Построение доказательства",
  verify_steps: "Проверка шагов",
  offline: "Учебный режим",
  evidence: "Связи доказательства",
  prover: "Подготовка решения",
  skeptic: "Поиск ошибок",
  verifier: "Оценка решения",
  lean: "Проверка в Lean",
  formal_decision: "Формальный вердикт",
};

export function Timeline({
  steps,
  live = false,
}: {
  steps: Step[];
  live?: boolean;
}) {
  if (!steps.length) return null;
  const rounds = new Map<string, Step[]>();
  for (const step of steps) {
    if (step.agent === "Tester") continue;
    const key = step.run_id + ":" + step.iteration;
    const list = rounds.get(key) ?? [];
    list.push(step);
    rounds.set(key, list);
  }
  return (
    <div className="stack" aria-label="Завершённые этапы" aria-live="polite">
      {Array.from(rounds, ([round, items]) => {
        const d = live
          ? items.find((s) => s.node === "verifier" && s.verdict)
          : undefined;
        return (
          <section key={round} className="round">
            <h3>Раунд {items[0].iteration}</h3>
            <ol className="timeline">
              {items.map((s, i) => {
                const [name, Icon] = roles[s.agent] ?? [s.agent, BookCheck];
                const first = i === 0 || items[i - 1].agent !== s.agent;
                return (
                  <li key={i} className={first ? "phase" : ""} title={s.node}>
                    {first && (
                      <span className={"role " + s.agent}>
                        <Icon size={16} />
                        {name}
                      </span>
                    )}
                    <span className="stage">
                      <Check size={15} />
                      {stages[s.node] || s.node}
                    </span>
                  </li>
                );
              })}
            </ol>
            {d && (
              <div className="live-decision">
                <strong>{requestText(d) || verdictText(d.verdict!, undefined, d.decision_code)}</strong>
                <MathText>{reason(d)}</MathText>
              </div>
            )}
          </section>
        );
      })}
    </div>
  );
}

function Replay({ id }: { id: string }) {
  const [steps, set] = useState<Step[]>([]);
  const [status, tell] = useState("Загружаем этапы…");
  useEffect(() => {
    let count = 0;
    let failed = false;
    set([]);
    const stop = watch(id, {
      started() {},
      step(s) {
        count++;
        set((list) => [...list, s]);
      },
      notice(msg) {
        if (msg) {
          failed = true;
          tell("Не удалось загрузить события.");
        }
      },
      finish() {
        if (!failed) tell(count ? "" : "Нет сохранённых событий этапов.");
      },
    });
    return stop;
  }, [id]);
  return (
    <>
      {status && <p className="fine">{status}</p>}
      <Timeline steps={steps} />
    </>
  );
}

export function History({ id, steps }: { id: string; steps: Step[] }) {
  const [open, toggle] = useState(false);
  return (
    <details className="fold" onToggle={(e) => toggle(e.currentTarget.open)}>
      <summary>
        Завершённые этапы
        <ChevronDown size={16} />
      </summary>
      {open && (steps.length ? <Timeline steps={steps} /> : <Replay id={id} />)}
    </details>
  );
}
