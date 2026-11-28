import asyncio
from contextlib import asynccontextmanager
import logging
from pathlib import Path
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .database import Base, SessionLocal, engine
from .ml.categorizer import categorizer_service
from .routers import auth, backups, expenses, invoices, ml, parties, products, reports
from .services.backups import run_daily_backup_for_all_businesses
from .services.seed import seed_demo_workspace

settings = get_settings()
logger = logging.getLogger("vyaparpulse")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"


async def _daily_backup_loop():
    try:
        while True:
            await asyncio.sleep(settings.AUTO_BACKUP_INTERVAL_HOURS * 3600)
            try:
                with SessionLocal() as db:
                    run_daily_backup_for_all_businesses(db)
            except Exception as exc:
                logger.warning("Scheduled daily backup failed: %s", exc)
    except asyncio.CancelledError:
        return


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    if not categorizer_service.global_path.exists():
        categorizer_service.train()

    with SessionLocal() as db:
        seed_demo_workspace(db)
        run_daily_backup_for_all_businesses(db)

    backup_task = asyncio.create_task(_daily_backup_loop())
    try:
        yield
    finally:
        backup_task.cancel()
        try:
            await backup_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Multi-tenant Indian GST Invoicing, Expense Tracking, GSTR-1/3B Reporting & ML Analytics API.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_timing_and_trace_middleware(request: Request, call_next):
    req_id = uuid.uuid4().hex[:8]
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        logger.exception("Unhandled error [%s] %s %s: %s", req_id, request.method, request.url.path, exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "An unexpected internal error occurred.", "request_id": req_id},
        )
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    response.headers["X-Request-ID"] = req_id
    response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
    return response


app.mount("/uploads", StaticFiles(directory=str(settings.UPLOAD_DIR)), name="uploads")

app.include_router(auth.router)
app.include_router(parties.router)
app.include_router(products.router)
app.include_router(invoices.router)
app.include_router(expenses.router)
app.include_router(reports.router)
app.include_router(ml.router)
app.include_router(backups.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "app": settings.APP_NAME, "version": settings.APP_VERSION}


# Serve built React SPA when available so production / single-command run works at http://127.0.0.1:8000
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path.startswith("uploads/"):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")
