"""Bounded local execution. A browser disconnect never restarts a graph."""
import logging
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from time import perf_counter

from agents.tester.benchmark import Usage
from backend.schemas import Result
from backend.storage import Missing
from rag.semantic import available

AGENTS = {
    "coordinator": "Orchestrator", "clarify": "Orchestrator", "revision": "Orchestrator",
    "skeptic": "Skeptic", "verifier": "Judge", "formal_decision": "Judge",
}


class Busy(Exception):
    pass


def retrieval():
    return "fusion" if available("e5") else "hybrid"


class Runner:
    def __init__(self, store, graph, capacity=8):
        self.store, self.graph = store, graph
        self.slots = BoundedSemaphore(capacity)
        # One model request chain at a time for the shared GigaChat account.
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="proof")

    def start(self, query, chat_id):
        if not self.slots.acquire(blocking=False):
            raise Busy
        try:
            run = self.store.create(query, chat_id)
            self.pool.submit(self._execute, run["id"])
            return run
        except Exception:
            self.slots.release()
            raise

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)

    def _execute(self, rid):
        try:
            run = self.store.transition(rid, "started")
            if run["status"] != "running":
                return
            usage, start = Usage(), perf_counter()
            mode = retrieval()
            state = {"query": run["query"], "retrieval": mode}
            iteration = 1
            stream = self.graph.stream(state.copy(), config={"callbacks": [usage]},
                                       stream_mode="updates", subgraphs=True)
            for ns, updates in stream:
                for node, change in updates.items():
                    if node.startswith("__") or not isinstance(change, dict):
                        continue
                    if not ns:
                        state.update(change)
                        iteration = state.get("iteration", iteration)
                    data = dict(node=node, agent=AGENTS.get(node, "Prover"), iteration=iteration)
                    if node == "verifier":
                        data.update({k: change[k] for k in ("verdict", "decision_reason", "decision_code",
                                    "repair_ids", "route", "round_limit") if k in change})
                    if self.store.transition(rid, "step", data=data)["status"] != "running":
                        return
            for key in ("proof", "plan"):
                if not state.get(key):
                    state[key] = None
            result = Result.model_validate(state).model_dump(mode="json", by_alias=True)
            metrics = dict(latency_sec=round(perf_counter()-start, 3), model_calls=usage.calls,
                           tokens=usage.tokens if usage.calls and usage.calls == usage.measured else None,
                           retrieval=mode if state.get("retrieved_chunks") else "none",
                           retrieval_fallback=any("резервный TF-IDF" in c["origin"] for c in result["retrieved_chunks"]))
            self.store.transition(rid, "done", result=result, metrics=metrics)
        except Missing:
            return  # Cancelled run already removed by user.
        except Exception as exc:
            logging.getLogger(__name__).error("Run %s failed (%s)", rid, type(exc).__name__)
            self.store.transition(rid, "failed", error="Не удалось завершить проверку.")
        finally:
            self.slots.release()
