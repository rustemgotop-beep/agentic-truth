"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  useEffect,
  useRef,
  useState,
  createContext,
  useContext,
  type ReactNode,
} from "react";
import {
  PanelLeft,
  Plus,
  Search,
  X,
  BookOpen,
  ChartNoAxesColumn,
  NotebookPen,
  Sun,
  Moon,
  CircleHelp,
  Ellipsis,
  Pencil,
  Trash2,
  Keyboard,
  ChevronRight,
  MessageSquare,
  History,
} from "lucide-react";
import { api, errorText, useData } from "../lib/api";
import type { Chat, Chats, Health } from "../lib/schema";
import { Modal, Notice } from "./ui";

const Workspace = createContext({
  refresh: () => {},
  reset: 0,
  title: undefined as string | undefined,
  health: undefined as Health | undefined,
});
export const useWorkspace = () => useContext(Workspace);
const links = [
  ["/", "Тетрадь", NotebookPen],
  ["/materials", "База знаний", BookOpen],
  ["/analytics", "Аналитика", ChartNoAxesColumn],
] as const;

function Brand() {
  return (
    <span className="brand">
      <svg width="35" height="36" viewBox="0 0 36 38" aria-hidden="true">
        <path
          d="M5 5 29 1Q32 0 32 4V30L9 36Q4 37 4 32V9Z"
          fill="var(--accent)"
        />
        <path
          d="M32 29 9 34Q4 34 7 31L32 26"
          stroke="var(--side)"
          strokeWidth="2"
          fill="none"
        />
        <path
          d="M24 7C15 2 22 29 12 24M12 24l1-2M24 7l-1 2"
          fill="none"
          stroke="#fff9eb"
          strokeWidth="2.2"
          strokeLinecap="round"
        />
      </svg>
      Agentic Truth
    </span>
  );
}

export default function Shell({ children }: { children: ReactNode }) {
  const path = usePathname(),
    router = useRouter();
  const [compact, collapse] = useState(false),
    [open, drawer] = useState(false),
    [help, showHelp] = useState(false);
  const [dark, theme] = useState(false),
    [filter, search] = useState<string | null>(null);
  const [offset, page] = useState(0),
    [version, bump] = useState(0),
    [reset, clear] = useState(0);
  const chats = useData<Chats>("chats?limit=30&offset=" + offset, version);
  const health = useData<Health>("health", version);
  const [selected, select] = useState<Chat>(),
    [action, choose] = useState<"menu" | "rename" | "delete">("menu");
  const [error, warn] = useState(""),
    [busy, setBusy] = useState(false);
  const aside = useRef<HTMLElement>(null);
  const current =
    links.find(([url]) => path === url) ??
    (path === "/reports" ? links[2] : links[0]);
  const active = chats.data?.items.find((c) => path === "/chats/" + c.id);
  function refresh() {
    page(0);
    bump((v) => v + 1);
  }
  function newChat() {
    drawer(false);
    clear((x) => x + 1);
    router.push("/");
  }
  function toggleTheme() {
    const name = dark ? "light" : "dark";
    theme(!dark);
    document.documentElement.dataset.theme = name;
    try {
      localStorage.theme = name;
    } catch {}
  }
  useEffect(() => {
    theme(document.documentElement.dataset.theme === "dark");
  }, []);
  useEffect(() => {
    drawer(false);
  }, [path]);
  useEffect(() => {
    if (!open) return;
    aside.current?.querySelector("button")?.focus();
    const media = matchMedia("(max-width: 800px)");
    const reset = () => drawer(false);
    media.addEventListener("change", reset);
    return () => media.removeEventListener("change", reset);
  }, [open]);
  useEffect(() => {
    const keys = (event: KeyboardEvent) => {
      if (document.querySelector("dialog[open]")) return;
      if (event.key === "Escape") drawer(false);
      if (
        event.key === "?" &&
        !/INPUT|TEXTAREA/.test((event.target as HTMLElement).tagName)
      )
        showHelp(true);
      if (
        (event.ctrlKey || event.metaKey) &&
        event.shiftKey &&
        event.code === "KeyO"
      ) {
        event.preventDefault();
        newChat();
      }
    };
    window.addEventListener("keydown", keys);
    return () => window.removeEventListener("keydown", keys);
  });
  async function edit(title?: string) {
    if (!selected || busy) return;
    setBusy(true);
    warn("");
    try {
      await api(
        "chats/" + selected.id,
        title ? "PATCH" : "DELETE",
        title ? { title } : undefined,
      );
      if (!title && path === "/chats/" + selected.id) newChat();
      refresh();
      select(undefined);
    } catch (e) {
      warn(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Workspace.Provider
      value={{ refresh, reset, title: active?.title, health: health.data }}
    >
      <div
        className={
          "shell " + (compact ? "compact " : "") + (open ? "drawer" : "")
        }
      >
        {open && (
          <button
            className="scrim"
            aria-label="Скрыть меню"
            onClick={() => drawer(false)}
          />
        )}
        <aside id="navigation" ref={aside}>
          <div className="row brandline">
            <Link href="/" onClick={() => drawer(false)}>
              <Brand />
            </Link>
            <button
              className="icon mobile ml-auto"
              onClick={() => drawer(false)}
              aria-label="Закрыть меню"
            >
              <X />
            </button>
          </div>
          <button
            className="new row"
            title="Ctrl / ⌘ + Shift + O"
            onClick={newChat}
          >
            <Plus />
            Новый диалог<kbd className="ml-auto">⇧ ⌘ O</kbd>
          </button>
          <nav>
            {links.map(([href, name, Icon]) => (
              <Link
                aria-current={current[0] === href ? "page" : undefined}
                className={"row nav " + (current[0] === href ? "selected" : "")}
                key={href}
                href={href}
                onClick={() => drawer(false)}
              >
                <Icon />
                {name}
              </Link>
            ))}
          </nav>
          <div className="history row">
            {filter === null ? (
              <>
                <span>История</span>
                <button
                  aria-label="Поиск по истории"
                  onClick={() => search("")}
                  className="icon ml-auto"
                >
                  <Search size={16} />
                </button>
              </>
            ) : (
              <>
                <input
                  aria-label="Название диалога"
                  placeholder="Поиск на странице"
                  autoFocus
                  value={filter}
                  onChange={(e) => search(e.target.value)}
                />
                <button
                  className="icon"
                  aria-label="Закрыть поиск"
                  onClick={() => search(null)}
                >
                  <X />
                </button>
              </>
            )}
          </div>
          <section className="chatlist">
            {chats.error ? (
              <button
                className="historyEmpty"
                title={chats.error}
                onClick={() => {
                  chats.reload();
                  health.reload();
                }}
              >
                <History />
                История недоступна<span className="link">Обновить</span>
              </button>
            ) : (
              chats.data && (
                <>
                  {!chats.data.total && (
                    <div className="historyEmpty">
                      <MessageSquare />
                      Здесь появятся
                      <br />
                      ваши диалоги
                    </div>
                  )}
                  {chats.data.items
                    .filter((c) =>
                      c.title
                        .toLowerCase()
                        .includes(filter?.toLowerCase() || ""),
                    )
                    .map((c) => (
                      <div
                        key={c.id}
                        className={
                          "row chatlink " +
                          (active?.id === c.id ? "active" : "")
                        }
                      >
                        <Link
                          className="truncate flex-1"
                          title={c.title}
                          onClick={() => drawer(false)}
                          href={"/chats/" + c.id}
                        >
                          {c.title}
                        </Link>
                        <button
                          aria-label={"Действия с диалогом " + c.title}
                          className="icon"
                          onClick={() => {
                            select(c);
                            choose("menu");
                            warn("");
                          }}
                        >
                          <Ellipsis size={17} />
                        </button>
                      </div>
                    ))}
                  {filter &&
                    !chats.data.items.some((c) =>
                      c.title.toLowerCase().includes(filter.toLowerCase()),
                    ) && <p className="muted">Совпадений нет</p>}
                  <div className="row justify-between">
                    {offset > 0 && (
                      <button
                        className="link"
                        onClick={() => page(offset - 30)}
                      >
                        Новее
                      </button>
                    )}
                    {offset + 30 < chats.data.total && (
                      <button
                        className="link ml-auto"
                        onClick={() => page(offset + 30)}
                      >
                        Старше
                      </button>
                    )}
                  </div>
                </>
              )
            )}
          </section>
          <div className="sidefoot">
            <button className="row nav" onClick={() => showHelp(true)}>
              <CircleHelp />
              Как это работает
            </button>
            <button className="row nav" onClick={toggleTheme}>
              {dark ? <Sun /> : <Moon />}
              {dark ? "Светлая" : "Тёмная"} тема
            </button>
          </div>
        </aside>
        <div className="work" inert={open}>
          <header className="row">
            <button
              className="icon"
              aria-label="Боковая панель"
              aria-controls="navigation"
              onClick={() =>
                matchMedia("(max-width: 800px)").matches
                  ? drawer(true)
                  : collapse(!compact)
              }
            >
              <PanelLeft />
            </button>
            <span className="separator" />
            <span className="crumb">{current[1]}</span>
            {current === links[0] && (
              <>
                <ChevronRight size={14} className="muted" />
                <span className="truncate muted">
                  {path === "/" ? "Новый диалог" : active?.title || "Диалог"}
                </span>
              </>
            )}
            <div className="row ml-auto shrink-0">
              <button
                className="online"
                title={
                  health.error || health.data?.model || "Проверить подключение"
                }
                onClick={refresh}
              >
                <i className={health.data ? "ok" : health.error ? "bad" : ""} />
                {health.data
                  ? "Сервер доступен"
                  : health.error
                    ? "Нет связи"
                    : "Подключение"}
              </button>
              <button
                className="icon"
                title="Горячие клавиши"
                aria-label="Горячие клавиши"
                onClick={() => showHelp(true)}
              >
                <Keyboard />
              </button>
            </div>
          </header>
          <main>{children}</main>
        </div>
      </div>
      {selected && (
        <Modal
          title={
            action === "rename"
              ? "Переименовать диалог"
              : action === "delete"
                ? "Удалить диалог?"
                : "Диалог"
          }
          close={() => {
            if (!busy) select(undefined);
          }}
        >
          {action === "menu" ? (
            <>
              <p>{selected.title}</p>
              <button className="secondary" onClick={() => choose("rename")}>
                <Pencil />
                Переименовать
              </button>
              <button
                className="secondary danger"
                onClick={() => choose("delete")}
              >
                <Trash2 />
                Удалить
              </button>
            </>
          ) : action === "rename" ? (
            <form
              className="stack"
              onSubmit={(e) => {
                e.preventDefault();
                const title = String(
                  new FormData(e.currentTarget).get("title"),
                ).trim();
                if (title) edit(title);
                else warn("Введите название.");
              }}
            >
              <input
                autoFocus
                aria-label="Новое название"
                required
                name="title"
                defaultValue={selected.title}
                maxLength={120}
              />
              <button className="primary" disabled={busy}>
                Сохранить
              </button>
            </form>
          ) : (
            <>
              <p>
                «{selected.title}» и все его решения будут удалены без
                возможности восстановления.
              </p>
              <div className="row">
                <button
                  className="secondary"
                  disabled={busy}
                  onClick={() => select(undefined)}
                >
                  Отмена
                </button>
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => edit()}
                >
                  Удалить
                </button>
              </div>
            </>
          )}
          <Notice error={error} />
        </Modal>
      )}
      {help && (
        <Modal title="Как работает тетрадь" close={() => showHelp(false)}>
          <p>
            Координатор разбирает задачу и подбирает материалы. Доказатель
            строит решение, Скептик ищет ошибки, Судья выносит вердикт. Тестер
            оценивает систему в экспериментах.
          </p>
          <p>
            Каждый вопрос запускается отдельно. Чтобы уточнить задачу, нажмите
            «Вставить условие» у прошлого вопроса. Проверяйте выводы по
            источникам.
          </p>
          <p>
            Оформляйте формулы в LaTeX между $…$ или $$…$$. Для автономной
            проверки введите <code>Lean: 2+3*4=14</code>.
          </p>
          <p>
            Остановка не прерывает уже отправленный запрос к модели. Все
            пользователи пространства видят общую историю.
          </p>
          <div className="stack">
            {[
              ["Ctrl / ⌘ + Enter", "Решить"],
              ["Ctrl / ⌘ + Shift + O", "Новый диалог"],
              ["?", "Справка"],
              ["Esc", "Закрыть окно"],
            ].map(([key, label]) => (
              <div key={key} className="row justify-between">
                {label}
                <kbd>{key}</kbd>
              </div>
            ))}
          </div>
        </Modal>
      )}
    </Workspace.Provider>
  );
}
