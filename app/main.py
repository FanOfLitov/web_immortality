"""Точка входа приложения Immortality (клон The Time Capsule)."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import init_db
from .routers import auth, capsules, site
from .services.scheduler import scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
)
logger = logging.getLogger("immortality")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def _static_version() -> str:
    """Короткий «отпечаток» статики: меняется при правке любого файла в static/.

    Нужен, чтобы браузер не держал в кэше старый index.html, app.js или styles.css
    после того, как вы что-то поправили и перезапустили сервер.
    """
    digest = 0xCBF29CE484222325
    for path in sorted(STATIC_DIR.glob("*")):
        if not path.is_file():
            continue
        stat = path.stat()
        for value in (path.name.encode(), str(stat.st_mtime_ns).encode(), str(stat.st_size).encode()):
            for byte in value:
                digest = ((digest ^ byte) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{digest:016x}"[:12]


def render_index() -> str:
    """index.html — это ещё и шаблон: сюда подставляются бренд и версия статики.

    Поэтому название сайта достаточно поменять один раз — в .env
    (IMMORTALITY_APP_NAME или IMMORTALITY_BRAND), а не переписывать index.html,
    static/i18n.js и документацию по отдельности.
    """
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    return (
        html.replace("{{BRAND}}", settings.brand_name)
        .replace("{{TAGLINE}}", settings.tagline)
        .replace("{{VER}}", _static_version())
    )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    scheduler.start()
    logger.info("%s запущен", settings.brand_name)
    yield
    await scheduler.stop()


app = FastAPI(
    title=settings.brand_name,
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


def spa_html() -> HTMLResponse:
    """HTML всегда отдаём с no-cache: правка статики видна сразу после перезапуска."""
    return HTMLResponse(render_index(), headers={"cache-control": "no-cache"})


@app.get("/", include_in_schema=False)
def index() -> HTMLResponse:
    return spa_html()


@app.get("/c/{slug}", include_in_schema=False)
def capsule_page(slug: str) -> HTMLResponse:
    """Уникальная ссылка капсулы — SPA разберёт путь на клиенте."""
    return spa_html()


@app.get("/{page}", include_in_schema=False)
def spa_page(page: str) -> Response:
    """Остальные разделы отдаём тем же SPA (клиентский роутинг)."""
    if "." in page:
        return JSONResponse(status_code=404, content={"detail": "Not found"})
    return spa_html()
