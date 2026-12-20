"""Эндпоинты передачи и просмотра показаний счётчиков."""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Meter, MeterReading, ServiceType
from app.schemas import LatestReadingOut, MeterReadingCreate, MeterReadingOut
from app.services.readings import get_latest_meter_reading, submit_reading

router = APIRouter(prefix="/readings", tags=["Показания счётчиков"])


@router.get("", response_model=list[MeterReadingOut], summary="История показаний счётчиков")
def list_readings(
    meter_id: int | None = Query(default=None, description="Фильтр по ID счётчика"),
    account_id: int | None = Query(default=None, description="Фильтр по ID лицевого счёта"),
    period: str | None = Query(
        default=None,
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
        description="Фильтр по периоду YYYY-MM",
    ),
    db: Session = Depends(get_db),
) -> list[MeterReading]:
    stmt = select(MeterReading).order_by(MeterReading.period.desc(), MeterReading.id.desc())
    if meter_id is not None:
        stmt = stmt.where(MeterReading.meter_id == meter_id)
    if account_id is not None:
        stmt = stmt.join(Meter, Meter.id == MeterReading.meter_id).where(Meter.account_id == account_id)
    if period is not None:
        stmt = stmt.where(MeterReading.period == period)
    return list(db.scalars(stmt).all())


@router.post(
    "",
    response_model=MeterReadingOut,
    status_code=status.HTTP_201_CREATED,
    summary="Передать показания счётчика",
)
def create_reading(payload: MeterReadingCreate, db: Session = Depends(get_db)) -> MeterReading:
    return submit_reading(db, payload)


@router.get(
    "/meter/{meter_id}/latest",
    response_model=LatestReadingOut,
    summary="Последнее показание по счётчику",
)
def read_latest_for_meter(meter_id: int, db: Session = Depends(get_db)) -> LatestReadingOut:
    meter = db.get(Meter, meter_id)
    if not meter:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Счётчик #{meter_id} не найден.",
        )

    latest = get_latest_meter_reading(db, meter.id)
    return LatestReadingOut(
        meter_id=meter.id,
        serial_number=meter.serial_number,
        service_type=ServiceType(meter.service_type),
        last_period=latest.period if latest else None,
        last_value=Decimal(str(latest.value if latest else meter.initial_reading)),
    )


@router.get("/{reading_id}", response_model=MeterReadingOut, summary="Получить показание по ID")
def get_reading(reading_id: int, db: Session = Depends(get_db)) -> MeterReading:
    reading = db.get(MeterReading, reading_id)
    if not reading:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Показание #{reading_id} не найдено.",
        )
    return reading
