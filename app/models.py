"""ORM-модели предметной области Utility Billing (коммунальные показания и начисления)."""

from datetime import date, datetime, timezone
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ServiceType(StrEnum):
    """Поддерживаемые виды коммунальных услуг."""

    COLD_WATER = "cold_water"
    HOT_WATER = "hot_water"
    ELECTRICITY = "electricity"
    GAS = "gas"
    HEATING = "heating"


class BillingMode(StrEnum):
    """Способ расчёта начисления по услуге."""

    METER = "meter"
    AREA = "area"
    PER_RESIDENT = "per_resident"


class InvoiceStatus(StrEnum):
    """Статус оплаты квитанции."""

    UNPAID = "unpaid"
    PARTIAL = "partial"
    PAID = "paid"


class PaymentMethod(StrEnum):
    """Способ внесения оплаты."""

    KASPI = "kaspi"
    CARD = "card"
    BANK_TRANSFER = "bank_transfer"
    CASH = "cash"


class Account(Base):
    """Лицевой счёт абонента (квартира / объект недвижимости)."""

    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint("area_sqm > 0", name="ck_accounts_area_positive"),
        CheckConstraint("residents_count >= 1", name="ck_accounts_residents_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_number: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    owner_name: Mapped[str] = mapped_column(String(120), nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    area_sqm: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    residents_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    meters: Mapped[list["Meter"]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
    )
    invoices: Mapped[list["Invoice"]] = relationship(
        back_populates="account",
        cascade="all, delete-orphan",
    )


class Tariff(Base):
    """Тариф на коммунальную услугу."""

    __tablename__ = "tariffs"
    __table_args__ = (
        CheckConstraint("rate_per_unit >= 0", name="ck_tariffs_rate_non_negative"),
        CheckConstraint("fixed_fee >= 0", name="ck_tariffs_fixed_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    service_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    rate_per_unit: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    fixed_fee: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    billing_mode: Mapped[str] = mapped_column(String(20), default=BillingMode.METER.value, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Meter(Base):
    """Прибор учёта (счётчик), установленный на лицевом счёте."""

    __tablename__ = "meters"
    __table_args__ = (
        CheckConstraint("initial_reading >= 0", name="ck_meters_initial_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    service_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    serial_number: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    initial_reading: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal("0.000"), nullable=False)
    installed_at: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    account: Mapped["Account"] = relationship(back_populates="meters")
    readings: Mapped[list["MeterReading"]] = relationship(
        back_populates="meter",
        cascade="all, delete-orphan",
        order_by="MeterReading.period",
    )


class MeterReading(Base):
    """Зафиксированное показание счётчика за расчётный период YYYY-MM."""

    __tablename__ = "meter_readings"
    __table_args__ = (
        UniqueConstraint("meter_id", "period", name="uq_meter_period"),
        CheckConstraint("value >= 0", name="ck_readings_value_non_negative"),
        CheckConstraint("consumption >= 0", name="ck_readings_consumption_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    meter_id: Mapped[int] = mapped_column(
        ForeignKey("meters.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    period: Mapped[str] = mapped_column(String(7), index=True, nullable=False)
    reading_date: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    previous_value: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    consumption: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    meter: Mapped["Meter"] = relationship(back_populates="readings")


class Invoice(Base):
    """Квитанция (начисление) по лицевому счёту за расчётный период YYYY-MM."""

    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("account_id", "period", name="uq_invoice_account_period"),
        CheckConstraint("total_amount >= 0", name="ck_invoices_total_non_negative"),
        CheckConstraint("paid_amount >= 0", name="ck_invoices_paid_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    invoice_number: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    period: Mapped[str] = mapped_column(String(7), index=True, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=InvoiceStatus.UNPAID.value, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)

    account: Mapped["Account"] = relationship(back_populates="invoices")
    items: Mapped[list["InvoiceItem"]] = relationship(
        back_populates="invoice",
        cascade="all, delete-orphan",
    )
    payments: Mapped[list["Payment"]] = relationship(
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="Payment.paid_at",
    )


class InvoiceItem(Base):
    """Детализация строки начисления внутри квитанции."""

    __tablename__ = "invoice_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    service_type: Mapped[str] = mapped_column(String(32), nullable=False)
    service_title: Mapped[str] = mapped_column(String(100), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    rate_per_unit: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    fixed_fee: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    meter_serial: Mapped[str | None] = mapped_column(String(64), nullable=True)

    invoice: Mapped["Invoice"] = relationship(back_populates="items")


class Payment(Base):
    """Зафиксированная оплата по квитанции."""

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payments_amount_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(32), default=PaymentMethod.KASPI.value, nullable=False)
    reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    invoice: Mapped["Invoice"] = relationship(back_populates="payments")
