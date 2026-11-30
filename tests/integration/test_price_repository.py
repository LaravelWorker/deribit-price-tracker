"""Репозиторий проверяется на настоящем PostgreSQL с применёнными миграциями."""

import os
from collections.abc import AsyncIterator
from datetime import date

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from price_tracker.application.pagination import Pagination
from price_tracker.domain.date_range import DateRange
from price_tracker.domain.ticker import Ticker
from price_tracker.infrastructure.database.database import Database
from price_tracker.infrastructure.database.price_repository import SqlAlchemyPriceRepository
from tests.fakes import PriceRecordFactory

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif("TEST_DATABASE_URL" not in os.environ, reason="нет тестовой базы"),
]

DAY_START = 1_795_996_800  # 2026-11-30 00:00:00 UTC
DAY = date(2026, 11, 30)


@pytest.fixture
async def session(database: Database) -> AsyncIterator[AsyncSession]:
    async with database.session() as session:
        yield session


@pytest.fixture
def repository(session: AsyncSession) -> SqlAlchemyPriceRepository:
    return SqlAlchemyPriceRepository(session)


async def test_saved_price_is_returned_unchanged(repository: SqlAlchemyPriceRepository) -> None:
    record = PriceRecordFactory.btc(DAY_START, "0.12345678901234567891")

    await repository.add(record)

    assert await repository.get_all(Ticker.BTC_USD, Pagination()) == [record]


async def test_duplicate_moment_is_ignored(repository: SqlAlchemyPriceRepository) -> None:
    first = PriceRecordFactory.btc(DAY_START, "1")

    await repository.add(first)
    await repository.add(PriceRecordFactory.btc(DAY_START, "2"))

    assert await repository.get_all(Ticker.BTC_USD, Pagination()) == [first]


async def test_get_all_sorts_filters_and_paginates(repository: SqlAlchemyPriceRepository) -> None:
    records = [PriceRecordFactory.btc(DAY_START + offset) for offset in (0, 60, 120)]
    for record in [*reversed(records), PriceRecordFactory.eth(DAY_START)]:
        await repository.add(record)

    assert await repository.get_all(Ticker.BTC_USD, Pagination()) == records
    assert await repository.get_all(Ticker.BTC_USD, Pagination(limit=1, offset=1)) == [records[1]]


async def test_get_latest(repository: SqlAlchemyPriceRepository) -> None:
    newest = PriceRecordFactory.btc(DAY_START + 60)
    await repository.add(newest)
    await repository.add(PriceRecordFactory.btc(DAY_START))

    assert await repository.get_latest(Ticker.BTC_USD) == newest
    assert await repository.get_latest(Ticker.ETH_USD) is None


async def test_date_range_bounds(repository: SqlAlchemyPriceRepository) -> None:
    before = PriceRecordFactory.btc(DAY_START - 1)
    first = PriceRecordFactory.btc(DAY_START)
    last = PriceRecordFactory.btc(DAY_START + 86_399)
    after = PriceRecordFactory.btc(DAY_START + 86_400)
    for record in (before, first, last, after):
        await repository.add(record)

    async def find(date_from: date | None, date_to: date | None) -> list[object]:
        date_range = DateRange(date_from=date_from, date_to=date_to)
        return list(await repository.get_by_date_range(Ticker.BTC_USD, date_range, Pagination()))

    assert await find(DAY, DAY) == [first, last]
    assert await find(DAY, None) == [first, last, after]
    assert await find(None, DAY) == [before, first, last]
    assert await find(date.min, date.max) == [before, first, last, after]


async def test_failed_transaction_saves_nothing(database: Database) -> None:
    """Сбой после записи откатывает её: повтор задачи не найдёт следов неудачной попытки."""

    async def save_then_fail() -> None:
        async with database.session() as session:
            await SqlAlchemyPriceRepository(session).add(PriceRecordFactory.btc(DAY_START))
            raise RuntimeError("сбой после записи")

    with pytest.raises(RuntimeError):
        await save_then_fail()

    async with database.session() as session:
        repository = SqlAlchemyPriceRepository(session)
        assert await repository.get_all(Ticker.BTC_USD, Pagination()) == []
