import type { Element, ElementContent, Root } from "hast";

// Old answers mix Russian prose and Unicode notation without $…$.
// Recognise single variables, common operators and the symbols between them.
const operators = "sup|inf|lim|max|min|sin|cos|tan|ln|log";
const variable = /[a-zA-Zα-ωΑ-Ωℝℕℤℚℂ∅∞∫∑]/u;
const symbols =
  /[α-ωΑ-Ωℝℕℤℚℂ∃∀∅∈∉⊂⊆∪∩∞→⇒⇔∫∑≈≠≥≤−±·×=+<>/|(){}\[\]^_'₀-₉⁰¹²³⁴-⁹\d,: \t-]/u;
const run = new RegExp(
  String.raw`(?<![\p{L}\d_.\\])(?:(?:${operators}|d[xtuy]|[a-zA-Z])(?![a-zA-Z])|${symbols.source}|(?<=\d)\.(?=\d))+`,
  "gu",
);
const operator = new RegExp(String.raw`\b(${operators})\b`, "g");

function math(tex: string, display = false): Element {
  return {
    type: "element",
    tagName: "code",
    properties: { className: [display ? "math-display" : "math-inline"] },
    children: [{ type: "text", value: tex }],
  };
}

function typesetLine(value: string): ElementContent[] {
  const text = value.trim();
  // Some retrieved materials put an unmarked TeX formula on its own line.
  if (/\\[a-zA-Z]+/.test(text)) {
    if (
      /^\\(?:lim|int|sum|frac|sqrt|forall|exists|sup|inf|prod|left)(?![a-zA-Z])/.test(
        text,
      ) &&
      !/[а-яё$]/i.test(text)
    )
      return [math(text, true)];
    return [{ type: "text", value }];
  }
  const parts: ElementContent[] = [];
  let end = 0;
  for (const match of value.matchAll(run)) {
    const original = match[0]
      .trim()
      .replace(/^[,:]|[,:]$/g, "")
      .trim();
    if (!variable.test(original)) continue;
    if (
      /^[A-Za-z]$/.test(original) &&
      !/[а-яё]/i.test(value) &&
      text !== original
    )
      continue;
    // Leave ambiguous scripts and incomplete expressions in their original form.
    const formula = original.replace(
      /([_^])\{(\d+|[A-Za-zα-ωΑ-Ω])\}/gu,
      "$1$2",
    );
    if (
      /[_^](?![\da-zA-Zα-ωΑ-Ω])|([_^])[\da-zA-Z]+\1|[=+<>/−-]$|^[=+<>/]/u.test(
        formula,
      )
    )
      continue;
    const start = match.index + match[0].indexOf(original);
    const tex = formula
      .replace(/[{}]/g, "\\$&")
      .replace(/->/g, "→")
      .replace(/<=/g, "≤")
      .replace(/>=/g, "≥")
      .replace(operator, "\\$1 ")
      .replace(/([_^])(\d+)/g, "$1{$2}")
      .replace(/∫/g, "\\displaystyle\\int ")
      .replace(/\bd([xtuy])\b/g, "\\,d$1")
      .replace(/(\S)\s*([∀∃])/g, "$1\\;$2")
      .replace(/([∀∃])\s*/g, "$1\\,");
    if (start > end)
      parts.push({ type: "text", value: value.slice(end, start) });
    parts.push(math(tex));
    end = start + original.length;
  }
  if (end < value.length) parts.push({ type: "text", value: value.slice(end) });
  return parts;
}

// Run after Markdown, before KaTeX. Explicit math is already a code node.
export function solutionMath() {
  function visit(parent: Root | Element) {
    for (const child of parent.children) {
      if (
        child.type !== "element" ||
        ["a", "pre", "code"].includes(child.tagName)
      )
        continue;
      visit(child);
      child.children = child.children.flatMap((node) =>
        node.type === "text"
          ? node.value.split(/(\n)/).flatMap(typesetLine)
          : [node],
      );
    }
  }
  return visit;
}
