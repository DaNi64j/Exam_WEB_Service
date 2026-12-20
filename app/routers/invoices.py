"""Эндпоинты расчёта начислений и просмотра квитанций."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import Invoice, InvoiceStatus
from app.schemas import (
    InvoiceBatchGenerateRequest,
    InvoiceBatchResultOut,
    InvoiceGenerateRequest,
    InvoiceOut,
)
from app.services.billing import generate_batch_invoices, generate_invoice_for_account

router = APIRouter(prefix="/invoices", tags=["Квитанции и начисления"])


@router.get("", response_model=list[InvoiceOut], summary="Список квитанций")
def list_invoices(
    account_id: int | None = Query(default=None, description="Фильтр по ID лицевого счёта"),
    period: str | None = Query(
        default=None,
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
        description="Фильтр по периоду YYYY-MM",
    ),
    invoice_status: InvoiceStatus | None = Query(
        default=None,
        alias="status",
        description="Фильтр по статусу оплаты",
    ),
    db: Session = Depends(get_db),
) -> list[Invoice]:
    stmt = (
        select(Invoice)
        .options(selectinload(Invoice.items))
        .order_by(Invoice.period.desc(), Invoice.id.desc())
    )
    if account_id is not None:
        stmt = stmt.where(Invoice.account_id == account_id)
    if period is not None:
        stmt = stmt.where(Invoice.period == period)
    if invoice_status is not None:
        stmt = stmt.where(Invoice.status == invoice_status.value)
    return list(db.scalars(stmt).all())


@router.post(
    "/generate",
    response_model=InvoiceOut,
    status_code=status.HTTP_201_CREATED,
    summary="Сформировать квитанцию по лицевому счёту за месяц",
)
def generate_invoice(payload: InvoiceGenerateRequest, db: Session = Depends(get_db)) -> Invoice:
    return generate_invoice_for_account(db, payload.account_id, payload.period)


@router.post(
    "/generate-batch",
    response_model=InvoiceBatchResultOut,
    summary="Массово сформировать квитанции за месяц по всем активным счетам",
)
def generate_invoices_batch(
    payload: InvoiceBatchGenerateRequest,
    db: Session = Depends(get_db),
) -> InvoiceBatchResultOut:
    return generate_batch_invoices(db, payload.period)


@router.get("/{invoice_id}", response_model=InvoiceOut, summary="Получить детализацию квитанции")
def get_invoice(invoice_id: int, db: Session = Depends(get_db)) -> Invoice:
    invoice = db.scalar(
        select(Invoice).options(selectinload(Invoice.items)).where(Invoice.id == invoice_id)
    )
    if not invoice:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Квитанция #{invoice_id} не найдена.",
        )
    return invoice
