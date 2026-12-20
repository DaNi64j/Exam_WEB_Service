"""Сервис расчёта ежемесячных начислений и формирования квитанций."""

import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    Account,
    BillingMode,
    Invoice,
    InvoiceItem,
    InvoiceStatus,
    Meter,
    MeterReading,
    Tariff,
)
from app.schemas import BatchSkippedAccount, InvoiceBatchResultOut

TWO_PLACES = Decimal("0.01")


def _period_bounds(period: str) -> tuple[date, date]:
    """Возвращает последний день расчётного месяца и дату оплаты (25-е следующего месяца)."""
    year, month = map(int, period.split("-"))
    last_day = calendar.monthrange(year, month)[1]
    period_end = date(year, month, last_day)

    next_year = year + 1 if month == 12 else year
    next_month = 1 if month == 12 else month + 1
    due_date = date(next_year, next_month, 25)
    return period_end, due_date


def _money(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _get_active_tariffs_map(db: Session, period_end: date) -> dict[str, Tariff]:
    """Возвращает самый актуальный активный тариф для каждого вида услуги на конец периода."""
    tariffs = list(
        db.scalars(
            select(Tariff)
            .where(Tariff.is_active.is_(True), Tariff.effective_from <= period_end)
            .order_by(Tariff.effective_from.desc(), Tariff.id.desc())
        ).all()
    )
    active_by_service: dict[str, Tariff] = {}
    for tariff in tariffs:
        if tariff.service_type not in active_by_service:
            active_by_service[tariff.service_type] = tariff
    return active_by_service


def generate_invoice_for_account(db: Session, account_id: int, period: str) -> Invoice:
    """Рассчитывает начисления и формирует квитанцию по лицевому счёту за период YYYY-MM."""
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Лицевой счёт #{account_id} не найден.",
        )
    if not account.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Лицевой счёт '{account.account_number}' неактивен.",
        )

    existing = db.scalar(
        select(Invoice).where(Invoice.account_id == account.id, Invoice.period == period)
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Квитанция для лицевого счёта '{account.account_number}' "
                f"за период {period} уже сформирована ({existing.invoice_number})."
            ),
        )

    period_end, due_date = _period_bounds(period)
    tariffs_by_service = _get_active_tariffs_map(db, period_end)
    if not tariffs_by_service:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Не найдено ни одного действующего тарифа на указанный расчётный период.",
        )

    items: list[InvoiceItem] = []

    # 1. Начисления по приборам учёта (BillingMode.METER)
    meters = list(
        db.scalars(
            select(Meter)
            .where(Meter.account_id == account.id, Meter.is_active.is_(True))
            .order_by(Meter.id.asc())
        ).all()
    )
    for meter in meters:
        tariff = tariffs_by_service.get(meter.service_type)
        if not tariff or tariff.billing_mode != BillingMode.METER.value:
            continue

        reading = db.scalar(
            select(MeterReading).where(
                MeterReading.meter_id == meter.id,
                MeterReading.period == period,
            )
        )
        if not reading:
            continue

        quantity = Decimal(str(reading.consumption))
        rate = Decimal(str(tariff.rate_per_unit))
        fixed = Decimal(str(tariff.fixed_fee))
        amount = _money(quantity * rate + fixed)

        items.append(
            InvoiceItem(
                service_type=tariff.service_type,
                service_title=tariff.title,
                unit=tariff.unit,
                quantity=quantity,
                rate_per_unit=rate,
                fixed_fee=fixed,
                amount=amount,
                meter_serial=meter.serial_number,
            )
        )

    # 2. Начисления по площади и по числу жильцов (AREA / PER_RESIDENT)
    for tariff in tariffs_by_service.values():
        if tariff.billing_mode == BillingMode.AREA.value:
            quantity = Decimal(str(account.area_sqm))
        elif tariff.billing_mode == BillingMode.PER_RESIDENT.value:
            quantity = Decimal(account.residents_count)
        else:
            continue

        rate = Decimal(str(tariff.rate_per_unit))
        fixed = Decimal(str(tariff.fixed_fee))
        amount = _money(quantity * rate + fixed)

        items.append(
            InvoiceItem(
                service_type=tariff.service_type,
                service_title=tariff.title,
                unit=tariff.unit,
                quantity=quantity,
                rate_per_unit=rate,
                fixed_fee=fixed,
                amount=amount,
                meter_serial=None,
            )
        )

    if not items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Нет данных для расчёта начислений по счёту '{account.account_number}' за {period}: "
                "передайте показания счётчиков или настройте тарифы по площади."
            ),
        )

    total_amount = _money(sum((item.amount for item in items), Decimal("0.00")))
    period_compact = period.replace("-", "")
    invoice_number = f"INV-{period_compact}-{account.id:04d}"

    invoice = Invoice(
        invoice_number=invoice_number,
        account_id=account.id,
        period=period,
        total_amount=total_amount,
        paid_amount=Decimal("0.00"),
        status=InvoiceStatus.PAID.value if total_amount == Decimal("0.00") else InvoiceStatus.UNPAID.value,
        due_date=due_date,
        items=items,
    )
    db.add(invoice)
    db.commit()

    return db.scalar(
        select(Invoice).options(selectinload(Invoice.items)).where(Invoice.id == invoice.id)
    )


def generate_batch_invoices(db: Session, period: str) -> InvoiceBatchResultOut:
    """Массово формирует квитанции за период для всех активных лицевых счетов."""
    accounts = list(
        db.scalars(select(Account).where(Account.is_active.is_(True)).order_by(Account.id.asc())).all()
    )

    created: list[Invoice] = []
    skipped: list[BatchSkippedAccount] = []

    for account in accounts:
        try:
            invoice = generate_invoice_for_account(db, account.id, period)
            created.append(invoice)
        except HTTPException as exc:
            skipped.append(
                BatchSkippedAccount(
                    account_id=account.id,
                    account_number=account.account_number,
                    reason=str(exc.detail),
                )
            )

    return InvoiceBatchResultOut(period=period, created=created, skipped=skipped)
