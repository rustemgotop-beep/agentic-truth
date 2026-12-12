import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch
from uuid import uuid4

import tests
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.storage import Store
from rag.qdrant_store import QdrantMathStore
from tests.test_pdf import sample

API = "/api/v1"


class ApiTests(unittest.TestCase):
    def client(self, workflow=None, token="", database=":memory:"):
        client = TestClient(create_app(database=database, workflow=workflow, token=token),
                            base_url="http://127.0.0.1:8000", client=("127.0.0.1", 50000))
        client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        return client

    def test_contract(self):
        import json
        expected = json.loads((Path(__file__).resolve().parents[1]/"docs/openapi.json").read_text())
        current = self.client().get("/openapi.json").json()
        self.assertEqual(current["paths"].keys(), expected["paths"].keys())
        for name in ("Run", "Result", "Chat", "Material", "Metrics"):
            self.assertEqual(current["components"]["schemas"][name]["properties"].keys(),
                             expected["components"]["schemas"][name]["properties"].keys())

    def test_graph_history_and_replay(self):
        c = self.client()
        response = c.post(API+"/runs", json={"query": "Докажи теорему Ролля"})
        self.assertEqual(response.status_code, 202)
        run = response.json()
        url = API+"/runs/"+run["id"]
        stream = c.get(url+"/events")
        self.assertIn("text/event-stream", stream.headers["content-type"])
        self.assertIn("event: started", stream.text)
        self.assertIn('"agent": "Prover"', stream.text)
        self.assertIn("event: done", stream.text)
        replay = c.get(url+"/events", headers={"Last-Event-ID": "1"})
        self.assertNotIn("event: started", replay.text)
        self.assertIn("event: done", replay.text)
        self.assertEqual(c.get(url+"/events?after=999").status_code, 422)
        done = c.get(url).json()
        self.assertEqual(done["status"], "completed")
        self.assertEqual(done["metrics"]["model_calls"], 0)
        self.assertTrue(done["result"]["proof_unavailable"])
        self.assertIn("from", done["result"]["proof_graph"]["edges"][0])
        self.assertEqual(c.post(url+"/cancel").json()["status"], "completed")
        chat = API+"/chats/"+run["chat_id"]
        self.assertEqual(c.patch(chat, json={"title": "  Новый  "}).json()["title"], "Новый")
        second = c.post(API+"/runs", json={"query": "Lean: x/0=1", "chat_id": run["chat_id"]}).json()
        c.get(API+"/runs/"+second["id"]+"/events")
        self.assertEqual(len(c.get(chat).json()["runs"]), 2)
        self.assertEqual(c.get(API+"/chats").json()["total"], 1)
        self.assertEqual(c.get(API+"/metrics").json()["verdicts"], {"INCONCLUSIVE": 2})
        self.assertEqual(c.delete(chat).status_code, 204)
        self.assertEqual(c.get(url).status_code, 404)
        self.assertEqual(c.get(chat).status_code, 404)

    def test_structured_run_on_real_graph_with_stubbed_provider(self):
        from contextlib import ExitStack
        from langchain_core.runnables import RunnableLambda
        from tests.samples import PLAN, draft
        replies = iter([PLAN, draft(dict(expression="sp.diff(x**2,x)", expected="2*x", domain="R"))])
        responses = {
            "orchestrator": lambda _: '{"task_type":"verify_identity","sub_queries":[],"hypotheses":[]}',
            "prover": lambda _: next(replies),
            "skeptic": lambda _: '{"assessment":"ACCEPT","checked_steps":["s1"],"findings":[],"summary":"OK"}',
            "judge": lambda _: '{"verdict":"ACCEPT","confidence_score":0.95,"review_summary":"OK"}',
        }
        with ExitStack() as stack:
            for role, respond in responses.items():
                stack.enter_context(patch(f"agents.{role}.agent.get_gigachat_llm", return_value=RunnableLambda(respond)))
            c = self.client()
            row = c.post(API+"/runs", json={"query": "Производная x²"}).json()
            path = API+"/runs/"+row["id"]
            self.assertIn("event: done", c.get(path+"/events").text)
            result = c.get(path).json()["result"]
        self.assertEqual(result["verdict"], "ACCEPT")
        self.assertEqual(result["history"][0]["checks"][0]["status"], "matched")
        self.assertEqual(result["proof"]["steps"][0]["calculation"]["expected"], "2*x")

    def test_validation_auth_and_cors(self):
        c = self.client()
        for data in ({"query": " "}, {"query": "a", "verdict": "ACCEPT"}, {"query": "x"*20001}):
            self.assertEqual(c.post(API+"/runs", json=data).status_code, 422)
        self.assertEqual(c.post(API+"/runs", json={"query": "a", "chat_id": str(uuid4())}).status_code, 404)
        self.assertEqual(c.get(API+"/health", headers={"Origin": "https://invalid.example"}).status_code, 403)
        self.assertEqual(c.get(API+"/health", headers={"Host": "invalid.example"}).status_code, 403)
        self.assertEqual(c.get(API+"/health", headers={"Origin": "http://localhost:3000"}).headers[
            "access-control-allow-origin"], "http://localhost:3000")
        secured = self.client(token="test")
        self.assertEqual(secured.get(API+"/health").status_code, 401)
        self.assertEqual(secured.get(API+"/health", headers={"Authorization": "Bearer test"}).status_code, 200)

    def test_cancel_during_step_and_capacity(self):
        started, release = Event(), Event()

        class Slow:
            def stream(self, *args, **kwargs):
                started.set()
                release.wait(timeout=5)
                yield (), {"clarify": {"task_type": "clarify", "final_answer": "?", "verdict": "INCONCLUSIVE"}}

        c = self.client(Slow())
        self.addCleanup(release.set)
        rows = [c.post(API+"/runs", json={"query": "q"}).json() for _ in range(8)]
        self.assertTrue(started.wait(timeout=2))
        self.assertEqual(c.post(API+"/runs", json={"query": "q"}).status_code, 429)
        self.assertEqual(c.delete(API+"/chats/"+rows[0]["chat_id"]).status_code, 409)
        for row in rows:
            self.assertEqual(c.post(API+"/runs/"+row["id"]+"/cancel").json()["status"], "cancelled")
        release.set()
        self.assertEqual(c.get(API+"/metrics").json()["statuses"], {"cancelled": 8})
        self.assertIn("event: cancelled", c.get(API+"/runs/"+rows[0]["id"]+"/events").text)

    def test_failure_does_not_expose_exception(self):
        class Broken:
            def stream(self, *args, **kwargs):
                raise ValueError("private message")
        c = self.client(Broken())
        url = API+"/runs/"+c.post(API+"/runs", json={"query": "example"}).json()["id"]
        self.assertIn("event: failed", c.get(url+"/events").text)
        self.assertNotIn("private message", c.get(url).text)

    def test_restart(self):
        with TemporaryDirectory() as root:
            path = str(Path(root)/"test.db")
            store = Store(path)
            run = store.create("interrupted", None)
            store.close()
            store = Store(path)
            try:
                self.assertEqual(store.get(run["id"])["status"], "failed")
            finally:
                store.close()

    def test_materials_pdf_and_reports(self):
        db = QdrantMathStore(":memory:")
        self.addCleanup(db.close)
        c = self.client()
        with patch("backend.app.qdrant_store", db), patch("rag.retriever.qdrant_store", db):
            self.assertEqual(c.get(API+"/materials?limit=1").json()["total"], db.count())
            self.assertEqual(c.get(API+"/materials/categories").status_code, 200)
            card = dict(theorem="Пример", content="Тест", source="Лекция", category="Проверка")
            self.assertEqual(c.post(API+"/materials", json=card).status_code, 201)
            self.assertEqual(c.get(API+"/materials", params={"category": "Проверка"}).json()["total"], 1)
            self.assertTrue(c.get(API+"/materials/search", params={"q": "Теорема Ролля"}).json())
            files = {"file": ("paper.pdf", sample(), "application/pdf")}
            data = c.post(API+"/pdf/preview", files=files).json()
            self.assertEqual(data["empty_pages"], [1])
            self.assertEqual(c.post(API+"/pdf/import", files=files, data={"selected_ids": "wrong"}).status_code, 422)
            for count in (1, 0):
                r = c.post(API+"/pdf/import", files=files, data={"selected_ids": data["items"][0]["id"]})
                self.assertEqual(r.json()["added"], count)
            reports = c.get(API+"/reports")
            self.assertEqual(reports.status_code, 200)
            expected = (Path(__file__).resolve().parents[1] / "reports/five-agents.md").read_text()
            self.assertEqual(reports.json()["five_agents_markdown"], expected)
            self.assertIn("/api/v1/runs", c.get("/openapi.json").json()["paths"])

    @unittest.skipUnless(os.getenv("AT_TEST_POSTGRES"), "Отдельный тестовый PostgreSQL не настроен")
    def test_postgres(self):
        c = self.client(database=os.environ["AT_TEST_POSTGRES"])
        row = c.post(API+"/runs", json={"query": "Lean: 3+7=10"}).json()
        self.assertIn("event: done", c.get(API+"/runs/"+row["id"]+"/events").text)
        chat = API+"/chats/"+row["chat_id"]
        self.assertEqual(c.get(chat).json()["runs"][0]["status"], "completed")
        self.assertEqual(c.delete(chat).status_code, 204)
