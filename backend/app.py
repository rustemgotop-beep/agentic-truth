import asyncio
import json
import os
from contextlib import asynccontextmanager, nullcontext
from hmac import compare_digest
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool

from backend import schemas as s
from backend.runner import Busy, Runner, retrieval
from backend.storage import Conflict, Missing, Store
from core.config import config
from main import graph
from rag.pdf import extract_pdf
from rag.qdrant_store import qdrant_store
from rag.retriever import retrieve_multi_query_knowledge
from tools.lean_verifier import binary

ROOT = Path(__file__).resolve().parents[1]
router = APIRouter(prefix="/api/v1")


@router.get("/health")
def health() -> s.Health:
    return dict(status="ok", model=config.gigachat_model, model_configured=bool(config.gigachat_credentials),
                lean_available=bool(binary()), materials=qdrant_store.count(),
                read_only=qdrant_store.read_only, retrieval=retrieval())


@router.post("/runs", status_code=202)
def start(body: s.Start, request: Request) -> s.Run:
    return request.app.state.runner.start(body.query, body.chat_id)


@router.get("/runs/{rid}")
def get_run(rid: UUID, request: Request) -> s.Run:
    return request.app.state.store.get(str(rid))


@router.post("/runs/{rid}/cancel")
def cancel(rid: UUID, request: Request) -> s.Run:
    return request.app.state.store.transition(str(rid), "cancelled")


@router.get("/runs/{rid}/events", response_class=StreamingResponse,
            responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}})
async def events(rid: UUID, request: Request, last_event_id: int = Header(0, ge=0), after: int = Query(0, ge=0)):
    store = request.app.state.store
    first = await run_in_threadpool(store.get, str(rid))
    cursor = max(last_event_id, after)
    if cursor > len(first["events"]):
        raise HTTPException(422, "Неизвестный номер события.")

    async def stream():
        current = first
        index = cursor
        ticks = 0
        yield ": connected\n\n"
        while True:
            for entry in current["events"][index:]:
                index = entry["id"]
                payload = json.dumps(entry["data"], ensure_ascii=False)
                yield f"id: {index}\nevent: {entry['event']}\ndata: {payload}\n\n"
            if current["status"] not in ("queued", "running") or await request.is_disconnected():
                break
            await asyncio.sleep(.35)
            ticks += 1
            if ticks % 30 == 0:
                yield ": keepalive\n\n"
            try:
                current = await run_in_threadpool(store.get, str(rid))
            except Missing:
                yield f'event: cancelled\ndata: {json.dumps({"run_id": str(rid)})}\n\n'
                break

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})


@router.get("/chats")
def chats(request: Request, limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0)) -> s.Chats:
    return request.app.state.store.chats(limit, offset)


@router.get("/chats/{cid}")
def chat(cid: UUID, request: Request) -> s.Conversation:
    return request.app.state.store.conversation(str(cid))


@router.patch("/chats/{cid}")
def rename(cid: UUID, body: s.Title, request: Request) -> s.Chat:
    return request.app.state.store.rename(str(cid), body.title)


@router.delete("/chats/{cid}", status_code=204)
def delete(cid: UUID, request: Request):
    request.app.state.store.delete(str(cid))


@router.get("/metrics")
def metrics(request: Request) -> s.Metrics:
    return request.app.state.store.metrics()


@router.get("/reports")
def reports() -> s.Reports:
    folder = ROOT / "reports"
    audit = folder / "five-agents.md"
    return dict(five_agents_markdown=audit.read_text(encoding="utf-8") if audit.is_file() else "",
                models=json.loads((folder/"models.json").read_text(encoding="utf-8")),
                retrieval_markdown=(folder/"retrieval-v1.1.md").read_text(encoding="utf-8"),
                offline_markdown=(folder/"offline.md").read_text(encoding="utf-8"))


@router.get("/materials/categories")
def categories() -> list[str]:
    return sorted(qdrant_store.get_categories())


@router.get("/materials")
def materials(q: str = Query("", max_length=500), category: str = Query("", max_length=120),
              limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)) -> s.Materials:
    rows = qdrant_store.list_theorems()
    if category:
        rows = [r for r in rows if r.get("category") == category]
    if q.strip():
        term = q.strip().casefold()
        rows = [r for r in rows if term in " ".join(str(r.get(k, "")) for k in
                ("theorem", "content", "source", "tags", "latex_formula")).casefold()]
    return dict(total=len(rows), items=rows[offset:offset+limit])


@router.get("/materials/search")
def search(q: str = Query(min_length=1, max_length=2000), limit: int = Query(5, ge=1, le=8)) -> list[s.Source]:
    if not q.strip():
        raise HTTPException(422, "Введите запрос.")
    return retrieve_multi_query_knowledge([q], max_total_chunks=limit, mode=retrieval(), local_only=True)[1]


def writable():
    if qdrant_store.read_only:
        raise HTTPException(409, "Хранилище открыто другим процессом.")


@router.post("/materials", status_code=201)
def add(body: s.NewMaterial) -> s.Material:
    writable()
    item = dict(body.model_dump(), id=f"custom_{uuid4().hex}")
    if not qdrant_store.add_theorem(item):
        raise HTTPException(409, "Не удалось добавить материал.")
    return item


def preview(file: UploadFile, first: int, last: int):
    try:
        return extract_pdf(file.file.read(20*1024**2+1), file.filename or "document.pdf", first, last)
    except ValueError as exc:
        raise HTTPException(422, "Проверьте PDF, диапазон страниц и отсутствие шифрования.") from exc


@router.post("/pdf/preview")
def pdf_preview(file: UploadFile = File(), first: int = Form(1, ge=1), last: int = Form(10, ge=1)) -> s.Preview:
    return preview(file, first, last)


@router.post("/pdf/import")
def pdf_import(file: UploadFile = File(), selected_ids: list[str] = Form(...),
               first: int = Form(1, ge=1), last: int = Form(10, ge=1)) -> s.Added:
    writable()
    items = {r["id"]: r for r in preview(file, first, last)["items"]}
    if not selected_ids or not set(selected_ids).issubset(items):
        raise HTTPException(422, "Выберите фрагменты из предпросмотра этого файла.")
    return dict(added=qdrant_store.add_many([items[key] for key in selected_ids]))


def create_app(database=None, workflow=None, token=None):
    @asynccontextmanager
    async def lifespan(app):
        store = Store(database or os.getenv("AT_DATABASE_URL") or str(ROOT/".agentic-truth/history.sqlite3"))
        try:
            with qdrant_store.use_repository(store) if store.pg else nullcontext():
                app.state.store = store
                app.state.runner = Runner(store, workflow or graph)
                try:
                    yield
                finally:
                    await run_in_threadpool(app.state.runner.close)
        finally:
            store.close()

    app = FastAPI(title="Agentic Truth", version="1.0.0", lifespan=lifespan)
    key = os.getenv("AT_API_TOKEN", "") if token is None else token
    origins = [v.strip() for v in os.getenv("AT_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
               if v.strip() and v.strip() != "*"]

    @app.middleware("http")
    async def access(request, call_next):
        origin = request.headers.get("origin")
        if origin and origin not in origins and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail": "Источник не разрешён."}, 403)
        if key:
            auth = request.headers.get("authorization", "")
            if not compare_digest(auth.encode(), ("Bearer " + key).encode()):
                return JSONResponse({"detail": "Требуется ключ API."}, 401)
        else:
            local = {"127.0.0.1", "::1", "localhost"}
            if not request.client or request.client.host not in local or request.url.hostname not in local:
                return JSONResponse({"detail": "Доступ только с локального компьютера."}, 403)
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST", "DELETE", "PATCH"],
                       allow_headers=["Authorization", "Content-Type", "Last-Event-ID"])

    @app.exception_handler(Missing)
    async def missing(request, exc):
        return JSONResponse({"detail": "Объект не найден."}, 404)

    @app.exception_handler(Conflict)
    async def conflict(request, exc):
        return JSONResponse({"detail": "Сначала остановите активные запуски."}, 409)

    @app.exception_handler(Busy)
    async def busy(request, exc):
        return JSONResponse({"detail": "Очередь заполнена."}, 429, headers={"Retry-After": "5"})

    app.include_router(router)
    return app


app = create_app()
