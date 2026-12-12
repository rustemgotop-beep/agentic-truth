"use client";
import { StatsTitle, display, Numbers } from "../../components/Stats";
import { useData } from "../../lib/api";
import { Notice, Loading } from "../../components/ui";
import type { Metrics } from "../../lib/schema";

export default function Analytics() {
  const { data: m, error, reload } = useData<Metrics>("metrics");
  const verdicts = Object.values(m?.verdicts || {}).reduce((a, b) => a + b, 0);
  const status: Record<string, string> = {
    queued: "В очереди",
    running: "В работе",
    completed: "Завершено",
    failed: "Ошибки",
    cancelled: "Остановлено",
  };
  return (
    <div className="page stack">
      <StatsTitle />
      <Notice error={error} retry={reload} />
      {m ? (
        <>
          <section className="panel stack">
            <div className="row justify-between">
              <h2>Запуски · {m.total}</h2>
              <button className="link" onClick={reload}>
                Обновить
              </button>
            </div>
            <Numbers
              items={Object.fromEntries(
                Object.entries(status).map(([k, v]) => [v, m.statuses[k] ?? 0]),
              )}
            />
          </section>
          <section className="panel stack">
            <h2>Вердикты</h2>
            <Numbers
              items={{
                Принято: m.verdicts.ACCEPT ?? 0,
                Отклонено: m.verdicts.REJECT ?? 0,
                "На доработку": m.verdicts.REVISE ?? 0,
                "Без вывода": m.verdicts.INCONCLUSIVE ?? 0,
                "Доля принятий": verdicts
                  ? display(((m.verdicts.ACCEPT || 0) / verdicts) * 100, " %")
                  : "нет данных",
              }}
            />
            <p className="fine">
              Доля принятий показывает, сколько вердиктов получили ACCEPT. Для
              оценки точности нужны эталонные ответы.
            </p>
          </section>
          <section className="panel stack">
            <h2>Использование ресурсов</h2>
            <Numbers
              items={{
                "Среднее время": display(m.avg_latency_sec, " с"),
                "95-й процентиль": display(m.p95_sec, " с"),
                "Вызовы модели": display(m.model_calls),
                Токены: display(m.tokens),
                "Раунды исправлений": display(m.revisions),
                "Резервный поиск": display(m.retrieval_fallbacks),
              }}
            />
            <p className="fine">
              Токены учтены только для запусков с полными измерениями (
              {m.token_runs}). Время ожидания в очереди исключено.
            </p>
          </section>
        </>
      ) : (
        !error && <Loading />
      )}
    </div>
  );
}
