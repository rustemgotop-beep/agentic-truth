import type { Evidence } from "./schema";
export function layout(graph: Evidence) {
  const remaining = new Set(graph.nodes.map((n) => n.id));
  const positions = new Map<string, { x: number; y: number }>();
  let depth = 0;
  while (remaining.size) {
    const level = [...remaining].filter(
      (id) => !graph.edges.some((e) => e.to === id && remaining.has(e.from)),
    );
    // A malformed cycle must not freeze the page.
    if (!level.length) level.push(...remaining);
    level.forEach((id, index) => {
      remaining.delete(id);
      positions.set(id, {
        x: (index - (level.length - 1) / 2) * 250,
        y: depth * 160,
      });
    });
    depth++;
  }
  return graph.nodes.map((n) => ({
    id: n.id,
    position: positions.get(n.id)!,
    data: { label: n.label, kind: n.type },
  }));
}
export const relation: Record<string, string> = {
  addresses: "отвечает",
  conditions: "условия",
  calculation: "вычисление",
  part_of: "часть",
  cited_in: "цитата",
  requires: "основание",
  uses: "условие",
  matched: "совпало",
  failed: "ошибка",
  skipped: "пропущено",
  review: "проверить",
};
