import test from "node:test";
import assert from "node:assert/strict";
import { renderToStaticMarkup } from "react-dom/server";
import { MathText } from "../components/ui";
import ResultView from "../components/Result";
import { Timeline } from "../components/Timeline";

test("Markdown и LaTeX не исполняют HTML", () => {
  const html = renderToStaticMarkup(
    <MathText>
      {
        "**Задача** $x^2$ и \\(y^2\\) <script>alert(1)</script>\n\n![img](https://other.test/test.png)"
      }
    </MathText>,
  );
  assert.match(html, /<strong>Задача<\/strong>/);
  assert.equal(html.match(/class="katex"/g)?.length, 2);
  assert.doesNotMatch(html, /<script|<img/);
});
test("Lean не выводит пустые разделы", () => {
  const html = renderToStaticMarkup(
    <ResultView
      result={{
        verdict: "ACCEPT",
        task_type: "formal",
        lean: { status: "proved", code: "theorem example" },
        final_answer: "Доказано",
      }}
    />,
  );
  assert.match(html, /Lean · Доказано/);
  assert.doesNotMatch(
    html,
    /Скептика|Тестер|Судьи|Источники|SymPy|Граф зависимостей/,
  );
});
test("Этапы сгруппированы по реальным раундам", () => {
  const step = {
    agent: "Prover",
    node: "verify_steps",
    iteration: 1,
    run_id: "1",
  };
  const html = renderToStaticMarkup(
    <Timeline steps={[step, { ...step, iteration: 2 }]} />,
  );
  assert.match(html, /Раунд 1/);
  assert.match(html, /Раунд 2/);
  assert.doesNotMatch(html, /Тестер|Скептик|Судья/);
});

test("Старое решение набирает формулы, отделяет вывод и сохраняет ссылку", () => {
  const html = renderToStaticMarkup(
    <ResultView
      result={{
        verdict: "ACCEPT",
        task_type: "prove_theorem",
        final_answer: "",
        assumptions: ["X ≠ ∅", "∃ m ∈ ℝ: ∀ x ∈ X, m ≤ x"],
        proof: {
          steps: [
            {
              id: "s1",
              goal: 1,
              depends_on: [],
              assumptions_used: [],
              source_ids: ["bounds"],
              verification_type: "definition",
              statement:
                "Определим L = {l ∈ ℝ: ∀ x ∈ X, l ≤ x} — множество нижних граней X",
              justification: "По условию m ∈ L",
            },
          ],
          conclusion: "Итак, inf X = sup L.",
          unresolved_goals: [],
        },
        retrieved_chunks: [
          {
            id: "bounds",
            source: "Определение",
            origin: "Книга",
            content: "Текст источника",
          },
        ],
      }}
    />,
  );
  assert.match(html, /Дано\./);
  assert.match(html, /Определим <span class="katex"/);
  assert.match(html, /\\\{l ∈ ℝ/);
  assert.match(html, /class="reason"/);
  assert.match(html, /aria-label="Источник 1. Определение"/);
  assert.match(html, /class="conclusion"/);
  assert.match(html, /\\inf .*\\sup /);
  assert.doesNotMatch(html, /katex-error/);
});

test("Набор интегралов, индексов, дробей и пределов в решении", () => {
  const html = renderToStaticMarkup(
    <MathText solution>
      {[
        "∫₀¹ x e^x dx = 1",
        "При x_{n} <= 1.5 имеем x_n^2 <= 2.25.",
        "$$\\frac{1}{2}$$",
        "Формула из материала",
        "\\lim_{x \\to 0} x = 0",
      ].join("\n")}
    </MathText>,
  );
  assert.equal(html.match(/class="katex-display"/g)?.length, 2);
  assert.match(html, /<mfrac>/);
  assert.match(html, /<msub>/);
  assert.match(html, /<msubsup>/);
  assert.match(html, /x_n ≤ 1\.5/);
  assert.match(html, /\\displaystyle\\int/);
  assert.doesNotMatch(html, /katex-error/);
});

test("Автонабор не меняет код, ссылки и готовую разметку", () => {
  const source = [
    "**Текст** $x_n$ и \\(y^2\\)",
    "`x = 2` и [x = 3](https://example.org)",
    "```python\nx = 4\n```",
    "x^2^3",
  ].join("\n\n");
  const html = renderToStaticMarkup(<MathText solution>{source}</MathText>);
  assert.equal(html.match(/class="katex"/g)?.length, 2);
  assert.match(html, /<code>x = 2<\/code>/);
  assert.match(html, />x = 3<\/a>/);
  assert.match(html, /language-python">x = 4/);
  assert.match(html, /x\^2\^3/);
  assert.doesNotMatch(html, /katex-error/);
  assert.doesNotMatch(
    renderToStaticMarkup(<MathText>X ≠ ∅</MathText>),
    /katex/,
  );
});
