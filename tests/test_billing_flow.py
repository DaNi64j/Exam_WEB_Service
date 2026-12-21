"""Интеграционные тесты полного цикла Utility Billing API."""

from fastapi.testclient import TestClient


def _create_base_account(client: TestClient, number: str = "LS-0001", area: str = "60.00", residents: int = 2) -> dict:
    res = client.post(
        "/api/v1/accounts",
        json={
            "account_number": number,
            "owner_name": "Тестовый Абонент",
            "address": "г. Алматы, ул. Сатпаева, д. 22",
            "area_sqm": area,
            "residents_count": residents,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_health_and_dashboard_served(client: TestClient) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    dashboard = client.get("/")
    assert dashboard.status_code == 200
    assert "Utility Billing" in dashboard.text


def test_accounts_crud_and_duplicate_conflict(client: TestClient) -> None:
    acc = _create_base_account(client, number="LS-9001")
    acc_id = acc["id"]

    # Повторный номер лицевого счёта запрещён
    dup = client.post(
        "/api/v1/accounts",
        json={
            "account_number": "LS-9001",
            "owner_name": "Другой Владелец",
            "address": "г. Алматы, ул. Абая, д. 1",
            "area_sqm": "45.00",
            "residents_count": 1,
        },
    )
    assert dup.status_code == 409

    # Поиск и обновление
    found = client.get("/api/v1/accounts", params={"search": "LS-9001"})
    assert found.status_code == 200
    assert len(found.json()) == 1

    upd = client.patch(f"/api/v1/accounts/{acc_id}", json={"residents_count": 4})
    assert upd.status_code == 200
    assert upd.json()["residents_count"] == 4

    # Удаление
    deleted = client.delete(f"/api/v1/accounts/{acc_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/accounts/{acc_id}").status_code == 404


def test_meter_readings_delta_and_validations(client: TestClient) -> None:
    acc = _create_base_account(client, number="LS-9002")
    meter = client.post(
        "/api/v1/meters",
        json={
            "account_id": acc["id"],
            "service_type": "cold_water",
            "serial_number": "CW-TEST-01",
            "initial_reading": "100.000",
        },
    ).json()
    mid = meter["id"]

    # Первое показание от initial_reading
    r1 = client.post("/api/v1/readings", json={"meter_id": mid, "period": "2026-10", "value": "108.500"})
    assert r1.status_code == 201
    assert r1.json()["previous_value"] == "100.000"
    assert r1.json()["consumption"] == "8.500"

    # Дубликат за тот же период -> 409
    assert client.post("/api/v1/readings", json={"meter_id": mid, "period": "2026-10", "value": "110.000"}).status_code == 409

    # Показание меньше предыдущего -> 400
    assert client.post("/api/v1/readings", json={"meter_id": mid, "period": "2026-11", "value": "105.000"}).status_code == 400

    # Задний период (раньше последнего 2026-10) -> 400
    assert client.post("/api/v1/readings", json={"meter_id": mid, "period": "2026-09", "value": "109.000"}).status_code == 400

    # Второе валидное показание
    r2 = client.post("/api/v1/readings", json={"meter_id": mid, "period": "2026-11", "value": "115.000"})
    assert r2.status_code == 201
    assert r2.json()["consumption"] == "6.500"

    # Деактивация счётчика блокирует дальнейший ввод
    client.patch(f"/api/v1/meters/{mid}", json={"is_active": False})
    assert client.post("/api/v1/readings", json={"meter_id": mid, "period": "2026-12", "value": "120.000"}).status_code == 400


def test_invoice_generation_all_billing_modes_and_year_rollover(client: TestClient) -> None:
    acc = _create_base_account(client, number="LS-9003", area="50.00", residents=3)

    # Тариф по счётчику (с абонплатой), по площади и по числу жильцов
    client.post(
        "/api/v1/tariffs",
        json={
            "service_type": "gas",
            "title": "Газ",
            "unit": "м³",
            "rate_per_unit": "30.00",
            "fixed_fee": "150.00",
            "billing_mode": "meter",
            "effective_from": "2026-01-01",
        },
    )
    client.post(
        "/api/v1/tariffs",
        json={
            "service_type": "heating",
            "title": "Отопление",
            "unit": "м²",
            "rate_per_unit": "160.00",
            "fixed_fee": "0.00",
            "billing_mode": "area",
            "effective_from": "2026-01-01",
        },
    )
    client.post(
        "/api/v1/tariffs",
        json={
            "service_type": "cold_water",
            "title": "Водоснабжение (норматив)",
            "unit": "чел.",
            "rate_per_unit": "400.00",
            "fixed_fee": "0.00",
            "billing_mode": "per_resident",
            "effective_from": "2026-01-01",
        },
    )

    meter = client.post(
        "/api/v1/meters",
        json={
            "account_id": acc["id"],
            "service_type": "gas",
            "serial_number": "GS-TEST-01",
            "initial_reading": "10.000",
        },
    ).json()
    client.post("/api/v1/readings", json={"meter_id": meter["id"], "period": "2026-12", "value": "25.000"})

    inv_res = client.post("/api/v1/invoices/generate", json={"account_id": acc["id"], "period": "2026-12"})
    assert inv_res.status_code == 201, inv_res.text
    inv = inv_res.json()

    # Газ: 15 * 30 + 150 = 600.00; Отопление: 50 * 160 = 8000.00; Жильцы: 3 * 400 = 1200.00 -> Итого 9800.00
    assert inv["total_amount"] == "9800.00"
    assert inv["balance_due"] == "9800.00"
    assert inv["due_date"] == "2027-01-25"  # переход декабря на январь следующего года
    assert len(inv["items"]) == 3

    # Повторная генерация за тот же период -> 409
    assert client.post("/api/v1/invoices/generate", json={"account_id": acc["id"], "period": "2026-12"}).status_code == 409


def test_batch_generation_payments_and_stats(client: TestClient) -> None:
    a1 = _create_base_account(client, number="LS-9010", area="40.00")
    a2 = _create_base_account(client, number="LS-9011", area="60.00")

    client.post(
        "/api/v1/tariffs",
        json={
            "service_type": "heating",
            "title": "Отопление",
            "unit": "м²",
            "rate_per_unit": "100.00",
            "billing_mode": "area",
            "effective_from": "2026-01-01",
        },
    )

    batch = client.post("/api/v1/invoices/generate-batch", json={"period": "2026-11"})
    assert batch.status_code == 200
    data = batch.json()
    assert len(data["created"]) == 2
    assert len(data["skipped"]) == 0

    inv1_id = data["created"][0]["id"]  # 4000.00
    inv2_id = data["created"][1]["id"]  # 6000.00

    # Частичная оплата по первой квитанции
    p1 = client.post(f"/api/v1/invoices/{inv1_id}/payments", json={"amount": "1500.00", "payment_method": "kaspi"})
    assert p1.status_code == 201
    assert p1.json()["invoice_status"] == "partial"
    assert p1.json()["balance_due"] == "2500.00"

    # Переплата блокируется
    over = client.post(f"/api/v1/invoices/{inv1_id}/payments", json={"amount": "3000.00"})
    assert over.status_code == 400

    # Полное погашение первой квитанции
    p2 = client.post(f"/api/v1/invoices/{inv1_id}/payments", json={"amount": "2500.00", "payment_method": "card"})
    assert p2.status_code == 201
    assert p2.json()["invoice_status"] == "paid"
    assert p2.json()["balance_due"] == "0.00"

    # Повторная оплата закрытой квитанции блокируется
    assert client.post(f"/api/v1/invoices/{inv1_id}/payments", json={"amount": "10.00"}).status_code == 400

    # Проверка сводки по счёту a2 (долг 6000.00)
    summary = client.get(f"/api/v1/accounts/{a2['id']}/summary").json()
    assert summary["balance_due"] == "6000.00"
    assert summary["unpaid_invoices_count"] == 1

    # Проверка общей аналитики (начислено 10000, оплачено 4000 -> 40.0%)
    stats = client.get("/api/v1/stats", params={"period": "2026-11"}).json()
    assert stats["total_billed"] == "10000.00"
    assert stats["total_paid"] == "4000.00"
    assert stats["total_debt"] == "6000.00"
    assert stats["collection_rate_percent"] == 40.0
    assert stats["invoices_paid"] == 1
    assert stats["invoices_unpaid"] == 1
    assert len(stats["by_service"]) == 1
    assert inv2_id != inv1_id
