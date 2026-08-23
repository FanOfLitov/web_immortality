"""Точка входа приложения The Time Capsule."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import init_db
from .routers import auth, capsules, site
from .services.scheduler import scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
)
logger = logging.getLogger("timecapsule")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    scheduler.start()
    logger.info("%s запущен", settings.app_name)
    yield
    await scheduler.stop()


app = FastAPI(
    title=settings.app_name,
    description="Цифровые капсулы времени: запечатай сообщение сегодня — открой в будущем.",
    version="2.0.0",
    lifespan=lifespan,
)

if settings.debug:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


@app.exception_handler(ValueError)
async def value_error_handler(_request: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc)})


app.include_router(auth.router)
app.include_router(capsules.router)
app.include_router(site.router)

# Загруженные картинки капсул.
settings.upload_dir.mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=str(settings.upload_dir)), name="media")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/c/{slug}", include_in_schema=False)
def capsule_page(slug: str) -> FileResponse:
    """Уникальная ссылка капсулы — SPA разберёт путь на клиенте."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/{page}", include_in_schema=False)
def spa_page(page: str) -> FileResponse:
    """Остальные разделы отдаём тем же SPA (клиентский роутинг)."""
    if "." in page:
        return JSONResponse(status_code=404, content={"detail": "Not found"})
    return FileResponse(STATIC_DIR / "index.html")
