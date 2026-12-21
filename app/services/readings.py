"""Сервис приёма и бизнес-валидации показаний приборов учёта."""

from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Meter, MeterReading
from app.schemas import MeterReadingCreate


def get_latest_meter_reading(db: Session, meter_id: int) -> MeterReading | None:
    """Возвращает последнее по периоду показание для указанного счётчика."""
    return db.scalar(
        select(MeterReading)
        .where(MeterReading.meter_id == meter_id)
        .order_by(MeterReading.period.desc(), MeterReading.id.desc())
        .limit(1)
    )


def submit_reading(db: Session, payload: MeterReadingCreate) -> MeterReading:
    """Фиксирует новое показание счётчика с проверкой всех бизнес-правил."""
    meter = db.get(Meter, payload.meter_id)
    if not meter:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Счётчик #{payload.meter_id} не найден.",
        )

    if not meter.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Счётчик '{meter.serial_number}' деактивирован - приём показаний невозможен.",
        )

    duplicate = db.scalar(
        select(MeterReading).where(
            MeterReading.meter_id == meter.id,
            MeterReading.period == payload.period,
        )
    )
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Показания для счётчика '{meter.serial_number}' за период "
                f"{payload.period} уже переданы."
            ),
        )

    latest = get_latest_meter_reading(db, meter.id)
    if latest and payload.period < latest.period:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Нельзя передать показания за период {payload.period}, "
                f"так как уже зафиксирован более поздний период {latest.period}."
            ),
        )

    previous_value = Decimal(str(latest.value if latest else meter.initial_reading)).quantize(
        Decimal("0.001")
    )
    current_value = Decimal(str(payload.value)).quantize(Decimal("0.001"))

    if current_value < previous_value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Новое показание ({current_value}) не может быть меньше "
                f"предыдущего ({previous_value})."
            ),
        )

    consumption = (current_value - previous_value).quantize(Decimal("0.001"))

    reading = MeterReading(
        meter_id=meter.id,
        period=payload.period,
        reading_date=payload.reading_date,
        value=current_value,
        previous_value=previous_value,
        consumption=consumption,
    )
    db.add(reading)
    db.commit()
    db.refresh(reading)
    return reading
