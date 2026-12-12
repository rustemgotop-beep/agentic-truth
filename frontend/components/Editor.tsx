"use client";
import { useRef, useState } from "react";
import {
  ArrowUpRight,
  ArrowUp,
  Check,
  ChevronDown,
  Eye,
  Pencil,
  RefreshCw,
  SquareRadical,
} from "lucide-react";
import { MathText, Notice } from "./ui";
import Surface from "./Surface";

const examples = [
  [
    "Предел",
    "\\lim_{x\\to 0}\\frac{\\sin 3x}{x}",
    "Вычисли предел $\\lim_{x\\to 0}\\frac{\\sin 3x}{x}$ и объясни каждый шаг.",
  ],
  [
    "Производная",
    "y=x^2\\ln x",
    "Найди производную функции $y=x^2\\ln x$ и укажи область определения.",
  ],
  [
    "Интеграл",
    "\\int_0^1 x e^x\\,dx",
    "Вычисли интеграл $\\int_0^1 x e^x\\,dx$ по частям.",
  ],
  [
    "Доказательство",
    "\\lim_{n\\to\\infty}\\sqrt[n]{n}=1",
    "Докажи, что $\\lim_{n\\to\\infty}\\sqrt[n]{n}=1$.",
  ],
  [
    "Ряд",
    "\\sum_{n=1}^\\infty\\frac1{n^2}",
    "Исследуй на сходимость ряд $\\sum_{n=1}^\\infty\\frac1{n^2}$.",
  ],
  ["Проверка Lean", "2+3\\cdot4=14", "Lean: 2+3*4=14"],
];
const snippets = [
  ["Дробь", "\\frac{a}{b}"],
  ["Корень", "\\sqrt{x}"],
  ["Степень", "x^{n}"],
  ["Предел", "\\lim_{x\\to 0}"],
  ["Интеграл", "\\int_a^b"],
  ["Сумма", "\\sum_{n=1}^{\\infty}"],
  ["Бесконечность", "\\infty"],
  ["Производная", "\\frac{d}{dx}"],
];
function Plot({ i }: { i: number }) {
  return (
    <svg
      width="32"
      height="32"
      viewBox="0 0 34 34"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
    >
      <path opacity=".6" strokeWidth="1.1" d="M3 26h28M8 31V3" />
      {i === 0 ? (
        <>
          <path d="M3 24Q7 24 11 19T20 10T31 7" />
          <path strokeDasharray="2 3" d="M4 6h27M19 11v16" />
          <circle cx="19" cy="11" r="2" fill="currentColor" />
        </>
      ) : i === 1 ? (
        <>
          <path d="M4 6Q14 43 30 5" />
          <path d="M12 30 30 8" />
          <circle cx="24" cy="15" r="1.9" fill="currentColor" />
        </>
      ) : (
        <>
          <path d="M3 24C16 26 13 3 30 7" />
          <path
            d="M12 21 12 26H26V7Q19 7 12 21Z"
            fill="currentColor"
            opacity=".17"
          />
          <path d="M13 21v5m4-11v11m4-16v16m4-18v18" strokeWidth="1.1" />
        </>
      )}
    </svg>
  );
}
type Props = {
  home: boolean;
  value: string;
  set: (s: string) => void;
  send: (s: string) => void;
  busy: boolean;
  error: string;
};
export default function Editor({ home, value, set, send, busy, error }: Props) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const [page, show] = useState(0),
    [symbols, toggle] = useState(false),
    [preview, view] = useState(false);
  function focus(pos: number) {
    view(false);
    requestAnimationFrame(() => {
      ref.current?.focus();
      ref.current?.setSelectionRange(pos, pos);
    });
  }
  function insert(s: string) {
    const start = ref.current?.selectionStart ?? value.length,
      end = ref.current?.selectionEnd ?? start;
    const before = value.slice(0, start);
    const inside = (before.match(/(?<!\\)\$\$?/g)?.length || 0) % 2;
    const expr = value.slice(start, end);
    if (expr && s.includes("{a}")) s = s.replace("{a}", () => "{" + expr + "}");
    else if (expr && s.includes("x")) s = s.replace("x", () => expr);
    const token = inside ? s : "$" + s + "$";
    set(before + token + value.slice(end));
    const slot = token.match(/\{([abxn])\}/);
    if (slot && !expr) {
      const pos = start + slot.index! + 1;
      view(false);
      requestAnimationFrame(() => {
        ref.current?.focus();
        ref.current?.setSelectionRange(pos, pos + 1);
      });
    } else focus(start + token.length - (inside ? 0 : 1));
  }
  return (
    <div className={home ? "welcome" : "follow"}>
      {home && (
        <>
          <Surface />
          <h1>Какую задачу разберём?</h1>
        </>
      )}
      <form
        className="editor"
        onSubmit={(e) => {
          e.preventDefault();
          if (!busy && value.trim() && value.length <= 20000) {
            send(value);
            toggle(false);
            view(false);
          }
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
            e.preventDefault();
            e.currentTarget.requestSubmit();
          }
          if (e.key === "Escape") toggle(false);
        }}
      >
        {preview ? (
          <div className="preview" tabIndex={0}>
            <MathText>{value || "Введите условие для предпросмотра."}</MathText>
          </div>
        ) : (
          <textarea
            id="query"
            aria-label="Условие задачи"
            ref={ref}
            maxLength={20000}
            value={value}
            onChange={(e) => set(e.target.value)}
            placeholder={
              home
                ? "Введите условие задачи или доказательство…"
                : "Введите новый вопрос…"
            }
            readOnly={busy}
          />
        )}
        {symbols && (
          <div className="symbols">
            {snippets.map(([name, s]) => (
              <button
                type="button"
                className="icon"
                disabled={busy}
                aria-label={name}
                title={name}
                key={s}
                onClick={() => insert(s)}
              >
                <MathText>{"$" + s + "$"}</MathText>
              </button>
            ))}
          </div>
        )}
        <div className="row tools">
          <button
            type="button"
            disabled={busy}
            className="tool"
            aria-expanded={symbols}
            onClick={() => {
              view(false);
              toggle(!symbols);
            }}
          >
            <SquareRadical />
            Формула
            <ChevronDown size={14} />
          </button>
          <span className="separator" />
          <button
            className="tool"
            type="button"
            aria-label={preview ? "Редактировать" : "Предпросмотр"}
            onClick={() => {
              view(!preview);
              toggle(false);
            }}
          >
            {preview ? (
              <>
                <Pencil />
                <span>Редактировать</span>
              </>
            ) : (
              <>
                <Eye />
                <span>Предпросмотр</span>
              </>
            )}
          </button>
          <button
            className="primary ml-auto"
            title="Ctrl / ⌘ + Enter"
            disabled={busy || !value.trim() || value.length > 20000}
          >
            {busy ? "Отправка…" : "Решить"}
            <ArrowUp />
          </button>
        </div>
      </form>
      <Notice error={error} />
      {value.length > 20000 && (
        <Notice error="Сократите запрос до 20 000 символов." />
      )}
      {home ? (
        <div className="examples">
          <div className="row justify-between">
            <h2>Примеры задач</h2>
            <button className="tool" onClick={() => show(3 - page)}>
              <RefreshCw size={14} />
              Другие примеры
            </button>
          </div>
          <div className="cards">
            {examples.slice(page, page + 3).map(([name, formula, text], i) => (
              <button
                disabled={busy}
                className="example"
                key={name}
                onClick={() => {
                  set(text);
                  focus(text.length);
                }}
              >
                <div className="row">
                  <Plot i={i} />
                  {name}
                  {value === text ? (
                    <Check className="ml-auto" size={16} />
                  ) : (
                    <ArrowUpRight className="ml-auto" size={16} />
                  )}
                </div>
                <MathText>{"$\\displaystyle " + formula + "$"}</MathText>
              </button>
            ))}
          </div>
        </div>
      ) : (
        <p className="fine">
          Каждый вопрос независим. Вставьте предыдущее условие, если оно нужно
          для уточнения.
        </p>
      )}
    </div>
  );
}
