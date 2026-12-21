"""Скрипт заполнения базы данных реалистичными демонстрационными данными (Алматы)."""

import argparse
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.database import Base, SessionLocal, engine, init_db
from app.models import (
    Account,
    BillingMode,
    Meter,
    PaymentMethod,
    ServiceType,
    Tariff,
)
from app.schemas import MeterReadingCreate, PaymentCreate
from app.services.billing import generate_invoice_for_account
from app.services.payments import record_payment
from app.services.readings import submit_reading


def seed_database(reset: bool = False) -> None:
    """Создаёт тарифы, лицевые счета, счётчики, показания, квитанции и оплаты."""
    if reset:
        Base.metadata.drop_all(bind=engine)
    init_db()

    db = SessionLocal()
    try:
        if db.scalar(select(Account.id).limit(1)) is not None:
            print("База данных уже содержит записи. Используйте --reset для пересоздания.")
            return

        # 1. Тарифы ЖКХ (тенге, г. Алматы)
        tariffs = [
            Tariff(
                service_type=ServiceType.COLD_WATER.value,
                title="Холодная вода",
                unit="м³",
                rate_per_unit=Decimal("118.50"),
                fixed_fee=Decimal("0.00"),
                billing_mode=BillingMode.METER.value,
                effective_from=date(2026, 1, 1),
            ),
            Tariff(
                service_type=ServiceType.HOT_WATER.value,
                title="Горячая вода",
                unit="м³",
                rate_per_unit=Decimal("540.00"),
                fixed_fee=Decimal("0.00"),
                billing_mode=BillingMode.METER.value,
                effective_from=date(2026, 1, 1),
            ),
            Tariff(
                service_type=ServiceType.ELECTRICITY.value,
                title="Электроэнергия",
                unit="кВт·ч",
                rate_per_unit=Decimal("31.40"),
                fixed_fee=Decimal("0.00"),
                billing_mode=BillingMode.METER.value,
                effective_from=date(2026, 1, 1),
            ),
            Tariff(
                service_type=ServiceType.GAS.value,
                title="Природный газ",
                unit="м³",
                rate_per_unit=Decimal("34.20"),
                fixed_fee=Decimal("150.00"),
                billing_mode=BillingMode.METER.value,
                effective_from=date(2026, 1, 1),
            ),
            Tariff(
                service_type=ServiceType.HEATING.value,
                title="Центральное отопление",
                unit="м²",
                rate_per_unit=Decimal("165.00"),
                fixed_fee=Decimal("0.00"),
                billing_mode=BillingMode.AREA.value,
                effective_from=date(2026, 1, 1),
            ),
        ]
        db.add_all(tariffs)
        db.commit()

        # 2. Лицевые счета
        accounts_data = [
            Account(
                account_number="LS-1001",
                owner_name="Тимошенко Даниил Геннадьевич",
                address="г. Алматы, ул. Сатпаева, д. 22, кв. 14",
                area_sqm=Decimal("64.50"),
                residents_count=3,
            ),
            Account(
                account_number="LS-1002",
                owner_name="Ахметова Айгуль Сериковна",
                address="г. Алматы, пр. Абая, д. 44, кв. 88",
                area_sqm=Decimal("78.00"),
                residents_count=4,
            ),
            Account(
                account_number="LS-1003",
                owner_name="Нурланов Тимур Ерланович",
                address="г. Алматы, пр. Достык, д. 105, кв. 31",
                area_sqm=Decimal("52.00"),
                residents_count=2,
            ),
            Account(
                account_number="LS-1004",
                owner_name="Соколова Елена Викторовна",
                address="г. Алматы, ул. Розыбакиева, д. 72, кв. 5",
                area_sqm=Decimal("46.50"),
                residents_count=1,
            ),
        ]
        db.add_all(accounts_data)
        db.commit()
        for acc in accounts_data:
            db.refresh(acc)

        a1, a2, a3, a4 = accounts_data

        # 3. Приборы учёта (счётчики)
        meters_spec = [
            (a1.id, ServiceType.COLD_WATER, "CW-2026-1001", Decimal("140.000"), [("2026-10", "149.500"), ("2026-11", "158.200"), ("2026-12", "167.800")]),
            (a1.id, ServiceType.HOT_WATER, "HW-2026-1001", Decimal("82.000"), [("2026-10", "87.400"), ("2026-11", "93.100"), ("2026-12", "99.000")]),
            (a1.id, ServiceType.ELECTRICITY, "EL-2026-1001", Decimal("3420.000"), [("2026-10", "3650.000"), ("2026-11", "3910.000"), ("2026-12", "4195.000")]),

            (a2.id, ServiceType.COLD_WATER, "CW-2026-1002", Decimal("210.000"), [("2026-10", "224.000"), ("2026-11", "239.500"), ("2026-12", "253.000")]),
            (a2.id, ServiceType.HOT_WATER, "HW-2026-1002", Decimal("115.000"), [("2026-10", "123.500"), ("2026-11", "132.000"), ("2026-12", "141.200")]),
            (a2.id, ServiceType.ELECTRICITY, "EL-2026-1002", Decimal("5100.000"), [("2026-10", "5440.000"), ("2026-11", "5810.000"), ("2026-12", "6190.000")]),
            (a2.id, ServiceType.GAS, "GS-2026-1002", Decimal("60.000"), [("2026-10", "74.500"), ("2026-11", "91.000"), ("2026-12", "108.500")]),

            (a3.id, ServiceType.COLD_WATER, "CW-2026-1003", Decimal("95.000"), [("2026-10", "101.200"), ("2026-11", "107.800")]),
            (a3.id, ServiceType.ELECTRICITY, "EL-2026-1003", Decimal("1980.000"), [("2026-10", "2150.000"), ("2026-11", "2340.000")]),

            (a4.id, ServiceType.COLD_WATER, "CW-2026-1004", Decimal("54.000"), [("2026-10", "58.000"), ("2026-11", "62.300")]),
            (a4.id, ServiceType.HOT_WATER, "HW-2026-1004", Decimal("31.000"), [("2026-10", "34.200"), ("2026-11", "37.600")]),
            (a4.id, ServiceType.ELECTRICITY, "EL-2026-1004", Decimal("1240.000"), [("2026-10", "1375.000"), ("2026-11", "1520.000")]),
        ]

        for account_id, svc, serial, initial, readings_list in meters_spec:
            meter = Meter(
                account_id=account_id,
                service_type=svc.value,
                serial_number=serial,
                initial_reading=initial,
                installed_at=date(2025, 9, 1),
            )
            db.add(meter)
            db.commit()
            db.refresh(meter)

            for period, val in readings_list:
                year, month = map(int, period.split("-"))
                submit_reading(
                    db,
                    MeterReadingCreate(
                        meter_id=meter.id,
                        period=period,
                        value=Decimal(val),
                        reading_date=date(year, month, 24),
                    ),
                )

        # 4. Квитанции за 2026-10 (все оплачены полностью)
        methods = [PaymentMethod.KASPI, PaymentMethod.CARD, PaymentMethod.KASPI, PaymentMethod.BANK_TRANSFER]
        for idx, acc in enumerate(accounts_data):
            inv_oct = generate_invoice_for_account(db, acc.id, "2026-10")
            record_payment(
                db,
                inv_oct.id,
                PaymentCreate(
                    amount=Decimal(str(inv_oct.total_amount)),
                    payment_method=methods[idx],
                    reference=f"DEMO-OCT-{acc.account_number}",
                ),
            )

        # 5. Квитанции за 2026-11 (смешанные статусы для наглядности на дашборде)
        inv_nov_1 = generate_invoice_for_account(db, a1.id, "2026-11")
        record_payment(
            db,
            inv_nov_1.id,
            PaymentCreate(
                amount=Decimal(str(inv_nov_1.total_amount)),
                payment_method=PaymentMethod.KASPI,
                reference="DEMO-NOV-LS-1001",
            ),
        )

        inv_nov_2 = generate_invoice_for_account(db, a2.id, "2026-11")
        record_payment(
            db,
            inv_nov_2.id,
            PaymentCreate(
                amount=Decimal("15000.00"),
                payment_method=PaymentMethod.CARD,
                reference="DEMO-NOV-LS-1002-PART",
            ),
        )

        # a3 - остаётся неоплаченной (unpaid)
        generate_invoice_for_account(db, a3.id, "2026-11")

        # a4 - частичная оплата (partial)
        inv_nov_4 = generate_invoice_for_account(db, a4.id, "2026-11")
        record_payment(
            db,
            inv_nov_4.id,
            PaymentCreate(
                amount=Decimal("8000.00"),
                payment_method=PaymentMethod.KASPI,
                reference="DEMO-NOV-LS-1004-PART",
            ),
        )

        print("Демо-данные успешно загружены: 5 тарифов, 4 лицевых счёта, 12 счётчиков, квитанции за 2026-10 и 2026-11.")
        print("Показания за 2026-12 внесены для LS-1001 и LS-1002 - можно сразу протестировать генерацию квитанций за 2026-12!")
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Заполнение БД демонстрационными данными Utility Billing")
    parser.add_argument("--reset", action="store_true", help="Очистить и пересоздать все таблицы перед загрузкой")
    args = parser.parse_args()
    seed_database(reset=args.reset)
