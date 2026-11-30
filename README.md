# Deribit Price Tracker

Сервис раз в минуту получает индексные цены `btc_usd` и `eth_usd` с биржи [Deribit](https://docs.deribit.com/),
сохраняет их в PostgreSQL и отдаёт через HTTP API.

**Стек:** Python 3.13, FastAPI, Celery, Redis, aiohttp, SQLAlchemy 2 (async) + asyncpg, Alembic, PostgreSQL 17, Docker Compose.

- [Быстрый старт](#быстрый-старт)
- [API](#api)
- [Архитектура](#архитектура)
- [Design decisions](#design-decisions)
- [Тесты и проверки](#тесты-и-проверки)
- [Разработка без Docker](#разработка-без-docker)
- [Эксплуатация](#эксплуатация)

## Быстрый старт

Нужны Git и Docker с Compose v2.

```bash
git clone https://gitlab.com/myworkermailbox2022/deribit-price-tracker.git
cd deribit-price-tracker
cp .env.example .env        # задайте свой POSTGRES_PASSWORD
docker compose up -d --build --wait
```

Миграции применятся автоматически. Первые цены появятся в начале следующей минуты:

```bash
curl "http://localhost:8000/api/v1/prices/latest?ticker=btc_usd"
```

Интерактивная документация (Swagger UI): <http://localhost:8000/docs>.

Остановить: `docker compose down`. Остановить и удалить данные: `docker compose down -v`.

### Настройки

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | нет, обязательны | Доступ к базе |
| `POSTGRES_HOST`, `POSTGRES_PORT` | `localhost`, `5432` | Адрес базы; в Compose задан сервис `db` |
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | Брокер задач; в Compose задан сервис `redis` |
| `DERIBIT_API_URL` | `https://www.deribit.com/api/v2` | Адрес API биржи |
| `DERIBIT_TIMEOUT_SECONDS` | `10` | Таймаут запроса к бирже |
| `API_PORT` | `8000` | Порт API на хост-машине (только Compose) |

## API

Все методы — GET, параметр `ticker` обязателен везде: `btc_usd` или `eth_usd`.

| Метод | Параметры | Результат |
|---|---|---|
| `/api/v1/prices` | `ticker`, `limit`, `offset` | Все сохранённые цены, от старых к новым |
| `/api/v1/prices/latest` | `ticker` | Последняя цена |
| `/api/v1/prices/by-date` | `ticker`, `date_from`, `date_to`, `limit`, `offset` | Цены за период |

- `date_from`, `date_to` — даты `ГГГГ-ММ-ДД` в UTC, обе включительно. Нужна хотя бы одна.
- `limit` (1–10 000) и `offset` необязательны. Без них возвращаются все записи.

```bash
curl "http://localhost:8000/api/v1/prices/by-date?ticker=btc_usd&date_from=2026-11-30&date_to=2026-11-30"
```

```json
[
  {"ticker": "btc_usd", "price": "59208.24", "timestamp": 1796031774}
]
```

| Код | Когда |
|---|---|
| `200` | Успех; если данных нет, списки пустые |
| `404` | `/latest`: для тикера ещё нет цен |
| `422` | Нет `ticker`, неизвестный тикер, неверный период или параметры страницы |

## Архитектура

```
beat ──(каждую минуту)──> redis ──> worker ──> Deribit
                                      │
                                      v
              клиент ──> api ──> PostgreSQL
```

```
src/price_tracker/
├── domain/            # Ticker, PriceRecord, DateRange, ошибки
├── application/       # сценарии PriceCollector, PriceQueryService и интерфейсы
├── infrastructure/
│   ├── deribit/       # DeribitClient (aiohttp)
│   └── database/      # модель, Database, SqlAlchemyPriceRepository
├── api/               # FastAPI: роутеры, зависимости, схемы, обработка ошибок
├── worker/            # Celery: фабрика, задача, расписание
└── config.py          # Settings
migrations/            # Alembic
tests/unit/            # без сети и базы
tests/integration/     # репозиторий на настоящем PostgreSQL
```

Зависимости направлены внутрь: `domain` не знает ни о ком, `application` знает только `domain`,
а `infrastructure`, `api` и `worker` подключаются снаружи. Реализации собираются в одном месте
для каждого процесса: `PriceCollectionJob` у worker и `dependencies.py` у API.

## Design decisions

### Архитектура и код

**Сценарии зависят от интерфейсов `PriceProvider` и `PriceRepository`.** Биржу или базу можно заменить,
не меняя логику, а unit-тесты работают на подменных классах без сети и PostgreSQL.

**Глобальных переменных нет.** Приложения собирают фабрики `ApplicationFactory` и `CeleryFactory`,
настройки создаются в точке входа и передаются через конструкторы. API запускается через `uvicorn --factory`.
Команде `celery -A` нужен объект приложения в модуле, поэтому у worker своя точка входа
`python -m price_tracker.worker`. Роутеры тоже собираются методом, а не на уровне модуля.
Исключение — служебные `revision` и `down_revision` в миграциях: их требует Alembic.

**Репозиторий не делает commit.** Границы транзакции задаёт тот, кто открыл сессию: запрос API или задача
Celery. Так несколько операций можно объединить в одну транзакцию.

### Сбор цен

**Отдельная задача на каждый тикер.** Сбой по ETH не отменяет запись BTC, а повтор затрагивает только
неудавшийся тикер. Альтернатива — одна задача с `asyncio.gather` — потребовала бы своей логики частичных сбоев и повторов.

**Расписание `crontab`, а не интервал.** Сбор происходит в начале каждой минуты и не сдвигается после перезапуска beat.

**Срок годности задачи — 50 секунд.** Если worker простаивал час, в очереди накопятся десятки задач. Без срока
годности он выполнил бы их подряд и записал пачку почти одинаковых текущих цен.

**Две повторные попытки через 10 секунд** при временных сбоях: биржа недоступна или ответила ошибкой, база не отвечает
или ещё запускается. Остальные ошибки не повторяются: они указывают на дефект в коде.

**aiohttp внутри Celery.** Задачи Celery синхронные, поэтому сценарий запускается через `asyncio.run`.
Соединения aiohttp и asyncpg привязаны к циклу событий, и использовать их в следующем запуске нельзя, поэтому
ресурсы создаются и закрываются внутри задачи. При одном запросе в минуту это незаметно, зато API и worker
используют один и тот же асинхронный репозиторий.

### Данные

**Время берётся у биржи** (`usOut`, переведённое из микросекунд в секунды), а не с нашего сервера. При проверке
часы хост-машины спешили на 6 секунд: локальное время исказило бы данные.

**Цена хранится в `NUMERIC` и обрабатывается как `Decimal`.** JSON разбирается с `parse_float=Decimal`, поэтому
цена ни разу не проходит через `float`. В API она отдаётся строкой, чтобы точность не потерялась на стороне клиента.

**Время хранится в `BIGINT`.** Этого требует задание, а сравнение чисел не зависит от часового пояса.

**Уникальность `(ticker, timestamp)` и `ON CONFLICT DO NOTHING`.** Повтор задачи не создаёт дубль. Индекс этого же
ограничения обслуживает все три запроса, отдельные индексы не нужны.

**Тикер — перечисление в коде, строка в базе.** Неизвестный тикер отсекается с кодом 422. Чтобы добавить валюту,
достаточно строки в `Ticker`: расписание построится само, миграция не нужна.

### API

**Фильтр по дате — период, а не один день.** Период покрывает и один день: `date_from = date_to`.
Границы включены, дни считаются в UTC.

**«Все данные» отдаются целиком, страницы — по желанию.** Так требование выполнено буквально. За год копится
525 600 записей на тикер, поэтому для больших выборок есть `limit` и `offset`.

**404 только для `/latest`.** Отсутствие последней цены — это отсутствие ресурса, а пустой список — нормальный ответ.

### Развёртывание

**Контейнеров больше двух.** В задании предложены два: приложение и база данных. Celery требует ещё брокер, worker и
beat. Запускать их в одном контейнере с API значит терять раздельные логи, перезапуск и масштабирование.
Поэтому образ приложения один, из него запускаются `api`, `worker`, `beat` и одноразовый `migrate`,
рядом работают `db` и `redis`.

**Миграции — отдельный шаг `migrate`.** API и worker стартуют только после его успешного завершения. Если применять
миграции при старте API, несколько его экземпляров запустили бы их одновременно.

**Redis без сохранения на диск.** Задачи живут меньше минуты, терять в очереди нечего.

**Один beat.** Второй экземпляр ставил бы каждую задачу дважды.

## Тесты и проверки

В Docker, локальный Python не нужен. Для тестов поднимается отдельная база в памяти:

```bash
# все тесты: миграции, сверка моделей со схемой, unit и интеграционные
docker compose -f docker-compose.test.yml run --rm --build tests

# только часть
docker compose -f docker-compose.test.yml run --rm --build tests tests/unit

# убрать тестовые контейнеры
docker compose -f docker-compose.test.yml down
```

Локально (Python 3.12+):

```bash
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

pytest tests/unit           # быстрый набор, без сети и базы
ruff check . && ruff format --check .
mypy
```

Интеграционные тесты пропускаются, если не задана `TEST_DATABASE_URL`.

## Разработка без Docker

Нужны запущенные PostgreSQL и Redis. Задайте `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`
в переменных окружения, затем:

```bash
alembic upgrade head
uvicorn --factory price_tracker.api.app:create_app --reload
python -m price_tracker.worker worker --loglevel=INFO   # Windows: добавьте --pool=solo
python -m price_tracker.worker beat --loglevel=INFO
```

## Эксплуатация

```bash
docker compose ps                                # состояние сервисов
docker compose logs -f worker beat               # ход сбора цен
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB" -c "SELECT * FROM prices ORDER BY id DESC LIMIT 10"'
docker compose run --rm migrate alembic current  # версия схемы
```

Новая миграция после изменения моделей создаётся командой `alembic revision --autogenerate -m "описание"`.
