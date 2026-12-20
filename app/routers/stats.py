"""Эндпоинт сводной аналитики биллинга и потребления услуг."""

from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Account, Invoice, InvoiceItem, InvoiceStatus, Meter, ServiceType
from app.schemas import BillingStatsOut, ServiceStatsOut

router = APIRouter(prefix="/stats", tags=["Аналитика"])


@router.get("", response_model=BillingStatsOut, summary="Сводная статистика биллинга")
def get_billing_stats(
    period: str | None = Query(
        default=None,
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
        description="Опциональный фильтр по периоду YYYY-MM",
    ),
    db: Session = Depends(get_db),
) -> BillingStatsOut:
    accounts_total = db.scalar(select(func.count(Account.id))) or 0
    active_accounts = db.scalar(select(func.count(Account.id)).where(Account.is_active.is_(True))) or 0
    meters_total = db.scalar(select(func.count(Meter.id))) or 0

    inv_filter = [Invoice.period == period] if period else []

    invoices_total = db.scalar(select(func.count(Invoice.id)).where(*inv_filter)) or 0
    invoices_paid = (
        db.scalar(
            select(func.count(Invoice.id)).where(
                *inv_filter, Invoice.status == InvoiceStatus.PAID.value
            )
        )
        or 0
    )
    invoices_partial = (
        db.scalar(
            select(func.count(Invoice.id)).where(
                *inv_filter, Invoice.status == InvoiceStatus.PARTIAL.value
            )
        )
        or 0
    )
    invoices_unpaid = (
        db.scalar(
            select(func.count(Invoice.id)).where(
                *inv_filter, Invoice.status == InvoiceStatus.UNPAID.value
            )
        )
        or 0
    )

    totals = db.execute(
        select(
            func.coalesce(func.sum(Invoice.total_amount), Decimal("0.00")),
            func.coalesce(func.sum(Invoice.paid_amount), Decimal("0.00")),
        ).where(*inv_filter)
    ).one()

    total_billed = Decimal(str(totals[0])).quantize(Decimal("0.01"))
    total_paid = Decimal(str(totals[1])).quantize(Decimal("0.01"))
    total_debt = max(Decimal("0.00"), (total_billed - total_paid).quantize(Decimal("0.01")))

    collection_rate = (
        round(float(total_paid / total_billed * 100), 1)
        if total_billed > Decimal("0.00")
        else 0.0
    )

    service_stmt = (
        select(
            InvoiceItem.service_type,
            InvoiceItem.service_title,
            InvoiceItem.unit,
            func.coalesce(func.sum(InvoiceItem.quantity), Decimal("0.000")),
            func.coalesce(func.sum(InvoiceItem.amount), Decimal("0.00")),
        )
        .join(Invoice, Invoice.id == InvoiceItem.invoice_id)
        .where(*inv_filter)
        .group_by(InvoiceItem.service_type, InvoiceItem.service_title, InvoiceItem.unit)
        .order_by(func.sum(InvoiceItem.amount).desc())
    )

    by_service = [
        ServiceStatsOut(
            service_type=ServiceType(row[0]),
            service_title=row[1],
            unit=row[2],
            total_quantity=Decimal(str(row[3])).quantize(Decimal("0.001")),
            total_amount=Decimal(str(row[4])).quantize(Decimal("0.01")),
        )
        for row in db.execute(service_stmt).all()
    ]

    return BillingStatsOut(
        period=period,
        accounts_total=accounts_total,
        active_accounts=active_accounts,
        meters_total=meters_total,
        invoices_total=invoices_total,
        invoices_paid=invoices_paid,
        invoices_partial=invoices_partial,
        invoices_unpaid=invoices_unpaid,
        total_billed=total_billed,
        total_paid=total_paid,
        total_debt=total_debt,
        collection_rate_percent=collection_rate,
        by_service=by_service,
    )
