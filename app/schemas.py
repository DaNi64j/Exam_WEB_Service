"""Pydantic-схемы валидации и сериализации для Utility Billing API."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.models import BillingMode, InvoiceStatus, PaymentMethod, ServiceType


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Лицевые счета (Accounts) ---


class AccountCreate(BaseModel):
    account_number: str = Field(..., min_length=3, max_length=32, examples=["LS-1001"])
    owner_name: str = Field(..., min_length=2, max_length=120, examples=["Тимошенко Даниил Геннадьевич"])
    address: str = Field(..., min_length=5, max_length=255, examples=["г. Алматы, ул. Сатпаева, д. 22, кв. 14"])
    area_sqm: Decimal = Field(..., gt=0, le=10000, examples=["64.50"])
    residents_count: int = Field(default=1, ge=1, le=50, examples=[3])


class AccountUpdate(BaseModel):
    owner_name: str | None = Field(default=None, min_length=2, max_length=120)
    address: str | None = Field(default=None, min_length=5, max_length=255)
    area_sqm: Decimal | None = Field(default=None, gt=0, le=10000)
    residents_count: int | None = Field(default=None, ge=1, le=50)
    is_active: bool | None = None


class AccountOut(ORMBase):
    id: int
    account_number: str
    owner_name: str
    address: str
    area_sqm: Decimal
    residents_count: int
    is_active: bool
    created_at: datetime


# --- Тарифы (Tariffs) ---


class TariffCreate(BaseModel):
    service_type: ServiceType = Field(..., examples=[ServiceType.COLD_WATER])
    title: str = Field(..., min_length=2, max_length=100, examples=["Холодная вода"])
    unit: str = Field(..., min_length=1, max_length=20, examples=["м³"])
    rate_per_unit: Decimal = Field(..., ge=0, examples=["118.50"])
    fixed_fee: Decimal = Field(default=Decimal("0.00"), ge=0, examples=["0.00"])
    billing_mode: BillingMode = Field(default=BillingMode.METER)
    effective_from: date = Field(default_factory=date.today)
    is_active: bool = True


class TariffUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=100)
    unit: str | None = Field(default=None, min_length=1, max_length=20)
    rate_per_unit: Decimal | None = Field(default=None, ge=0)
    fixed_fee: Decimal | None = Field(default=None, ge=0)
    billing_mode: BillingMode | None = None
    effective_from: date | None = None
    is_active: bool | None = None


class TariffOut(ORMBase):
    id: int
    service_type: ServiceType
    title: str
    unit: str
    rate_per_unit: Decimal
    fixed_fee: Decimal
    billing_mode: BillingMode
    effective_from: date
    is_active: bool


# --- Приборы учёта (Meters) ---


class MeterCreate(BaseModel):
    account_id: int = Field(..., ge=1)
    service_type: ServiceType = Field(..., examples=[ServiceType.COLD_WATER])
    serial_number: str = Field(..., min_length=3, max_length=64, examples=["CW-2026-0001"])
    initial_reading: Decimal = Field(default=Decimal("0.000"), ge=0, examples=["120.500"])
    installed_at: date = Field(default_factory=date.today)


class MeterUpdate(BaseModel):
    is_active: bool | None = None
    installed_at: date | None = None


class MeterOut(ORMBase):
    id: int
    account_id: int
    service_type: ServiceType
    serial_number: str
    initial_reading: Decimal
    installed_at: date
    is_active: bool


class AccountSummaryOut(BaseModel):
    account: AccountOut
    meters: list[MeterOut]
    total_billed: Decimal
    total_paid: Decimal
    balance_due: Decimal
    unpaid_invoices_count: int


# --- Показания счётчиков (Meter Readings) ---


class MeterReadingCreate(BaseModel):
    meter_id: int = Field(..., ge=1)
    period: str = Field(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$", examples=["2026-11"])
    value: Decimal = Field(..., ge=0, examples=["132.450"])
    reading_date: date = Field(default_factory=date.today)


class MeterReadingOut(ORMBase):
    id: int
    meter_id: int
    period: str
    reading_date: date
    value: Decimal
    previous_value: Decimal
    consumption: Decimal
    created_at: datetime


class LatestReadingOut(BaseModel):
    meter_id: int
    serial_number: str
    service_type: ServiceType
    last_period: str | None
    last_value: Decimal


# --- Квитанции и начисления (Invoices) ---


class InvoiceGenerateRequest(BaseModel):
    account_id: int = Field(..., ge=1)
    period: str = Field(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$", examples=["2026-11"])


class InvoiceBatchGenerateRequest(BaseModel):
    period: str = Field(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$", examples=["2026-11"])


class InvoiceItemOut(ORMBase):
    id: int
    service_type: ServiceType
    service_title: str
    unit: str
    quantity: Decimal
    rate_per_unit: Decimal
    fixed_fee: Decimal
    amount: Decimal
    meter_serial: str | None


class InvoiceOut(ORMBase):
    id: int
    invoice_number: str
    account_id: int
    period: str
    total_amount: Decimal
    paid_amount: Decimal
    status: InvoiceStatus
    issued_at: datetime
    due_date: date
    items: list[InvoiceItemOut] = []

    @computed_field
    @property
    def balance_due(self) -> Decimal:
        diff = Decimal(str(self.total_amount)) - Decimal(str(self.paid_amount))
        return max(Decimal("0.00"), diff.quantize(Decimal("0.01")))


class BatchSkippedAccount(BaseModel):
    account_id: int
    account_number: str
    reason: str


class InvoiceBatchResultOut(BaseModel):
    period: str
    created: list[InvoiceOut]
    skipped: list[BatchSkippedAccount]


# --- Оплаты (Payments) ---


class PaymentCreate(BaseModel):
    amount: Decimal = Field(..., gt=0, examples=["5000.00"])
    payment_method: PaymentMethod = Field(default=PaymentMethod.KASPI)
    reference: str | None = Field(default=None, max_length=64, examples=["KASPI-984512"])


class PaymentOut(ORMBase):
    id: int
    invoice_id: int
    amount: Decimal
    payment_method: PaymentMethod
    reference: str | None
    paid_at: datetime


class PaymentReceiptOut(BaseModel):
    payment: PaymentOut
    invoice_id: int
    invoice_number: str
    invoice_status: InvoiceStatus
    total_amount: Decimal
    paid_amount: Decimal
    balance_due: Decimal


# --- Сводная аналитика (Stats) ---


class ServiceStatsOut(BaseModel):
    service_type: ServiceType
    service_title: str
    unit: str
    total_quantity: Decimal
    total_amount: Decimal


class BillingStatsOut(BaseModel):
    period: str | None
    accounts_total: int
    active_accounts: int
    meters_total: int
    invoices_total: int
    invoices_paid: int
    invoices_partial: int
    invoices_unpaid: int
    total_billed: Decimal
    total_paid: Decimal
    total_debt: Decimal
    collection_rate_percent: float
    by_service: list[ServiceStatsOut]



