"""Точка входа FastAPI-приложения Utility Billing."""

from fastapi import FastAPI

from app.config import settings

app = FastAPI(
    title=settings.app_title,
    description=settings.app_description,
    version=settings.app_version,
)


@app.get(f"{settings.api_prefix}/health", tags=["Система"], summary="Проверка состояния сервиса")
def health_check() -> dict[str, str]:
    """Возвращает статус работоспособности веб-сервиса."""
    return {
        "status": "ok",
        "service": settings.app_title,
        "version": settings.app_version,
    }
