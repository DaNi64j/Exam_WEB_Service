"""Сервис приёма оплат и обновления статусов квитанций."""

from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Invoice, InvoiceStatus, Payment
from app.schemas import PaymentCreate

TWO_PLACES = Decimal("0.01")


def _money(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def record_payment(db: Session, invoice_id: int, payload: PaymentCreate) -> tuple[Payment, Invoice]:
    """Фиксирует полную или частичную оплату квитанции и обновляет её статус."""
    invoice = db.get(Invoice, invoice_id)
    if not invoice:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Квитанция #{invoice_id} не найдена.",
        )

    total_amount = _money(Decimal(str(invoice.total_amount)))
    paid_amount = _money(Decimal(str(invoice.paid_amount)))
    remaining = _money(total_amount - paid_amount)

    if invoice.status == InvoiceStatus.PAID.value or remaining <= Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Квитанция {invoice.invoice_number} уже полностью оплачена.",
        )

    payment_amount = _money(Decimal(str(payload.amount)))
    if payment_amount > remaining:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Сумма оплаты ({payment_amount} ₸) превышает остаток к оплате "
                f"({remaining} ₸) по квитанции {invoice.invoice_number}."
            ),
        )

    reference = payload.reference
    if not reference:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        reference = f"PAY-{invoice.id:04d}-{stamp}"

    payment = Payment(
        invoice_id=invoice.id,
        amount=payment_amount,
        payment_method=payload.payment_method.value,
        reference=reference,
    )
    db.add(payment)

    new_paid = _money(paid_amount + payment_amount)
    invoice.paid_amount = new_paid
    invoice.status = (
        InvoiceStatus.PAID.value
        if new_paid >= total_amount
        else InvoiceStatus.PARTIAL.value
    )

    db.commit()
    db.refresh(payment)
    db.refresh(invoice)
    return payment, invoice
