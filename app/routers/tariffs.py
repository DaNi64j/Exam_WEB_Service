"""Эндпоинты управления тарифами на коммунальные услуги."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ServiceType, Tariff
from app.schemas import TariffCreate, TariffOut, TariffUpdate

router = APIRouter(prefix="/tariffs", tags=["Тарифы"])


@router.get("", response_model=list[TariffOut], summary="Список тарифов")
def list_tariffs(
    service_type: ServiceType | None = Query(default=None, description="Фильтр по виду услуги"),
    is_active: bool | None = Query(default=None, description="Фильтр по активности тарифа"),
    db: Session = Depends(get_db),
) -> list[Tariff]:
    stmt = select(Tariff).order_by(Tariff.service_type.asc(), Tariff.effective_from.desc())
    if service_type is not None:
        stmt = stmt.where(Tariff.service_type == service_type.value)
    if is_active is not None:
        stmt = stmt.where(Tariff.is_active == is_active)
    return list(db.scalars(stmt).all())


@router.post(
    "",
    response_model=TariffOut,
    status_code=status.HTTP_201_CREATED,
    summary="Создать тариф",
)
def create_tariff(payload: TariffCreate, db: Session = Depends(get_db)) -> Tariff:
    tariff = Tariff(
        service_type=payload.service_type.value,
        title=payload.title,
        unit=payload.unit,
        rate_per_unit=payload.rate_per_unit,
        fixed_fee=payload.fixed_fee,
        billing_mode=payload.billing_mode.value,
        effective_from=payload.effective_from,
        is_active=payload.is_active,
    )
    db.add(tariff)
    db.commit()
    db.refresh(tariff)
    return tariff


@router.get("/{tariff_id}", response_model=TariffOut, summary="Получить тариф по ID")
def get_tariff(tariff_id: int, db: Session = Depends(get_db)) -> Tariff:
    tariff = db.get(Tariff, tariff_id)
    if not tariff:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Тариф #{tariff_id} не найден.",
        )
    return tariff


@router.patch("/{tariff_id}", response_model=TariffOut, summary="Обновить тариф")
def update_tariff(tariff_id: int, payload: TariffUpdate, db: Session = Depends(get_db)) -> Tariff:
    tariff = db.get(Tariff, tariff_id)
    if not tariff:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Тариф #{tariff_id} не найден.",
        )

    updates = payload.model_dump(exclude_unset=True)
    if "billing_mode" in updates and updates["billing_mode"] is not None:
        updates["billing_mode"] = updates["billing_mode"].value

    for field, value in updates.items():
        setattr(tariff, field, value)

    db.commit()
    db.refresh(tariff)
    return tariff
