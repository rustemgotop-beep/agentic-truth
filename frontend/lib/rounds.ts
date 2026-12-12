import type { Round, ProofStep, VerificationResult } from "./schema";

type Decision = Partial<
  Pick<
    Round,
    | "verdict"
    | "decision_reason"
    | "decision_code"
    | "repair_ids"
    | "route"
    | "feedback"
  >
>;

const explanations: Record<string, string> = {
  no_progress:
    "После правки решение не изменилось или замечаний не стало меньше.",
  limit: "Достигнут предел числа раундов.",
  tool_error: "Не удалось выполнить вычислительную проверку.",
  repair_failed: "Не удалось применить правки. Сохранена предыдущая версия.",
  review_incomplete: "Не все шаги прошли независимую проверку.",
  proof_unavailable: "Нет доказательства для проверки.",
  judge_unavailable: "Итоговая оценка недоступна.",
  low_confidence: "Недостаточно уверенности для окончательного вывода.",
  critical: "Обнаружен существенный пробел в рассуждении.",
  verification: "Остались замечания к проверке шагов.",
  judge_revision: "Для вывода нужно уточнить обоснование.",
};
export function reason(d: Decision) {
  const code = d.decision_code || "";
  return (
    d.decision_reason?.trim() ||
    d.feedback?.trim() ||
    (Object.hasOwn(explanations, code) ? explanations[code] : "")
  );
}
export function verdictText(v: string, task?: string, code?: string) {
  switch (v) {
    case "ACCEPT":
      return "Решение принято";
    case "REJECT":
      return task === "check_proof"
        ? "Представленное доказательство отклонено"
        : "Утверждение отклонено";
    case "REVISE":
      return "Нужна доработка";
    case "INCONCLUSIVE":
      if (task === "clarify") return "Нужно уточнить условие";
      switch (code) {
        case "repair_failed":
          return "Правки не применены";
        case "no_progress":
        case "limit":
          return "В решении остались замечания";
        case "tool_error":
          return "Не удалось проверить вычисление";
        case "review_incomplete":
          return "Проверка шагов не завершена";
        case "judge_unavailable":
          return "Судья недоступен";
        case "proof_unavailable":
          return "Доступен только учебный разбор";
        default:
          return "Недостаточно оснований для вывода";
      }
    default:
      return "Нет итоговой оценки";
  }
}
export function requestText(d: Decision) {
  if (d.verdict !== "REVISE" || d.route === "finish") return "";
  switch (d.route) {
    case "repair":
      return d.repair_ids?.length
        ? "Запрошено исправление " +
            (d.repair_ids.length === 1 ? "шага " : "шагов ") +
            d.repair_ids.join(", ")
        : "Запрошена правка решения";
    case "retrieve":
      return "Запрошен дополнительный поиск материалов";
    case "replan":
      return "Запрошен новый план решения";
    default:
      return "";
  }
}
export function checkLabel(c: VerificationResult) {
  switch (c.status) {
    case "matched":
      return "Вычисление совпало";
    case "review":
      return "Нужна проверка рассуждения";
    case "skipped":
      return "Проверка пропущена";
    case "failed":
      return c.failure_kind === "technical"
        ? "Техническая проблема · проверка не выполнена"
        : c.failure_kind === "mismatch"
          ? "Расхождение в вычислении"
          : "Проверка не пройдена";
  }
}
export type SnapshotStep = Partial<ProofStep> & { statement: string };
export function stepsOf(h: Round) {
  const steps: unknown = h.proof?.steps;
  return Array.isArray(steps)
    ? steps.filter((s): s is SnapshotStep => typeof s?.statement === "string")
    : [];
}
export function compare(before: Round, after: Round) {
  const left = stepsOf(before),
    right = stepsOf(after);
  const indexed = (steps: SnapshotStep[]) =>
    new Map(steps.map((s) => [s.id, s]));
  const a = indexed(left),
    b = indexed(right);
  if (
    !Array.isArray(before.proof?.steps) ||
    !Array.isArray(after.proof?.steps) ||
    a.size !== left.length ||
    b.size !== right.length ||
    [...left, ...right].some((s) => !s.id)
  )
    return null;
  const changes = [];
  for (const id of new Set([...a.keys(), ...b.keys()])) {
    const old = a.get(id),
      next = b.get(id);
    const fields: [keyof ProofStep, string][] = [
      ["statement", "утверждение"],
      ["justification", "обоснование"],
      ["source_ids", "источники"],
      ["calculation", "вычисление"],
      ["depends_on", "зависимости"],
      ["assumptions_used", "условия"],
      ["goal", "цель"],
      ["verification_type", "способ проверки"],
    ];
    const changed = fields.filter(
      ([k]) => JSON.stringify(old?.[k]) !== JSON.stringify(next?.[k]),
    );
    if (!old || !next || changed.length)
      changes.push({
        id,
        old,
        next,
        changed,
        label: !old ? "Добавлен" : !next ? "Удалён" : "Изменён",
      });
  }
  return changes;
}
