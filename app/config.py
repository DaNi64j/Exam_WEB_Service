"""Конфигурация приложения."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    app_title: str = "Utility Billing API"
    app_description: str = (
        "Веб-сервис учёта коммунальных показаний, расчёта начислений и приёма оплат "
        "(Билет №8 — Satbayev University)."
    )
    app_version: str = "1.0.0"
    api_prefix: str = "/api/v1"
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./utility_billing.db")


settings = Settings()
