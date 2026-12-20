"""Эндпоинты управления лицевыми счетами."""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Account, Invoice, InvoiceStatus, Meter
from app.schemas import AccountCreate, AccountOut, AccountSummaryOut, AccountUpdate

router = APIRouter(prefix="/accounts", tags=["Лицевые счета"])


@router.get("", response_model=list[AccountOut], summary="Список лицевых счетов")
def list_accounts(
    is_active: bool | None = Query(default=None, description="Фильтр по активности счёта"),
    search: str | None = Query(default=None, description="Поиск по номеру, ФИО или адресу"),
    db: Session = Depends(get_db),
) -> list[Account]:
    stmt = select(Account).order_by(Account.id.asc())
    if is_active is not None:
        stmt = stmt.where(Account.is_active == is_active)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Account.account_number.ilike(pattern),
                Account.owner_name.ilike(pattern),
                Account.address.ilike(pattern),
            )
        )
    return list(db.scalars(stmt).all())


@router.post(
    "",
    response_model=AccountOut,
    status_code=status.HTTP_201_CREATED,
    summary="Создать лицевой счёт",
)
def create_account(payload: AccountCreate, db: Session = Depends(get_db)) -> Account:
    existing = db.scalar(select(Account).where(Account.account_number == payload.account_number))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Лицевой счёт с номером '{payload.account_number}' уже существует.",
        )

    account = Account(**payload.model_dump())
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


@router.get("/{account_id}", response_model=AccountOut, summary="Получить лицевой счёт по ID")
def get_account(account_id: int, db: Session = Depends(get_db)) -> Account:
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Лицевой счёт #{account_id} не найден.",
        )
    return account


@router.get(
    "/{account_id}/summary",
    response_model=AccountSummaryOut,
    summary="Сводка по лицевому счёту (счётчики и задолженность)",
)
def get_account_summary(account_id: int, db: Session = Depends(get_db)) -> AccountSummaryOut:
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Лицевой счёт #{account_id} не найден.",
        )

    meters = list(
        db.scalars(select(Meter).where(Meter.account_id == account_id).order_by(Meter.id.asc())).all()
    )

    totals = db.execute(
        select(
            func.coalesce(func.sum(Invoice.total_amount), Decimal("0.00")),
            func.coalesce(func.sum(Invoice.paid_amount), Decimal("0.00")),
        ).where(Invoice.account_id == account_id)
    ).one()

    total_billed = Decimal(str(totals[0])).quantize(Decimal("0.01"))
    total_paid = Decimal(str(totals[1])).quantize(Decimal("0.01"))
    balance_due = max(Decimal("0.00"), total_billed - total_paid)

    unpaid_count = (
        db.scalar(
            select(func.count(Invoice.id)).where(
                Invoice.account_id == account_id,
                Invoice.status != InvoiceStatus.PAID.value,
            )
        )
        or 0
    )

    return AccountSummaryOut(
        account=account,
        meters=meters,
        total_billed=total_billed,
        total_paid=total_paid,
        balance_due=balance_due,
        unpaid_invoices_count=unpaid_count,
    )


@router.patch("/{account_id}", response_model=AccountOut, summary="Обновить лицевой счёт")
def update_account(account_id: int, payload: AccountUpdate, db: Session = Depends(get_db)) -> Account:
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Лицевой счёт #{account_id} не найден.",
        )

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(account, field, value)

    db.commit()
    db.refresh(account)
    return account


@router.delete(
    "/{account_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить лицевой счёт",
)
def delete_account(account_id: int, db: Session = Depends(get_db)) -> Response:
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Лицевой счёт #{account_id} не найден.",
        )
    db.delete(account)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
