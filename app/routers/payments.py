"""Эндпоинты фиксации и истории оплат по квитанциям."""

from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Invoice, InvoiceStatus, Payment, PaymentMethod
from app.schemas import PaymentCreate, PaymentOut, PaymentReceiptOut
from app.services.payments import record_payment

router = APIRouter(tags=["Оплаты"])


@router.post(
    "/invoices/{invoice_id}/payments",
    response_model=PaymentReceiptOut,
    status_code=status.HTTP_201_CREATED,
    summary="Внести оплату по квитанции (частичную или полную)",
)
def create_invoice_payment(
    invoice_id: int,
    payload: PaymentCreate,
    db: Session = Depends(get_db),
) -> PaymentReceiptOut:
    payment, invoice = record_payment(db, invoice_id, payload)
    balance_due = max(
        Decimal("0.00"),
        (Decimal(str(invoice.total_amount)) - Decimal(str(invoice.paid_amount))).quantize(
            Decimal("0.01")
        ),
    )
    return PaymentReceiptOut(
        payment=PaymentOut.model_validate(payment),
        invoice_id=invoice.id,
        invoice_number=invoice.invoice_number,
        invoice_status=InvoiceStatus(invoice.status),
        total_amount=Decimal(str(invoice.total_amount)),
        paid_amount=Decimal(str(invoice.paid_amount)),
        balance_due=balance_due,
    )


@router.get("/payments", response_model=list[PaymentOut], summary="История платежей")
def list_payments(
    invoice_id: int | None = Query(default=None, description="Фильтр по ID квитанции"),
    account_id: int | None = Query(default=None, description="Фильтр по ID лицевого счёта"),
    payment_method: PaymentMethod | None = Query(default=None, description="Фильтр по способу оплаты"),
    db: Session = Depends(get_db),
) -> list[Payment]:
    stmt = select(Payment).order_by(Payment.paid_at.desc(), Payment.id.desc())
    if invoice_id is not None:
        stmt = stmt.where(Payment.invoice_id == invoice_id)
    if account_id is not None:
        stmt = stmt.join(Invoice, Invoice.id == Payment.invoice_id).where(
            Invoice.account_id == account_id
        )
    if payment_method is not None:
        stmt = stmt.where(Payment.payment_method == payment_method.value)
    return list(db.scalars(stmt).all())
