import logging
from contextlib import asynccontextmanager
from pathlib import Path
from secrets import compare_digest, token_urlsafe
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from cataloglink.contracts import MAX_CSV_BYTES
from cataloglink.data.csv_feed import FeedTooLarge, InvalidFeed
from cataloglink.storage.runtime import JobWorker, Workspace
from cataloglink.storage.store import Conflict, MissingRecord

BASE = Path(__file__).parent
TEMPLATES = Environment(
    loader=FileSystemLoader(BASE / "templates"), autoescape=select_autoescape(["html"])
)


class Decision(BaseModel):
    row_number: int = Field(ge=1, le=1000)
    revision: int = Field(ge=0)
    action: Literal["confirm", "reject_all", "defer"]
    sku_id: str | None = None


async def csv_body(request: Request) -> bytes:
    length = request.headers.get("content-length")
    if length is not None:
        try:
            if int(length) > MAX_CSV_BYTES:
                raise HTTPException(413, "file exceeds 25 MiB")
        except ValueError:
            raise HTTPException(400, "invalid content length") from None
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_CSV_BYTES:
            raise HTTPException(413, "file exceeds 25 MiB")
        data.extend(chunk)
    return bytes(data)


def create_app(workspace: Workspace, bundle_version: str) -> FastAPI:
    csrf = token_urlsafe(32)
    worker = JobWorker(workspace)
    store = workspace.store

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        worker.__enter__()
        try:
            yield
        finally:
            await run_in_threadpool(worker.__exit__, None, None, None)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

    @app.middleware("http")
    async def local_writes(request: Request, call_next):
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            expected = f"http://{request.headers.get('host')}"
            supplied = request.headers.get("x-cataloglink-csrf", "").encode("latin-1")
            if (origin and origin != expected) or not compare_digest(
                supplied, csrf.encode("ascii")
            ):
                return JSONResponse({"detail": "write request rejected"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
        return response

    @app.exception_handler(InvalidFeed)
    async def invalid_feed(request: Request, exc: InvalidFeed):
        errors = [{"row": issue.row, "reason": issue.reason} for issue in exc.errors]
        return JSONResponse({"errors": errors}, 413 if isinstance(exc, FeedTooLarge) else 422)

    @app.exception_handler(Conflict)
    async def conflict(request: Request, exc: Conflict):
        return JSONResponse({"detail": str(exc)}, 409)

    @app.exception_handler(MissingRecord)
    async def missing(request: Request, exc: MissingRecord):
        return JSONResponse({"detail": str(exc)}, 404)

    def render(name: str, **values) -> HTMLResponse:
        return HTMLResponse(TEMPLATES.get_template(name).render(csrf=csrf, **values))

    @app.get("/", response_class=HTMLResponse)
    def home():
        return render("home.html", active=store.active(), jobs=store.recent_jobs())

    @app.get("/health")
    def health():
        return {"status": "ok", "worker": worker.thread.is_alive()}

    @app.get("/ready")
    def ready():
        active = store.active()
        if not active:
            raise HTTPException(503, "import a catalog")
        try:
            workspace.index(active["version"], verify=True)
        except (OSError, ValueError, KeyError):
            raise HTTPException(503, "active index or bundle failed verification") from None
        return {"status": "ready", "catalog": active["version"], "bundle": active["bundle_version"]}

    @app.get("/summary")
    def summary():
        return {**workspace.summary(), **store.audit_summary()}

    @app.post("/catalogs", status_code=201)
    async def catalog(request: Request):
        data = await csv_body(request)
        version, rows = await run_in_threadpool(workspace.import_catalog, data, bundle_version)
        return {"catalog_version": version, "rows": rows}

    @app.post("/jobs", status_code=202)
    async def submit(request: Request):
        key = request.headers.get("idempotency-key", "")
        if not key.strip() or len(key) > 128:
            raise HTTPException(422, "provide an idempotency key of at most 128 characters")
        data = await csv_body(request)
        job_id, _ = await run_in_threadpool(workspace.submit, key, data)
        worker.wakeup.set()
        return {"job_id": job_id}

    @app.get("/jobs/{job_id}")
    def status(job_id: str):
        return store.job(job_id)

    @app.post("/jobs/{job_id}/retry", status_code=202)
    def retry(job_id: str):
        store.retry(job_id)
        worker.wakeup.set()
        return {"job_id": job_id}

    @app.get("/jobs/{job_id}/review", response_class=HTMLResponse)
    def review(job_id: str, row: int = 1, q: str = ""):
        job = store.job(job_id)
        if not 1 <= row <= job["rows"]:
            raise MissingRecord("offer row not found")
        return render(
            "review.html",
            job=job,
            row=store.review(job_id, row),
            matches=store.search(job["catalog_version"], q[:512]),
            query=q[:512],
        )

    @app.post("/jobs/{job_id}/decisions")
    def decision(job_id: str, payload: Decision):
        try:
            revision = store.decision(
                job_id, payload.row_number, payload.revision, payload.action, payload.sku_id
            )
        except (Conflict, MissingRecord):
            raise
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return {"revision": revision}

    @app.get("/jobs/{job_id}/export")
    def export(job_id: str):
        return Response(
            store.export(job_id),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="confirmed-mappings.csv"'},
        )

    return app


def serve(workspace: Workspace, version: str, port: int) -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    uvicorn.run(
        create_app(workspace, version),
        host="127.0.0.1",
        port=port,
        access_log=False,
        proxy_headers=False,
    )
