# Utility Billing — Коммунальные показания и начисления

Экзаменационный веб-сервис по **Билету №8 — Utility Billing**.  
**Автор:** Тимошенко Даниил Геннадьевич · Группа 37 · Satbayev University

Веб-сервис реализует полный цикл коммунального биллинга: учёт лицевых счетов и приборов учёта, валидированный приём показаний, автоматический расчёт ежемесячных квитанций по действующим тарифам, приём частичных/полных оплат и сводную аналитику собираемости.

---

## Возможности сервиса

- **Реестр абонентов, тарифов и приборов учёта** — полный CRUD, поиск по номеру счёта / ФИО / адресу, сводка долга по лицевому счёту.
- **Умный приём показаний счётчиков** — расчёт расхода (`Δ = текущее − предыдущее`), запрет показаний меньше предыдущего значения, запрет дубликатов за один период `YYYY-MM`, защита от ввода задним числом и на неактивные счётчики.
- **Движок расчёта квитанций** — поддержка трёх режимов тарификации:
  - `meter` — по фактическому расходу счётчика (+ опциональная абонплата);
  - `area` — по площади квартиры в м² (например, центральное отопление);
  - `per_resident` — по числу проживающих.
  - Точная финансовая арифметика (`Decimal` / `Numeric`), построчная детализация услуг, автоматический срок оплаты (25-е число следующего месяца) и массовая генерация квитанций за месяц.
- **Оплаты и статусы** — частичные и полные оплаты (`Kaspi`, карта, перевод, наличные), защита от переплаты, автоматические переходы `unpaid → partial → paid`.
- **Веб-интерфейс (`/`) и OpenAPI/Swagger (`/docs`)** — лёгкая панель управления поверх REST API без сторонних фронтенд-фреймворков.

---

## Технологический стек и архитектура

- **Backend:** Python 3.13, FastAPI, Pydantic v2, Uvicorn
- **Database / ORM:** SQLAlchemy 2.0, SQLite (`PRAGMA foreign_keys=ON`, легко переключается на PostgreSQL через `DATABASE_URL`)
- **Frontend:** Vanilla HTML5 / CSS3 / JS (`app/static/`)
- **Testing & Ops:** Pytest + HTTPX `TestClient`, Docker / Docker Compose

```text
Exam_WEB_Service/
├── app/
│   ├── main.py                # Точка входа FastAPI, lifespan, раздача UI
│   ├── config.py              # Настройки и переменные окружения
│   ├── database.py            # Движок SQLAlchemy 2.0 и dependency get_db
│   ├── models.py              # 7 ORM-моделей с ограничениями целостности
│   ├── schemas.py             # Pydantic v2 схемы запросов и ответов
│   ├── routers/               # HTTP-слой: accounts, tariffs, meters, readings, invoices, payments, stats
│   ├── services/              # Слой бизнес-логики: readings, billing, payments
│   └── static/                # Веб-панель управления (index.html, styles.css, app.js)
├── tests/                     # Интеграционные автотесты (pytest)
├── seed.py                    # Заполнение БД реалистичными демо-данными (г. Алматы)
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

### Модель данных (7 сущностей)

`Account` (1:N) → `Meter` (1:N) → `MeterReading`  
`Account` (1:N) → `Invoice` (1:N) → `InvoiceItem` & `Payment`  
`Tariff` — версионируемые тарифы по `service_type` и `effective_from`.

---

## Быстрый старт

### Вариант 1: Локальный запуск (Python)

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt

# Загрузить демонстрационные данные (5 тарифов, 4 счёта, 12 счётчиков, квитанции)
python seed.py --reset

# Запустить сервер
uvicorn app.main:app --reload
```

После запуска доступны:
- **Веб-панель:** http://127.0.0.1:8000/
- **Swagger UI:** http://127.0.0.1:8000/docs
- **ReDoc:** http://127.0.0.1:8000/redoc

### Вариант 2: Запуск в Docker

```bash
docker compose up --build
```

Контейнер автоматически загрузит демо-данные (если БД пуста) и поднимет сервис на порту `8000`.

---

## Основные эндпоинты REST API (`/api/v1`)

| Группа | Метод и путь | Назначение |
|---|---|---|
| **Система** | `GET /api/v1/health` | Проверка работоспособности сервиса |
| **Лицевые счета** | `GET / POST /api/v1/accounts` | Список (с поиском) и создание счёта |
| | `GET / PATCH / DELETE /api/v1/accounts/{id}` | Просмотр, изменение, удаление |
| | `GET /api/v1/accounts/{id}/summary` | Сводка: счётчики, начислено, оплачено, долг |
| **Тарифы** | `GET / POST /api/v1/tariffs`, `GET / PATCH /api/v1/tariffs/{id}` | Управление тарифами ЖКХ |
| **Счётчики** | `GET / POST /api/v1/meters`, `GET / PATCH /api/v1/meters/{id}` | Регистрация и статус приборов учёта |
| **Показания** | `GET / POST /api/v1/readings` | История и передача показаний с валидацией |
| | `GET /api/v1/readings/meter/{meter_id}/latest` | Последнее зафиксированное показание |
| **Квитанции** | `GET /api/v1/invoices`, `GET /api/v1/invoices/{id}` | Список и построчная детализация квитанций |
| | `POST /api/v1/invoices/generate` | Расчёт квитанции по счёту за `YYYY-MM` |
| | `POST /api/v1/invoices/generate-batch` | Массовый расчёт по всем активным счетам |
| **Оплаты** | `POST /api/v1/invoices/{id}/payments` | Внесение частичной или полной оплаты |
| | `GET /api/v1/payments` | История платежей |
| **Аналитика** | `GET /api/v1/stats` | Сводка собираемости, долга и услуг |

---

## Пример полного цикла через `curl`

```bash
# 1. Передать показания счётчика #1 за декабрь 2026
curl -X POST http://127.0.0.1:8000/api/v1/readings \
  -H "Content-Type: application/json" \
  -d '{"meter_id": 1, "period": "2026-12", "value": "169.500"}'

# 2. Сформировать квитанцию по счёту #1 за 2026-12
curl -X POST http://127.0.0.1:8000/api/v1/invoices/generate \
  -H "Content-Type: application/json" \
  -d '{"account_id": 1, "period": "2026-12"}'

# 3. Внести оплату по квитанции #9 через Kaspi
curl -X POST http://127.0.0.1:8000/api/v1/invoices/9/payments \
  -H "Content-Type: application/json" \
  -d '{"amount": "10000.00", "payment_method": "kaspi"}'

# 4. Получить сводную аналитику
curl http://127.0.0.1:8000/api/v1/stats
```

---

## Автотесты

```powershell
pytest -v
```

Тесты используют изолированную временную SQLite БД на каждый тест и проверяют CRUD, валидации показаний, расчёт всех режимов тарификации, переходы статусов оплат, защиту от переплаты и агрегацию статистики.
