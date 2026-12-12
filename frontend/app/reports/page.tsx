"use client";
import { StatsTitle, display, Numbers } from "../../components/Stats";
import { useData } from "../../lib/api";
import { Notice, Loading, Fold, MathText } from "../../components/ui";
import type { Reports } from "../../lib/schema";
type Row = {
  query: string;
  expected: string;
  verdict?: string;
  seconds?: number;
  calls?: number;
  tokens?: number;
  error?: string;
};
type Experiment = { summary?: Record<string, number | null>; rows?: Row[] };
function Model({ name, model }: { name: string; model: Experiment }) {
  const s = model?.summary;
  return (
    <section className="panel stack">
      <h2>{name}</h2>
      <Numbers
        items={{
          Задачи: display(s?.total),
          "Совпало с эталоном": display(s?.correct),
          Ошибки: display(s?.errors),
          "Медиана времени": display(s?.median_seconds, " с"),
          Токены: display(s?.tokens),
        }}
      />
      {!!model?.rows?.length && (
        <Fold title="По задачам">
          {model.rows.map((r, i) => (
            <div key={i} className="stack">
              <MathText>{r.query}</MathText>
              <p>
                Эталон — {display(r.expected)} · Вердикт — {display(r.verdict)}
              </p>
              <p className="fine">
                Время — {display(r.seconds, " с")} · Вызовы — {display(r.calls)}{" "}
                · Токены — {display(r.tokens)}
              </p>
              {r.error && <p>{r.error}</p>}
            </div>
          ))}
        </Fold>
      )}
    </section>
  );
}
export default function ReportsPage() {
  const { data, error, reload } = useData<Reports>("reports");
  return (
    <div className="page stack">
      <StatsTitle reports />
      <p className="muted">
        Сравнение моделей на прямых запросах и отдельные отчёты об испытаниях
        системы. Результаты не зависят от текущей истории диалогов.
      </p>
      <Notice error={error} retry={reload} />
      {data ? (
        <>
          {Object.entries(data.models).map(([name, value]) => (
            <Model key={name} name={name} model={value as Experiment} />
          ))}
          {data.five_agents_markdown && (
            <div className="panel">
              <Fold title="Проверка пяти агентов">
                <MathText>{data.five_agents_markdown}</MathText>
              </Fold>
            </div>
          )}
          {data.retrieval_markdown && (
            <div className="panel">
              <Fold title="Оценка поиска">
                <MathText>{data.retrieval_markdown}</MathText>
              </Fold>
            </div>
          )}
          {data.offline_markdown && (
            <div className="panel">
              <Fold title="Автономные испытания">
                <MathText>{data.offline_markdown}</MathText>
              </Fold>
            </div>
          )}
          {!Object.keys(data.models).length &&
            !data.five_agents_markdown &&
            !data.retrieval_markdown &&
            !data.offline_markdown && <p>Нет данных</p>}
        </>
      ) : (
        !error && <Loading />
      )}
    </div>
  );
}
