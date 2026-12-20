"""Точка входа FastAPI-приложения Utility Billing."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings
from app.database import init_db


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
)


@app.get(f"{settings.api_prefix}/health", tags=["Система"], summary="Проверка состояния сервиса")
def health_check() -> dict[str, str]:
    """Возвращает статус работоспособности веб-сервиса."""
    return {
        "status": "ok",
        "service": settings.app_title,
        "version": settings.app_version,
    }
