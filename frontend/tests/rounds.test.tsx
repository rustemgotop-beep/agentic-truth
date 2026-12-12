import test from "node:test";
import assert from "node:assert/strict";
import { renderToStaticMarkup as render } from "react-dom/server";
import ResultView from "../components/Result";
import { Timeline } from "../components/Timeline";
import { checkLabel, compare, reason, requestText } from "../lib/rounds";
import type { Round, Result } from "../lib/schema";

function round(iteration: number, verdict = "REVISE"): Round {
  return {
    iteration,
    verdict,
    route: verdict === "REVISE" ? "repair" : "finish",
    repair_ids: ["s2"],
    round_limit: 3,
    feedback: "Оценка " + iteration,
    decision_reason: "Причина " + iteration,
    checks: [],
    findings: [],
    source_ids: [],
    plan: {},
    proof: {
      steps: [
        { id: "s2", statement: "Вариант " + iteration },
        { id: "s1", statement: "Условие" },
      ],
    },
    blockers: Array.from(
      { length: 3 - iteration },
      (_, i) => "Препятствие " + i,
    ),
  };
}
function output(history: Round[], verdict: Result["verdict"] = "ACCEPT") {
  const result: Result = {
    history,
    verdict,
    task_type: "check_proof",
    final_answer: "",
    decision_reason: history.at(-1)?.decision_reason,
  };
  return render(<ResultView result={JSON.parse(JSON.stringify(result))} />);
}
test("Один раунд, лимит не создаёт будущих этапов", () => {
  const html = output([round(1, "ACCEPT")]);
  assert.match(html, /Раунд 1/);
  assert.doesNotMatch(html, /Раунд 2|Запрошено/);
  assert.equal(html.split("Причина 1").length, 2);
});
test("Восстановление двух и трёх раундов из сохранённой истории", () => {
  for (const n of [2, 3]) {
    const history = Array.from({ length: n }, (_, i) =>
      round(i + 1, i + 1 === n ? "ACCEPT" : "REVISE"),
    );
    const html = output(history);
    assert.equal(html.split("Запрошено исправление шага s2").length, n);
    assert.equal(html.split("Изменён шаг s2").length, n);
    assert.doesNotMatch(html, /Изменён шаг s1|Раунд 4/);
    assert.equal(html.split("Причина 1").length, 2);
    if (n === 3)
      assert.match(
        html,
        /подтверждения · 2.*подтверждения · 1.*подтверждения · 0/s,
      );
  }
});
test("Запрошенные правки и фактические изменения различаются", () => {
  const a = round(1),
    b = round(2, "ACCEPT");
  a.route = "replan";
  b.proof = {
    steps: [
      { id: "s3", statement: "Новый" },
      { id: "s2", statement: "Вариант 1" },
    ],
  };
  assert.deepEqual(
    compare(a, b)?.map((c) => c.id),
    ["s1", "s3"],
  );
  assert.match(
    output([a, b]),
    /новый план.*Удалён шаг s1.*Добавлен шаг s3.*Сравнить планы/s,
  );
  assert.equal(requestText({ ...a, route: "finish" }), "");
  assert.match(requestText({ ...a, route: "retrieve" }), /поиск/);
});
test("Остановка проверки, предупреждения и прежний формат", () => {
  for (const code of [
    "no_progress",
    "limit",
    "tool_error",
    "repair_failed",
    "review_incomplete",
    "proof_unavailable",
    "judge_unavailable",
    "low_confidence",
    "critical",
    "verification",
    "judge_revision",
  ]) {
    const html = render(
      <ResultView
        result={{
          verdict: "INCONCLUSIVE",
          task_type: "prove_theorem",
          decision_code: code,
          warnings: ["Предупреждение"],
          final_answer: "Версия",
        }}
      />,
    );
    assert.ok(reason({ decision_code: code }));
    assert.ok(html.includes(reason({ decision_code: code })));
    assert.match(html, /Черновик решения.*Предупреждения/s);
  }
  assert.equal(
    reason({ decision_code: "new", decision_reason: "Пояснение" }),
    "Пояснение",
  );
  const html = render(
    <ResultView
      result={{
        task_type: "check_proof",
        verdict: "REJECT",
        final_answer: "",
        judge_feedback: "Пропущен шаг",
      }}
    />,
  );
  assert.match(html, /Представленное доказательство отклонено/);
  assert.equal(html.split("Пропущен шаг").length, 2);
});
test("Различаются ошибки инструмента и вычисления", () => {
  const c = { step_id: "s1", details: "", status: "failed" as const };
  assert.match(checkLabel({ ...c, failure_kind: "technical" }), /не выполнена/);
  assert.match(checkLabel({ ...c, failure_kind: "mismatch" }), /Расхождение/);
  assert.match(checkLabel({ ...c, status: "review" }), /рассуждения/);
  assert.match(checkLabel({ ...c, status: "matched" }), /совпало/);
});
test("Поток разделяет запуски, показывает причину до следующего этапа", () => {
  const s = { run_id: "one", agent: "Judge", node: "verifier", ...round(1) };
  const html = render(
    <Timeline
      live
      steps={[
        s,
        { ...s, run_id: "two", route: "finish" },
        { ...s, agent: "Tester" },
      ]}
    />,
  );
  assert.equal(html.split("Раунд 1").length, 3);
  assert.equal(html.split("Запрошено").length, 2);
  assert.doesNotMatch(html, /Раунд 2|Tester/);
});

test("Длинные формулы в сравнении и доступные раскрывающиеся блоки", () => {
  const a = round(1),
    b = round(2, "ACCEPT");
  b.proof = {
    steps: [{ id: "s2", statement: "$$" + "x_n + ".repeat(45) + "1$$" }],
  };
  const html = output([a, b]);
  assert.match(html, /<details class="fold"><summary>История проверки/);
  assert.match(html, /<summary>Изменён шаг s2/);
  assert.match(html, /class="versions".*katex-display/s);
  assert.doesNotMatch(html, /katex-error|tabindex="-1"/);
});

test("Причина незавершённой проверки видна сразу, включая сохранённую историю", () => {
  const h = round(2, "INCONCLUSIVE");
  h.decision_code = "no_progress";
  h.blockers = ["Нет проверяемого выражения"];
  const status = output([h], "INCONCLUSIVE").split('role="status"')[1].split("</b>")[0];
  assert.match(status, /В решении остались замечания/);
  assert.doesNotMatch(status, />INCONCLUSIVE</);
  const old = render(<ResultView result={{
    verdict: "INCONCLUSIVE", task_type: "verify_identity", final_answer: "",
    issues: ["Нет проверяемого выражения"],
  }} />);
  assert.match(old, /Недостаточно оснований для вывода.*Нет проверяемого выражения/s);
});
