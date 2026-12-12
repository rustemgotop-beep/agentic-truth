import Link from "next/link";
export function StatsTitle({ reports = false }: { reports?: boolean }) {
  return (
    <>
      <h1>Аналитика</h1>
      <nav className="row tabs">
        <Link href="/analytics" aria-current={!reports ? "page" : undefined}>
          Использование
        </Link>
        <Link href="/reports" aria-current={reports ? "page" : undefined}>
          Эксперименты
        </Link>
      </nav>
    </>
  );
}
export function display(v: unknown, unit = "") {
  return typeof v === "number"
    ? v.toLocaleString("ru-RU") + unit
    : typeof v === "string" && v
      ? v
      : "нет данных";
}
export function Numbers({ items }: { items: Record<string, string | number> }) {
  return (
    <dl className="numbers">
      {Object.entries(items).map(([k, v]) => (
        <div key={k}>
          <dt>{k}</dt>
          <dd>{v}</dd>
        </div>
      ))}
    </dl>
  );
}
