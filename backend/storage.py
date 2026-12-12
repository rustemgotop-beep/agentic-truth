"""One private workspace per database. All changes to a run and its events are atomic."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from math import ceil
from pathlib import Path
from threading import RLock
from time import monotonic
from uuid import uuid4


class Missing(Exception):
    pass


class Conflict(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def unpack(row):
    run = dict(row)
    for field in ("result", "metrics", "events"):
        if run[field] is not None:
            run[field] = json.loads(run[field])
    return run


class Store:
    def __init__(self, path):
        self.lock = RLock()
        self.pg = path.startswith(("postgresql://", "postgres://"))
        if self.pg:
            self._dsn = path
            self.db = self._connect()
            self._last_use = monotonic()
        else:
            if path != ":memory:":
                Path(path).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            self.db = sqlite3.connect(path, check_same_thread=False)
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA foreign_keys=ON")
        with self.transaction() as sql:
            sql("""CREATE TABLE IF NOT EXISTS at_materials (
                id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at TEXT NOT NULL)""")
            sql("""CREATE TABLE IF NOT EXISTS at_chats (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
            sql("""CREATE TABLE IF NOT EXISTS at_runs (
                id TEXT PRIMARY KEY, chat_id TEXT NOT NULL REFERENCES at_chats(id) ON DELETE CASCADE,
                query TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL, finished_at TEXT,
                result TEXT, metrics TEXT, error TEXT, events TEXT NOT NULL, verdict TEXT, iteration INTEGER)""")
            sql("CREATE INDEX IF NOT EXISTS at_chat_runs ON at_runs(chat_id, created_at)")
            for row in sql("SELECT * FROM at_runs WHERE status IN ('queued','running')").fetchall():
                self._transition(sql, unpack(row), "failed", error="Сервер был остановлен.")

    def _connect(self):
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(self._dsn, row_factory=dict_row, autocommit=True,
                               prepare_threshold=None, connect_timeout=12)

    def _ready(self):
        # Check idle connections before starting a transaction. Never replay a write.
        if self.pg:
            import psycopg
            if not self.db.closed and monotonic() - self._last_use > 30:
                try:
                    self.db.execute("SELECT 1")
                except psycopg.OperationalError:
                    self.db.close()
            if self.db.closed:
                self.db = self._connect()
            self._last_use = monotonic()
            return self.db.transaction()
        return self.db

    @contextmanager
    def transaction(self):
        with self.lock, self._ready():
            def sql(query, args=()):
                return self.db.execute(query.replace("?", "%s") if self.pg else query, args)
            yield sql

    def materials(self):
        with self.transaction() as sql:
            rows = sql("SELECT payload FROM at_materials ORDER BY created_at, id")
            return [json.loads(row["payload"]) for row in rows]

    def add_materials(self, items):
        with self.transaction() as sql:
            for item in items:
                sql("INSERT INTO at_materials(id,payload,created_at) VALUES(?,?,?)",
                    (item["id"], json.dumps(item, ensure_ascii=False), now()))

    def close(self):
        self.db.close()

    @staticmethod
    def _chat(sql, cid):
        row = sql("SELECT * FROM at_chats WHERE id=?", (cid,)).fetchone()
        if not row:
            raise Missing
        return dict(row)

    def chats(self, limit, offset):
        with self.transaction() as sql:
            rows = sql("SELECT * FROM at_chats ORDER BY updated_at DESC,id LIMIT ? OFFSET ?", (limit, offset))
            return dict(items=[dict(r) for r in rows], total=sql("SELECT count(*) AS n FROM at_chats").fetchone()["n"])

    def conversation(self, cid):
        with self.transaction() as sql:
            chat = self._chat(sql, cid)
            rows = sql("SELECT * FROM at_runs WHERE chat_id=? ORDER BY created_at,id", (cid,))
            return dict(chat, runs=[unpack(r) for r in rows])

    def rename(self, cid, title):
        with self.transaction() as sql:
            sql("UPDATE at_chats SET title=?,updated_at=? WHERE id=?", (title, now(), cid))
            return self._chat(sql, cid)

    def delete(self, cid):
        with self.transaction() as sql:
            self._chat(sql, cid)
            if sql("SELECT id FROM at_runs WHERE chat_id=? AND status IN ('queued','running')", (cid,)).fetchone():
                raise Conflict
            sql("DELETE FROM at_chats WHERE id=?", (cid,))

    @staticmethod
    def _get(sql, rid):
        row = sql("SELECT * FROM at_runs WHERE id=?", (rid,)).fetchone()
        if not row:
            raise Missing
        return unpack(row)

    def get(self, rid):
        with self.transaction() as sql:
            return self._get(sql, rid)

    def create(self, query, chat_id):
        with self.transaction() as sql:
            rid, cid, ts = str(uuid4()), str(chat_id or uuid4()), now()
            if chat_id:
                self._chat(sql, cid)
                sql("UPDATE at_chats SET updated_at=? WHERE id=?", (ts, cid))
            else:
                sql("INSERT INTO at_chats VALUES(?,?,?,?)", (cid, query[:80], ts, ts))
            sql("""INSERT INTO at_runs(id,chat_id,query,status,created_at,events)
                   VALUES(?,?,?,'queued',?,'[]')""", (rid, cid, query, ts))
            return self._get(sql, rid)

    def transition(self, rid, event, **kwargs):
        with self.transaction() as sql:
            return self._transition(sql, self._get(sql, rid), event, **kwargs)

    def _transition(self, sql, run, event, *, data=None, result=None, error=None, metrics=None):
        if run["status"] not in ("queued", "running"):
            return run
        rid = run["id"]
        events = run["events"]
        events.append(dict(id=len(events)+1, event=event, data=dict(run_id=rid, **(data or {}))))
        status = {"started": "running", "step": "running", "done": "completed"}.get(event, event)
        ts = None if status == "running" else now()
        sql("""UPDATE at_runs SET status=?, finished_at=?, events=?, result=?, error=?, metrics=?,
               verdict=?,iteration=? WHERE id=?""",
            (status, ts, json.dumps(events), json.dumps(result, ensure_ascii=False) if result else None, error,
             json.dumps(metrics) if metrics else None, (result or {}).get("verdict"), (result or {}).get("iteration"), rid))
        return self._get(sql, rid)

    def metrics(self):
        with self.transaction() as sql:
            rows = sql("SELECT status,verdict,iteration,metrics FROM at_runs").fetchall()
        statuses, verdicts, latency, tokens = {}, {}, [], []
        calls = revisions = fallbacks = 0
        for row in rows:
            status = row["status"]
            statuses[status] = statuses.get(status, 0) + 1
            if row["verdict"]:
                verdicts[row["verdict"]] = verdicts.get(row["verdict"], 0) + 1
                revisions += max(0, row["iteration"] - 1)
            if row["metrics"]:
                data = json.loads(row["metrics"])
                calls += data["model_calls"]
                latency.append(data["latency_sec"])
                fallbacks += data["retrieval_fallback"]
                if data["tokens"] is not None:
                    tokens.append(data["tokens"])
        return dict(total=len(rows), statuses=statuses, verdicts=verdicts, revisions=revisions,
                    avg_latency_sec=round(sum(latency)/len(latency), 3) if latency else None,
                    p95_sec=sorted(latency)[ceil(.95*len(latency))-1] if latency else None,
                    tokens=sum(tokens) if tokens else None, token_runs=len(tokens),
                    model_calls=calls, retrieval_fallbacks=fallbacks)
