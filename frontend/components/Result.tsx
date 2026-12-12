"use client";
import dynamic from "next/dynamic";
import { useRef, useState } from "react";
import { Fold, MathText } from "./ui";
import type { Result } from "../lib/schema";
import { reason, verdictText } from "../lib/rounds";
import { Findings, Checks, Notes, Rounds } from "./Rounds";

const Flow = dynamic(() => import("./Flow"), { ssr: false });
const leanStatus = {
  proved: "Доказано",
  disproved: "Опровергнуто",
  unavailable: "Lean недоступен",
  unsupported: "Формат не поддерживается",
  error: "Не удалось проверить",
};
export default function ResultView({ result: r }: { result: Result }) {
  const { proof, lean, proof_graph: graph, history, verdict } = r;
  const cited = new Set(proof?.steps.flatMap((s) => s.source_ids));
  const refs = graph?.metadata?.cited_sources;
  const last =
    history?.at(-1)?.verdict === verdict ? history.at(-1) : undefined;
  const why = reason({
    ...r,
    feedback: r.judge_feedback || last?.decision_reason || last?.feedback,
  });
  const code = r.decision_code || last?.decision_code;
  const pending = verdict === "INCONCLUSIVE";
  const unresolved = last?.blockers?.length ? last.blockers : r.issues ?? [];
  const obstacle = pending && !r.clarification && !lean
    ? unresolved.find((item) => item.trim() && !why.includes(item))
    : undefined;
  const warnings = [...new Set(r.warnings ?? [])];
  const extra = r.judge_feedback?.replace(why, "").trim();
  const gaps = [
    ...new Set([...(r.logical_gaps || []), ...(r.issues || [])]),
  ].filter(
    (t) =>
      !why.includes(t) && !last?.blockers?.includes(t) && !warnings.includes(t),
  );
  const summary = r.final_answer?.replace(
    /^## (ACCEPT|REJECT|INCONCLUSIVE|REVISE)\s*/,
    "",
  );
  const body = r.pro_evidence || summary || "";
  const remaining =
    body.trim() === why
      ? ""
      : body.startsWith(why + "\n")
        ? body.slice(why.length).trim()
        : body;
  const critique = r.con_evidence?.trim() === why ? "" : r.con_evidence;
  const [draw, show] = useState(false);
  const sources = useRef<Array<HTMLDivElement | null>>([]);
  function openSource(index: number) {
    const source = sources.current[index];
    const fold = source?.closest("details");
    if (!source || !fold) return;
    fold.open = true;
    source.focus({ preventScroll: true });
    source.scrollIntoView({ block: "center" });
  }
  return (
    <section className="answer">
      <div role="status" className={"verdict " + verdict}>
        {!pending && <span className="verdict-code">{verdict}</span>}{" "}
        <b>{pending && lean ? leanStatus[lean.status] : verdictText(verdict, r.task_type, code)}</b>
        {why && why !== r.clarification && <MathText solution>{why}</MathText>}
        {obstacle && <MathText solution>{obstacle}</MathText>}
        {code === "limit" && r.round_limit && (
          <span className="fine">
            Максимум раундов для этой задачи · {r.round_limit}
          </span>
        )}
      </div>
      <Rounds result={r} finalReason={why} />
      <div className="solution">
        {r.clarification ? (
          <>
            <h2>Нужно уточнение</h2>
            <MathText>{r.clarification}</MathText>
          </>
        ) : lean ? (
          <>
            <h2>Lean · {leanStatus[lean.status]}</h2>
            {!why && <MathText>{summary}</MathText>}
            {lean.goal && <pre>{lean.goal}</pre>}
            {lean.code && <pre>{lean.code}</pre>}
          </>
        ) : (
          <>
            <h2>
              {r.proof_unavailable
                ? "Учебный режим"
                : verdict === "ACCEPT"
                  ? "Решение"
                  : verdict === "REJECT"
                    ? "Разбор"
                    : "Черновик решения"}
            </h2>
            {r.proof_unavailable && (
              <p className="muted">
                Это учебный разбор. Полное доказательство недоступно.
              </p>
            )}
            {!!r.assumptions?.length && (
              <div className="assumptions">
                <strong>Дано.</strong>
                {r.assumptions.map((item, i) => (
                  <MathText solution key={i}>
                    {item}
                  </MathText>
                ))}
              </div>
            )}
            {proof?.steps.length ? (
              <>
                <ol className="steps">
                  {proof.steps.map((s, i) => (
                    <li key={s.id}>
                      <span aria-hidden="true">{i + 1}.</span>
                      <div>
                        <MathText solution>{s.statement}</MathText>
                        <div className="reason">
                          <MathText solution>{s.justification}</MathText>
                          {s.source_ids.map((id) => {
                            const index =
                              r.retrieved_chunks?.findIndex(
                                (c) => c.id === id,
                              ) ?? -1;
                            const source = r.retrieved_chunks?.[index];
                            return source ? (
                              <button
                                className="citation"
                                key={id}
                                title={source.source}
                                aria-label={`Источник ${index + 1}. ${source.source}`}
                                onClick={() => openSource(index)}
                              >
                                [{index + 1}]
                              </button>
                            ) : (
                              <span className="fine" key={id}>
                                {" "}
                                [{id}]
                              </span>
                            );
                          })}
                        </div>
                      </div>
                    </li>
                  ))}
                </ol>
                <div className="conclusion">
                  <h3>Вывод.</h3>{" "}
                  <MathText solution>{proof.conclusion}</MathText>
                </div>
                {!!proof.unresolved_goals.length && (
                  <>
                    <h3>Открытые вопросы</h3>
                    <MathText solution>
                      {proof.unresolved_goals.join("\n\n")}
                    </MathText>
                  </>
                )}
              </>
            ) : (
              <MathText solution>{remaining}</MathText>
            )}
          </>
        )}
      </div>
      <div className="details">
        <Notes title="Предупреждения" items={warnings} exclude={why} />
        {r.critique_unavailable ||
        critique ||
        r.findings?.length ||
        gaps.length ||
        r.counterexample ||
        proof?.counterexample ? (
          <Fold title="Замечания Скептика">
            {r.critique_unavailable && <p>Независимая проверка недоступна.</p>}
            <MathText>{critique}</MathText>
            <Findings
              items={r.findings}
              exclude={[why, ...(last?.blockers ?? []), ...gaps].join("\n")}
            />
            {gaps.map((g, i) => (
              <MathText key={i}>{g}</MathText>
            ))}
            {(r.counterexample || proof?.counterexample) && (
              <>
                <strong>
                  Контрпример{" "}
                  {r.counterexample_scope === "weakened"
                    ? "к ослабленному условию"
                    : ""}
                </strong>
                <MathText>{r.counterexample || proof?.counterexample}</MathText>
              </>
            )}
          </Fold>
        ) : null}
        {extra && !history?.length && !lean && !r.clarification && (
          <Fold title="Решение Судьи">
            <MathText>{extra}</MathText>
          </Fold>
        )}
        {r.checks?.length ||
        r.sympy_code ||
        r.sympy_result ||
        r.sympy_status === "failed" ? (
          <Fold
            title={
              r.checks?.some((c) => c.failure_kind === "technical")
                ? "Проверка шагов · техническая проблема"
                : r.checks?.some((c) => c.failure_kind === "mismatch")
                  ? "Проверка шагов · есть расхождение"
                  : r.sympy_status === "skipped"
                    ? "Проверка шагов · SymPy пропущена"
                    : "Проверка SymPy"
            }
          >
            {!r.checks?.length && r.sympy_status === "failed" && (
              <p>Вычисление завершилось с ошибкой.</p>
            )}
            {r.checks?.length ? (
              <Checks items={r.checks} />
            ) : (
              <>
                <MathText>{r.sympy_result}</MathText>
                {r.sympy_code && <pre>{r.sympy_code}</pre>}
              </>
            )}
          </Fold>
        ) : null}
        {!!r.retrieved_chunks?.length && (
          <Fold title="Источники и цитаты">
            {r.retrieved_chunks.map((c, i) => (
              <div
                key={c.id}
                tabIndex={-1}
                ref={(el) => {
                  sources.current[i] = el;
                }}
              >
                <strong>
                  [{i + 1}] {c.source}
                </strong>
                <p className="fine">
                  {c.origin} ·{" "}
                  {cited.has(c.id) ||
                  (Array.isArray(refs) && refs.includes(i + 1))
                    ? "Цитируется"
                    : "Найдено при поиске"}
                </p>
                <MathText>{c.content}</MathText>
              </div>
            ))}
          </Fold>
        )}
        {!!graph?.nodes.length && (
          <details
            className="fold"
            onToggle={(e) => show(e.currentTarget.open)}
          >
            <summary>
              Граф зависимостей <span>{draw ? "−" : "+"}</span>
            </summary>
            {draw && <Flow graph={graph} result={r} />}
          </details>
        )}
      </div>
    </section>
  );
}
