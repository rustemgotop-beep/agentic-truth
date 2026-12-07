# Agentic Truth

**Доказательства под проверкой.** Мультиагентная система для задач математического анализа: ищет релевантные теоремы, строит доказательство, проверяет вычисления и ищет контрпримеры прежде, чем выдать ответ.

`LangGraph` · `GigaChat` · `Qdrant` · `SymPy` · `Streamlit`

## Как это устроено

Основной процесс реализован как граф состояний **LangGraph** в [`main.py`](main.py). Узлы обмениваются общим состоянием из [`core/state.py`](core/state.py); **Prover** подключён к основному графу как отдельный подграф. **Tester** запускает сквозные проверки графа отдельно, а не участвует в обработке каждого запроса.

| Агент | Роль |
| --- | --- |
| **Orchestrator** (`agents/orchestrator/`) | Классифицирует запрос, формирует гипотезы и подзапросы; получает контекст через multi-query RAG из Qdrant. |
| **Prover** (`agents/prover/`) | Декомпозирует условия, проверяет символьные шаги через SymPy, синтезирует доказательство и граф обоснования (Evidence Graph). |
| **Skeptic** (`agents/skeptic/`) | Проверяет слабые места рассуждения и граничные условия, предлагает контрпримеры из каталога. |
| **Judge** (`agents/judge/`) | Сопоставляет доказательство, источники и замечания Skeptic; принимает ответ или направляет его на повторную итерацию. |
| **Tester** (`agents/tester/`) | Прогоняет набор задач через готовый граф, считает метрики и формирует отчёт. |

```mermaid
flowchart LR
    U(["Запрос"]) --> O["Orchestrator<br/>план и подзапросы"]
    O <-->|"поиск источников"| Q[("Qdrant<br/>корпус теорем")]

    subgraph P["Prover · подграф LangGraph"]
        direction LR
        D["Условия"] --> V["SymPy-аудит"] --> S["Доказательство<br/>и Evidence Graph"]
    end

    O --> D
    S --> K["Skeptic<br/>критика и контрпримеры"]
    K --> J{"Judge<br/>вердикт"}
    J -->|"REVISE · повторная попытка"| O
    J -->|"ACCEPT · завершение"| A(["Ответ"])
    A -.-> UI["Streamlit / CLI"]
    T["Tester<br/>бенчмарк и метрики"] -.->|"запускает граф на наборе задач"| O

    classDef agent fill:#e8f1ff,stroke:#4779c8,color:#162d50
    classDef data fill:#e5f6ef,stroke:#389c75,color:#163d2d
    class O,D,V,S,K,J,T agent
    class Q,A data
```

**Технологии.** GigaChat служит языковым бэкендом агентов; без `GIGACHAT_CREDENTIALS` предусмотрены локальные аналитические fallback-сценарии для демонстрации и тестов. Qdrant работает в локальном embedded-режиме (`qdrant_db/`), индексируя `data/theorems.json`; для поиска используются символьные TF-IDF-векторы. SymPy используется в модуле `tools/sympy_verifier.py` для проверки подходящих символьных вычислений. Такой аудит не заменяет полного формального доказательства.

## Быстрый старт

Нужен Python и доступ к пакетам из [`requirements.txt`](requirements.txt). Из корня проекта:

**Linux / macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

**Windows (PowerShell)**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Откройте `.env` и укажите параметры GigaChat (не публикуйте файл и ключи):

```dotenv
GIGACHAT_CREDENTIALS=<ваш_ключ_авторизации>
GIGACHAT_SCOPE=GIGACHAT_API_PERS
GIGACHAT_MODEL=GigaChat
TAVILY_API_KEY=
```

Для подключения GigaChat задайте ключ и область доступа `GIGACHAT_SCOPE` (по умолчанию `GIGACHAT_API_PERS`). Клиент проверяет сертификаты TLS. Для работы без внешних запросов оставьте оба ключа пустыми. При подключении модели запрос и выбранные материалы передаются провайдеру.

## Как читать результат

Судья принимает ответ (`ACCEPT`), отклоняет утверждение (`REJECT`) или запрашивает доработку (`REVISE`). При нехватке данных или нерешённых замечаниях после двух попыток граф возвращает `INCONCLUSIVE`. В учебном режиме доступны локальные разборы и вычисления, судья воздерживается от оценки.

SymPy выполняет отдельное выражение в дочернем процессе с ограничением времени. Ребро `cited_in` показывает явную ссылку на материал в шаге. Применимость ссылки и строгость доказательства требуют проверки.

## База знаний

В корпусе 46 материалов, включая шесть учебных заметок проекта. При запуске приложение обновляет индекс и переносит пользовательские записи прежнего формата в `qdrant_db/user_theorems.json`. Сохраняйте этот файл при резервном копировании. Переменная `QDRANT_PATH` задаёт другой каталог или временное хранилище `:memory:`.

После активации окружения запустите интерфейс или консольный пример:

```bash
streamlit run app.py
# либо:
python main.py
```

В Linux / macOS для интерфейса также доступен `./run.sh`. Streamlit обычно открывается по адресу `http://localhost:8501`. Локальный индекс Qdrant создаётся при первом обращении к базе; отдельный сервер Qdrant не нужен.

## Проверка

```bash
python -m unittest discover -s tests -t . -v
python -m tests.test_retrieval_quality
```

Для сквозного бенчмарка откройте соответствующую вкладку в Streamlit: [`agents/tester/`](agents/tester/) содержит набор задач, вычисление метрик и генерацию отчёта.

## Структура

```text
main.py               сборка и запуск графа LangGraph
app.py                веб-интерфейс Streamlit
agents/               Orchestrator, Prover, Skeptic, Judge, Tester
core/                 состояние графа, конфигурация, клиент GigaChat
rag/                  корпус, retrieval и локальное хранилище Qdrant
tools/                проверка символьных шагов через SymPy
tests/                автоматические тесты
.env.example          шаблон переменных окружения
```
