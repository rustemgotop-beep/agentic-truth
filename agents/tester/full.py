"""Полный граф с сохранением каждой задачи и изолированным корпусом."""
import argparse
import hashlib
import json
import logging
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if os.getenv("QDRANT_PATH") != ":memory:":
        parser.error("Перед запуском установите QDRANT_PATH=:memory:")
    if args.live and any(os.environ.get(k) != "false" for k in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2")):
        parser.error("Отключите трассировку до запуска")
    logging.disable(logging.WARNING)
    from agents.tester.agent import TesterAgent
    from agents.tester.suite import FULL_CASES
    from core.config import config
    from main import graph
    if config.tavily_api_key or bool(config.gigachat_credentials) != args.live:
        parser.error("Отключите Tavily и проверьте режим GigaChat")
    tester = TesterAgent(graph)
    root = Path(__file__).resolve().parents[2]
    paths = [root / "main.py"] + [p for d in ("agents", "core", "rag", "tools") for p in (root/d).rglob("*.py")]
    digest = hashlib.sha256(b"".join(p.read_bytes() for p in sorted(paths))).hexdigest()
    meta = dict(model=config.gigachat_model if args.live else None, retrieval="hybrid", source_hash=digest)
    rows = []
    if args.output.exists():
        saved = json.loads(args.output.read_text())
        if saved["meta"] != meta:
            parser.error("Для другой конфигурации нужен новый файл")
        rows = saved["results"]
    # Чередование категорий сохраняет представительность при обрыве связи.
    cases = sorted(FULL_CASES, key=lambda x: int(x["id"].split("-")[-1]))
    if [r["id"] for r in rows] != [c["id"] for c in cases[:len(rows)]]:
        parser.error("Порядок задач изменился")
    for case in cases[len(rows):]:
        row = tester.run_benchmark(cases=[case])["results"][0]
        rows.append(row)
        tmp = args.output.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(meta=meta, results=rows, metrics=tester.evaluate_metrics(rows)),
                                  ensure_ascii=False, indent=2))
        tmp.replace(args.output)
        print(len(rows), row["id"], row["verdict"], row["decision_code"], row["tokens"], row["latency_sec"], flush=True)
        if args.live and len(rows) >= 3 and all(r["model_calls"] and not r["tokens"] and
                not r["proof_available"] for r in rows[-3:]):
            raise SystemExit("Три запуска подряд без подтверждённого ответа модели")


if __name__ == "__main__":
    main()
