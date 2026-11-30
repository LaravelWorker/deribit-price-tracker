"""Сбор цены целиком: локальный HTTP-сервер вместо биржи и настоящий PostgreSQL."""

import os
from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from price_tracker.application.pagination import Pagination
from price_tracker.config import Settings
from price_tracker.domain.exceptions import PriceProviderError
from price_tracker.domain.price_record import PriceRecord
from price_tracker.domain.ticker import Ticker
from price_tracker.infrastructure.database.database import Database
from price_tracker.infrastructure.database.price_repository import SqlAlchemyPriceRepository
from price_tracker.worker.price_collection_job import PriceCollectionJob

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif("TEST_DATABASE_URL" not in os.environ, reason="нет тестовой базы"),
]


class FakeExchange:
    """Отвечает на запрос индексной цены заданными по очереди телами."""

    def __init__(self, bodies: list[str]) -> None:
        self._bodies = bodies

    async def get_index_price(self, request: web.Request) -> web.Response:
        return web.Response(text=self._bodies.pop(0), content_type="application/json")


@pytest.fixture
async def exchange_bodies() -> list[str]:
    return []


@pytest.fixture
async def job(settings: Settings, exchange_bodies: list[str]) -> AsyncIterator[PriceCollectionJob]:
    app = web.Application()
    app.router.add_get("/public/get_index_price", FakeExchange(exchange_bodies).get_index_price)
    async with TestServer(app) as server:
        job_settings = settings.model_copy(update={"deribit_api_url": str(server.make_url(""))})
        yield PriceCollectionJob(job_settings)


async def saved_prices(database: Database) -> list[PriceRecord]:
    async with database.session() as session:
        return list(await SqlAlchemyPriceRepository(session).get_all(Ticker.BTC_USD, Pagination()))


async def test_job_saves_price_from_exchange(
    job: PriceCollectionJob, exchange_bodies: list[str], database: Database
) -> None:
    exchange_bodies.append('{"result": {"index_price": 59295.63}, "usOut": 1796029949058728}')

    record = await job.execute(Ticker.BTC_USD)

    assert record == PriceRecord(Ticker.BTC_USD, Decimal("59295.63"), 1796029949)
    assert await saved_prices(database) == [record]


async def test_failed_attempt_saves_nothing_and_retry_saves_one_price(
    job: PriceCollectionJob, exchange_bodies: list[str], database: Database
) -> None:
    exchange_bodies.append('{"error": {"code": 13004, "message": "not_available"}}')
    exchange_bodies.append('{"result": {"index_price": 59300}, "usOut": 1796029959000000}')

    with pytest.raises(PriceProviderError):
        await job.execute(Ticker.BTC_USD)
    assert await saved_prices(database) == []

    retried = await job.execute(Ticker.BTC_USD)

    assert await saved_prices(database) == [retried]


async def test_same_exchange_second_is_saved_once(
    job: PriceCollectionJob, exchange_bodies: list[str], database: Database
) -> None:
    """Так выглядит задача, выполненная дважды одновременно: биржа назвала одну и ту же секунду."""
    exchange_bodies.append('{"result": {"index_price": 59295.63}, "usOut": 1796029949058728}')
    exchange_bodies.append('{"result": {"index_price": 59295.64}, "usOut": 1796029949900000}')

    first = await job.execute(Ticker.BTC_USD)
    await job.execute(Ticker.BTC_USD)

    assert await saved_prices(database) == [first]
