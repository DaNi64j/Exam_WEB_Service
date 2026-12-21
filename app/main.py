"""Точка входа FastAPI-приложения Utility Billing."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.openapi.docs import get_redoc_html
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import init_db
from app.routers import accounts, invoices, meters, payments, readings, stats, tariffs

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Инициализирует таблицы базы данных при запуске приложения."""
    init_db()
    yield


app = FastAPI(
    title=settings.app_title,
    description=settings.app_description,
    version=settings.app_version,
    lifespan=lifespan,
    redoc_url=None,
)

app.include_router(accounts.router, prefix=settings.api_prefix)
app.include_router(tariffs.router, prefix=settings.api_prefix)
app.include_router(meters.router, prefix=settings.api_prefix)
app.include_router(readings.router, prefix=settings.api_prefix)
app.include_router(invoices.router, prefix=settings.api_prefix)
app.include_router(payments.router, prefix=settings.api_prefix)
app.include_router(stats.router, prefix=settings.api_prefix)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def serve_dashboard() -> FileResponse:
    """Отдаёт главную страницу веб-интерфейса Utility Billing."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/redoc", include_in_schema=False)
def serve_redoc() -> HTMLResponse:
    """Отдаёт документацию ReDoc со стабильной версией CDN-скрипта."""
    return get_redoc_html(
        openapi_url=app.openapi_url or "/openapi.json",
        title=f"{settings.app_title} - ReDoc",
        redoc_js_url="https://cdn.jsdelivr.net/npm/redoc@2.1.5/bundles/redoc.standalone.js",
    )


@app.get(f"{settings.api_prefix}/health", tags=["Система"], summary="Проверка состояния сервиса")
def health_check() -> dict[str, str]:
    """Возвращает статус работоспособности веб-сервиса."""
    return {
        "status": "ok",
        "service": settings.app_title,
        "version": settings.app_version,
    }
