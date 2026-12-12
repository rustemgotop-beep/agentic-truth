"use client";
import { useEffect, useState } from "react";
import { FileUp, Plus, Search } from "lucide-react";
import { useData, api, errorText } from "../../lib/api";
import type {
  Material,
  Materials,
  NewMaterial,
  Source,
  Added,
  Preview,
} from "../../lib/schema";
import { Notice, Loading, MathText, Modal, Fold } from "../../components/ui";
import { useWorkspace } from "../../components/Shell";

type FormProps = { done: (n: number) => void };
function CardForm({ done }: FormProps) {
  const [busy, work] = useState(false),
    [error, warn] = useState("");
  return (
    <form
      className="stack"
      onSubmit={async (e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        const read = (k: string) => String(form.get(k) || "").trim();
        const body: NewMaterial = {
          theorem: read("theorem"),
          content: read("content"),
          category: read("category"),
          source: read("source"),
          latex_formula: read("latex_formula"),
          tags: read("tags")
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        };
        work(true);
        warn("");
        try {
          await api("materials", "POST", body);
          done(1);
        } catch (e) {
          warn(errorText(e));
          work(false);
        }
      }}
    >
      <label>
        Название
        <input name="theorem" required maxLength={300} />
      </label>
      <label>
        Текст
        <textarea name="content" rows={4} required maxLength={20000} />
      </label>
      <label>
        Источник
        <input name="source" maxLength={500} required />
      </label>
      <label>
        Категория
        <input name="category" maxLength={120} required list="categories" />
      </label>
      <label>
        Формула LaTeX без $ (необязательно)
        <input name="latex_formula" maxLength={3000} />
      </label>
      <label>
        Метки через запятую (необязательно)
        <input name="tags" />
      </label>
      <Notice error={error} />
      <button disabled={busy} className="primary">
        Добавить материал
      </button>
    </form>
  );
}
function PdfForm({ done }: FormProps) {
  const [busy, work] = useState(false),
    [error, warn] = useState("");
  const [preview, set] = useState<Preview>(),
    [ids, choose] = useState<string[]>([]);
  return (
    <form
      className="stack"
      onSubmit={async (e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        const file = form.get("file") as File;
        const first = Number(form.get("first")),
          last = Number(form.get("last"));
        if (file.size > 20 * 1024 ** 2)
          return warn("Максимальный размер файла — 20 МБ.");
        if (last < first || last - first >= 50)
          return warn("Укажите диапазон от 1 до 50 страниц.");
        work(true);
        warn("");
        try {
          if (!preview) set(await api<Preview>("pdf/preview", "POST", form));
          else {
            ids.forEach((id) => form.append("selected_ids", id));
            const data = await api<Added>("pdf/import", "POST", form);
            done(data.added);
          }
        } catch (e) {
          warn(errorText(e));
        } finally {
          work(false);
        }
      }}
    >
      <fieldset
        disabled={busy}
        className="stack"
        onChange={() => {
          set(undefined);
          choose([]);
          warn("");
        }}
      >
        <label>
          Документ PDF
          <input
            type="file"
            name="file"
            accept=".pdf,application/pdf"
            required
          />
        </label>
        <p className="fine">
          До 50 страниц и 20 МБ локально. На Vercel выбирайте файл до 4 МБ. Для
          сканов требуется распознавание текста.
        </p>
        <div className="row">
          <label>
            С какой страницы
            <input
              type="number"
              name="first"
              min={1}
              required
              defaultValue={1}
            />
          </label>
          <label>
            По какую
            <input
              type="number"
              name="last"
              min={1}
              required
              defaultValue={10}
            />
          </label>
        </div>
      </fieldset>
      {preview && (
        <>
          <p>
            Страниц в файле — {preview.page_count}. Фрагментов —{" "}
            {preview.items.length}.
          </p>
          {!!preview.empty_pages.length && (
            <p>Страницы без текста — {preview.empty_pages.join(", ")}</p>
          )}
          {!!preview.items.length && (
            <button
              type="button"
              className="link"
              disabled={busy}
              onClick={() =>
                choose(
                  ids.length === preview.items.length
                    ? []
                    : preview.items.map((m) => m.id),
                )
              }
            >
              {ids.length === preview.items.length
                ? "Снять выделение"
                : "Выбрать все"}
            </button>
          )}
          {preview.items.map((m) => (
            <label key={m.id} className="fragment">
              <input
                type="checkbox"
                disabled={busy}
                checked={ids.includes(m.id)}
                onChange={(e) =>
                  choose(
                    e.target.checked
                      ? [...ids, m.id]
                      : ids.filter((id) => id !== m.id),
                  )
                }
              />
              <span>
                <strong>
                  Страница {m.page}, фрагмент {m.part}
                </strong>
                <br />
                {m.content}
              </span>
            </label>
          ))}
        </>
      )}
      <Notice error={error} />
      <button className="primary" disabled={busy || (!!preview && !ids.length)}>
        {busy
          ? "Обработка…"
          : preview
            ? "Импортировать (" + ids.length + ")"
            : "Предпросмотр"}
      </button>
    </form>
  );
}
function Card({ item: m }: { item: Material }) {
  const formula = m.latex_formula?.trim();
  return (
    <div className="panel">
      <div className="fine">{m.category}</div>
      <Fold title={m.theorem}>
        {formula && (
          <MathText>
            {formula.startsWith("$") ? formula : "$$\n" + formula + "\n$$"}
          </MathText>
        )}
        <MathText>{m.content}</MathText>
        <p className="muted">{m.source}</p>
        {!!m.tags?.length && <p className="fine">{m.tags.join(" · ")}</p>}
      </Fold>
    </div>
  );
}
export default function MaterialsPage() {
  const { health, refresh } = useWorkspace();
  const [text, change] = useState(""),
    [query, search] = useState(""),
    [category, filter] = useState(""),
    [offset, page] = useState(0);
  const [modal, open] = useState<"card" | "pdf">(),
    [info, tell] = useState(""),
    [semantic, find] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => {
      search(text.trim());
      page(0);
    }, 300);
    return () => clearTimeout(timer);
  }, [text]);
  const cats = useData<string[]>("materials/categories");
  const rows = useData<Materials>(
    semantic
      ? null
      : "materials?" +
          new URLSearchParams({
            q: query,
            category,
            limit: "20",
            offset: String(offset),
          }),
  );
  const relevant = useData<Source[]>(
    semantic && query
      ? "materials/search?limit=5&q=" + encodeURIComponent(query)
      : null,
  );
  const done = (n: number) => {
    open(undefined);
    tell("Добавлено материалов — " + n + ".");
    cats.reload();
    rows.reload();
    relevant.reload();
    refresh();
  };
  const disabled = !!health?.read_only;
  return (
    <div className="page stack">
      <div className="row flex-wrap">
        <h1 className="mr-auto">База знаний</h1>
        <button
          className="secondary"
          disabled={disabled}
          onClick={() => open("pdf")}
        >
          <FileUp />
          Импорт PDF
        </button>
        <button
          className="primary"
          disabled={disabled}
          onClick={() => open("card")}
        >
          <Plus />
          Добавить
        </button>
      </div>
      {disabled && (
        <p>
          База открыта только для чтения. Освободите хранилище и перезапустите
          API.
        </p>
      )}
      {info && <p role="status">{info}</p>}
      <div className="row filters">
        <label className="search">
          <Search />
          <input
            placeholder="Поиск по материалам"
            aria-label="Поиск по материалам"
            maxLength={500}
            value={text}
            onChange={(e) => change(e.target.value)}
          />
        </label>
        {!semantic && (
          <select
            value={category}
            aria-label="Категория"
            onChange={(e) => {
              filter(e.target.value);
              page(0);
            }}
          >
            <option value="">Все категории</option>
            {cats.data?.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        )}
      </div>
      <datalist id="categories">
        {cats.data?.map((c) => (
          <option key={c}>{c}</option>
        ))}
      </datalist>
      <label className="row">
        <input
          type="checkbox"
          checked={semantic}
          onChange={(e) => find(e.target.checked)}
        />
        Подобрать до пяти источников по смыслу
      </label>
      <Notice error={cats.error} retry={cats.reload} />
      {semantic ? (
        <>
          <Notice error={relevant.error} retry={relevant.reload} />
          {!query ? (
            <p>Введите вопрос, чтобы подобрать материалы.</p>
          ) : relevant.data ? (
            relevant.data.length ? (
              relevant.data.map((m) => (
                <div className="panel" key={m.id}>
                  <Fold title={m.source}>
                    <MathText>{m.content}</MathText>
                    <p className="fine">{m.origin}</p>
                  </Fold>
                </div>
              ))
            ) : (
              <p>Нет подходящих источников.</p>
            )
          ) : (
            !relevant.error && <Loading />
          )}
        </>
      ) : (
        <>
          <Notice error={rows.error} retry={rows.reload} />
          {rows.data ? (
            <>
              <p className="muted">Найдено материалов — {rows.data.total}</p>
              {rows.data.items.map((m) => (
                <Card key={m.id} item={m} />
              ))}
              {(offset > 0 || rows.data.total > 20) && (
                <div className="row justify-between">
                  <button
                    className="secondary"
                    disabled={!offset}
                    onClick={() => {
                      page(offset - 20);
                      window.scrollTo(0, 0);
                    }}
                  >
                    Назад
                  </button>
                  {offset + 1}–{offset + rows.data.items.length}
                  <button
                    className="secondary"
                    disabled={offset + 20 >= rows.data.total}
                    onClick={() => {
                      page(offset + 20);
                      window.scrollTo(0, 0);
                    }}
                  >
                    Далее
                  </button>
                </div>
              )}
            </>
          ) : (
            !rows.error && <Loading />
          )}
        </>
      )}
      {modal && (
        <Modal
          title={modal === "card" ? "Новый материал" : "Импорт PDF"}
          close={() => open(undefined)}
        >
          <p className="note">
            Добавленные материалы видны всем участникам и могут передаваться
            модели. Не загружайте конфиденциальные данные.
          </p>
          {modal === "card" ? (
            <CardForm done={done} />
          ) : (
            <PdfForm done={done} />
          )}
        </Modal>
      )}
    </div>
  );
}
