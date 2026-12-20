"""Эндпоинты управления приборами учёта (счётчиками)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Account, Meter, ServiceType
from app.schemas import MeterCreate, MeterOut, MeterUpdate

router = APIRouter(prefix="/meters", tags=["Счётчики"])


@router.get("", response_model=list[MeterOut], summary="Список приборов учёта")
def list_meters(
    account_id: int | None = Query(default=None, description="Фильтр по ID лицевого счёта"),
    service_type: ServiceType | None = Query(default=None, description="Фильтр по виду услуги"),
    is_active: bool | None = Query(default=None, description="Фильтр по статусу счётчика"),
    db: Session = Depends(get_db),
) -> list[Meter]:
    stmt = select(Meter).order_by(Meter.account_id.asc(), Meter.id.asc())
    if account_id is not None:
        stmt = stmt.where(Meter.account_id == account_id)
    if service_type is not None:
        stmt = stmt.where(Meter.service_type == service_type.value)
    if is_active is not None:
        stmt = stmt.where(Meter.is_active == is_active)
    return list(db.scalars(stmt).all())


@router.post(
    "",
    response_model=MeterOut,
    status_code=status.HTTP_201_CREATED,
    summary="Зарегистрировать счётчик",
)
def create_meter(payload: MeterCreate, db: Session = Depends(get_db)) -> Meter:
    account = db.get(Account, payload.account_id)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Лицевой счёт #{payload.account_id} не найден.",
        )

    existing = db.scalar(select(Meter).where(Meter.serial_number == payload.serial_number))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Счётчик с серийным номером '{payload.serial_number}' уже зарегистрирован.",
        )

    meter = Meter(
        account_id=payload.account_id,
        service_type=payload.service_type.value,
        serial_number=payload.serial_number,
        initial_reading=payload.initial_reading,
        installed_at=payload.installed_at,
    )
    db.add(meter)
    db.commit()
    db.refresh(meter)
    return meter


@router.get("/{meter_id}", response_model=MeterOut, summary="Получить счётчик по ID")
def get_meter(meter_id: int, db: Session = Depends(get_db)) -> Meter:
    meter = db.get(Meter, meter_id)
    if not meter:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Счётчик #{meter_id} не найден.",
        )
    return meter


@router.patch("/{meter_id}", response_model=MeterOut, summary="Обновить статус или дату установки счётчика")
def update_meter(meter_id: int, payload: MeterUpdate, db: Session = Depends(get_db)) -> Meter:
    meter = db.get(Meter, meter_id)
    if not meter:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Счётчик #{meter_id} не найден.",
        )

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(meter, field, value)

    db.commit()
    db.refresh(meter)
    return meter
