"""Сбор и запись целиком: локальный HTTP-сервер вместо биржи, настоящие Redis и PostgreSQL."""

from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer, unused_port
from redis.asyncio import Redis

from price_tracker.application.pagination import Pagination
from price_tracker.application.price_collector import CollectionResult
from price_tracker.application.price_saver import SavingResult
from price_tracker.config import Settings
from price_tracker.domain.exceptions import PriceProviderError, PriceStorageError
from price_tracker.domain.price_record import PriceRecord
from price_tracker.domain.ticker import Ticker
from price_tracker.infrastructure.buffer.price_buffer import RedisPriceBuffer
from price_tracker.infrastructure.database.database import Database
from price_tracker.infrastructure.database.price_repository import SqlAlchemyPriceRepository
from price_tracker.infrastructure.database.price_storage import PostgresPriceStorage
from price_tracker.worker.price_cleaning_job import PriceCleaningJob
from price_tracker.worker.price_collection_job import PriceCollectionJob
from price_tracker.worker.price_saving_job import PriceSavingJob
from tests.fakes import FakeClock, PriceRecordFactory


class FakeExchange:
    """Отвечает на запрос индексной цены заданными по очереди телами."""

    def __init__(self, bodies: list[str]) -> None:
        self._bodies = bodies

    async def get_index_price(self, request: web.Request) -> web.Response:
        return web.Response(text=self._bodies.pop(0), content_type="application/json")


@pytest.fixture
def exchange_bodies() -> list[str]:
    return []


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(1_796_029_920)  # 2026-11-30 09:12:00 UTC


@pytest.fixture
async def collection_job(
    settings: Settings, exchange_bodies: list[str], clock: FakeClock, redis: Redis
) -> AsyncIterator[PriceCollectionJob]:
    app = web.Application()
    app.router.add_get("/public/get_index_price", FakeExchange(exchange_bodies).get_index_price)
    async with TestServer(app) as server:
        job_settings = settings.model_copy(update={"deribit_api_url": str(server.make_url(""))})
        yield PriceCollectionJob(job_settings, clock)


@pytest.fixture
def saving_job(settings: Settings, database: Database, redis: Redis) -> PriceSavingJob:
    return PriceSavingJob(settings)


async def saved_prices(database: Database) -> list[PriceRecord]:
    async with database.session() as session:
        return list(await SqlAlchemyPriceRepository(session).get_all(Ticker.BTC_USD, Pagination()))


async def test_price_goes_from_exchange_to_database(
    collection_job: PriceCollectionJob,
    saving_job: PriceSavingJob,
    exchange_bodies: list[str],
    database: Database,
    redis: Redis,
) -> None:
    exchange_bodies.append('{"result": {"index_price": 59295.63}, "usOut": 1796029949058728}')
    record = PriceRecord(Ticker.BTC_USD, Decimal("59295.63"), 1796029949)

    assert await collection_job.execute(Ticker.BTC_USD) == CollectionResult(record, True)
    assert await saved_prices(database) == []
    assert await saving_job.execute() == SavingResult(saved=1, skipped=0)

    assert await saved_prices(database) == [record]
    assert await redis.hlen(RedisPriceBuffer.KEY) == 0


async def test_failed_collection_leaves_no_traces(
    collection_job: PriceCollectionJob, exchange_bodies: list[str], redis: Redis
) -> None:
    exchange_bodies.append('{"error": {"code": 13004, "message": "not_available"}}')

    with pytest.raises(PriceProviderError):
        await collection_job.execute(Ticker.BTC_USD)

    assert await redis.hlen(RedisPriceBuffer.KEY) == 0


async def test_prices_collected_without_database_are_saved_later(
    collection_job: PriceCollectionJob,
    saving_job: PriceSavingJob,
    exchange_bodies: list[str],
    clock: FakeClock,
    settings: Settings,
    database: Database,
) -> None:
    no_database = settings.model_copy(
        update={"postgres_host": "127.0.0.1", "postgres_port": unused_port()}
    )
    collected = []
    for number in range(3):
        us_out = (clock.timestamp + 1) * 1_000_000
        exchange_bodies.append(f'{{"result": {{"index_price": 5929{number}}}, "usOut": {us_out}}}')
        collected.append((await collection_job.execute(Ticker.BTC_USD)).record)
        with pytest.raises(PriceStorageError):
            await PriceSavingJob(no_database).execute()
        clock.timestamp += 60

    assert await saving_job.execute() == SavingResult(saved=3, skipped=0)

    assert await saved_prices(database) == collected


async def test_repeated_collection_is_saved_once_per_minute(
    collection_job: PriceCollectionJob,
    saving_job: PriceSavingJob,
    exchange_bodies: list[str],
    clock: FakeClock,
    database: Database,
) -> None:
    """Второй сбор в ту же минуту пропускается, даже если первая цена уже ушла в базу."""
    exchange_bodies.append('{"result": {"index_price": 59295.63}, "usOut": 1796029914000000}')
    exchange_bodies.append('{"result": {"index_price": 59295.64}, "usOut": 1796029947000000}')
    exchange_bodies.append('{"result": {"index_price": 59295.65}, "usOut": 1796029974000000}')

    first = await collection_job.execute(Ticker.BTC_USD)
    assert await saving_job.execute() == SavingResult(saved=1, skipped=0)
    clock.timestamp += 33
    await collection_job.execute(Ticker.BTC_USD)
    assert await saving_job.execute() == SavingResult(saved=0, skipped=1)
    clock.timestamp += 27
    following = await collection_job.execute(Ticker.BTC_USD)
    assert await saving_job.execute() == SavingResult(saved=1, skipped=0)

    assert await saved_prices(database) == [first.record, following.record]


async def test_prices_are_deleted_after_retention_period(
    settings: Settings, database: Database, clock: FakeClock
) -> None:
    week_ago = clock.timestamp - 7 * 86_400
    expired = [PriceRecordFactory.btc(week_ago - 1), PriceRecordFactory.eth(week_ago - 60)]
    kept = [PriceRecordFactory.btc(week_ago), PriceRecordFactory.btc(clock.timestamp)]
    await PostgresPriceStorage(database).save(
        [PriceRecordFactory.collected(record) for record in expired + kept]
    )
    job = PriceCleaningJob(settings, clock, retention_days=7)

    assert await job.execute() == 2
    assert await job.execute() == 0

    assert await saved_prices(database) == kept
