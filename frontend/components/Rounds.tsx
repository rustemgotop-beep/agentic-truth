import { Fold, MathText } from "./ui";
import type {
  Round,
  Finding,
  VerificationResult,
  Result,
  ProofStep,
} from "../lib/schema";
import {
  checkLabel,
  compare,
  reason,
  requestText,
  stepsOf,
  verdictText,
  type SnapshotStep,
} from "../lib/rounds";

export function Checks({ items = [] }: { items?: VerificationResult[] }) {
  return items.map((c, i) => (
    <div key={i}>
      <strong className={c.status === "failed" ? "check-failed" : ""}>
        {c.step_id} · {checkLabel(c)}
      </strong>
      <MathText>{c.details}</MathText>
      {c.code && <pre>{c.code}</pre>}
    </div>
  ));
}
export function Findings({
  items = [],
  exclude = "",
}: {
  items?: Finding[];
  exclude?: string;
}) {
  return items.map((f, i) => (
    <div key={i}>
      <strong>
        {f.step_id} ·{" "}
        {f.severity === "critical" ? "Существенное замечание" : "Замечание"}
      </strong>
      {!exclude.includes(f.reason) && <MathText>{f.reason}</MathText>}
      <MathText>{f.correction}</MathText>
    </div>
  ));
}
export function Notes({
  title,
  items = [],
  exclude = "",
}: {
  title: string;
  items?: string[];
  exclude?: string;
}) {
  const unique = [
    ...new Set(items.filter((t) => t.trim() && !exclude.includes(t))),
  ];
  return unique.length ? (
    <Fold title={title}>
      {unique.map((t) => (
        <MathText key={t}>{t}</MathText>
      ))}
    </Fold>
  ) : null;
}
function StepText({
  step,
  fields = [],
}: {
  step: SnapshotStep;
  fields?: [keyof ProofStep, string][];
}) {
  return (
    <>
      <MathText solution>{step.statement}</MathText>
      <MathText solution>{step.justification}</MathText>
      {fields.map(([key, label]) =>
        key === "statement" || key === "justification" ? null : (
          <div className="fine" key={key}>
            {label} · {JSON.stringify(step[key]) ?? "нет"}
          </div>
        ),
      )}
    </>
  );
}
function Version({ round }: { round: Round }) {
  const proof = round.proof;
  return (
    <div>
      <strong>Раунд {round.iteration}</strong>
      {typeof round.plan?.claim === "string" && (
        <MathText solution>{round.plan.claim}</MathText>
      )}
      {typeof round.plan?.strategy === "string" && (
        <MathText>{round.plan.strategy}</MathText>
      )}
      {Object.entries({
        given_assumptions: "Дано",
        missing_assumptions: "Недостающие условия",
        required_lemmas: "Опорные утверждения",
        subgoals: "План",
      }).map(([field, title]) => {
        const values = round.plan?.[field];
        if (!Array.isArray(values) || !values.length) return null;
        return (
          <div key={field}>
            <strong>{title}</strong>
            {values.map(
              (value, i) =>
                typeof value === "string" && (
                  <MathText solution key={i}>
                    {value}
                  </MathText>
                ),
            )}
          </div>
        );
      })}
      {stepsOf(round).map((s, i) => (
        <div className="snapshot" key={i}>
          <b>{s.id || i + 1}</b>
          <StepText step={s} />
        </div>
      ))}
      {typeof proof?.conclusion === "string" && (
        <MathText solution>{proof.conclusion}</MathText>
      )}
      {typeof proof?.counterexample === "string" && (
        <MathText solution>{proof.counterexample}</MathText>
      )}
      {Array.isArray(proof?.unresolved_goals) &&
        proof.unresolved_goals.map(
          (q, i) => typeof q === "string" && <MathText key={i}>{q}</MathText>,
        )}
    </div>
  );
}
function Comparison({
  previous,
  current,
}: {
  previous: Round;
  current: Round;
}) {
  const changes = compare(previous, current);
  const replan =
    previous.route === "replan" ||
    JSON.stringify(previous.plan) !== JSON.stringify(current.plan);
  const conclusion = previous.proof?.conclusion !== current.proof?.conclusion;
  const versions =
    stepsOf(previous).length ||
    stepsOf(current).length ||
    conclusion ||
    (replan &&
      (Object.keys(previous.plan ?? {}).length ||
        Object.keys(current.plan ?? {}).length));
  return (
    <>
      {changes === null ? (
        <p className="muted">Недостаточно данных для сравнения шагов.</p>
      ) : changes.length === 0 ? (
        <p>Состав и содержание шагов не изменились.</p>
      ) : (
        changes.map((c) => (
          <Fold
            key={c.id}
            title={
              c.label +
              " шаг " +
              c.id +
              (c.old && c.next
                ? " · " + c.changed.map(([, label]) => label).join(", ")
                : "")
            }
          >
            <div className="versions">
              {c.old && (
                <div>
                  <strong>Было</strong>
                  <StepText step={c.old} fields={c.next ? c.changed : []} />
                </div>
              )}
              {c.next && (
                <div>
                  <strong>Стало</strong>
                  <StepText step={c.next} fields={c.old ? c.changed : []} />
                </div>
              )}
            </div>
          </Fold>
        ))
      )}
      {conclusion && <p>Вывод изменился.</p>}
      {!!versions && (
        <Fold
          title={
            replan
              ? "Сравнить планы и решения целиком"
              : "Сравнить решения целиком"
          }
        >
          <div className="versions">
            <Version round={previous} />
            <Version round={current} />
          </div>
        </Fold>
      )}
    </>
  );
}
export function Rounds({
  result,
  finalReason,
}: {
  result: Result;
  finalReason: string;
}) {
  const history = result.history ?? [];
  if (!history.length) return null;
  return (
    <div className="round-history">
      <Fold
        title={
          history.length === 1
            ? "Как проверяли решение"
            : "История проверки · " + history.length + " раунда"
        }
      >
        {history.map((h, i) => {
          const previous = history[i - 1];
          const last = i === history.length - 1 && h.verdict === result.verdict;
          const why = reason(h);
          const blockers = h.blockers ?? [];
          const comment = h.feedback
            ?.split("\n")
            .filter(
              (t) =>
                t.trim() &&
                !why.includes(t) &&
                !finalReason.includes(t) &&
                !blockers.includes(t),
            )
            .join("\n");
          const warnings =
            last && result.warnings?.length
              ? h.warnings?.filter((w) => !result.warnings?.includes(w))
              : h.warnings;
          const checks = last
            ? h.checks?.filter(
                (c) =>
                  !result.checks?.some(
                    (x) =>
                      x.step_id === c.step_id &&
                      x.status === c.status &&
                      x.details === c.details,
                  ),
              )
            : h.checks;
          const findings = last
            ? h.findings?.filter(
                (f) =>
                  !result.findings?.some(
                    (x) => x.step_id === f.step_id && x.reason === f.reason,
                  ),
              )
            : h.findings;
          return (
            <section className="round" key={h.iteration}>
              <h3>Раунд {h.iteration}</h3>
              <strong>
                {requestText(h) || verdictText(h.verdict, result.task_type, h.decision_code)}
              </strong>
              {why !== finalReason && <MathText solution>{why}</MathText>}
              {h.verdict === "REVISE" &&
                h.route !== "finish" &&
                h.route !== "repair" &&
                !!h.repair_ids?.length && (
                  <p className="fine">
                    Запрошены правки · {h.repair_ids.join(", ")}
                  </p>
                )}
              {previous && <Comparison previous={previous} current={h} />}
              {h.blockers && (
                <p className="fine">
                  Препятствий для подтверждения · {blockers.length}
                </p>
              )}
              <Notes
                title="Что помешало подтвердить решение"
                items={blockers}
                exclude={why}
              />
              <Notes title="Предупреждения" items={warnings} exclude={why} />
              {!!findings?.length && (
                <Fold title="Замечания к рассуждению">
                  <Findings
                    items={findings}
                    exclude={[why, ...blockers].join("\n")}
                  />
                </Fold>
              )}
              {!!checks?.length && (
                <Fold title="Проверка шагов">
                  <Checks items={checks} />
                </Fold>
              )}
              {comment && (
                <Fold title="Комментарий к проверке">
                  <MathText>{comment}</MathText>
                </Fold>
              )}
            </section>
          );
        })}
      </Fold>
    </div>
  );
}
