"""Репозиторий и хранилище проверяются на настоящем PostgreSQL с применёнными миграциями."""

import asyncio
from collections.abc import AsyncIterator
from datetime import date

import pytest
from sqlalchemy import insert, text
from sqlalchemy.ext.asyncio import AsyncSession

from price_tracker.application.pagination import Pagination
from price_tracker.config import Settings
from price_tracker.domain.collected_price import CollectedPrice
from price_tracker.domain.collection_minute import CollectionMinute
from price_tracker.domain.date_range import DateRange
from price_tracker.domain.exceptions import PriceStorageError
from price_tracker.domain.price_record import PriceRecord
from price_tracker.domain.ticker import Ticker
from price_tracker.infrastructure.database.database import Database
from price_tracker.infrastructure.database.models import PriceModel
from price_tracker.infrastructure.database.price_repository import SqlAlchemyPriceRepository
from price_tracker.infrastructure.database.price_storage import PostgresPriceStorage
from tests.fakes import PriceRecordFactory
from tests.moments import Day


@pytest.fixture
async def session(database: Database) -> AsyncIterator[AsyncSession]:
    async with database.session() as session:
        yield session


@pytest.fixture
def repository(session: AsyncSession) -> SqlAlchemyPriceRepository:
    return SqlAlchemyPriceRepository(session)


async def save(repository: SqlAlchemyPriceRepository, *records: PriceRecord) -> int:
    return await repository.add_many([PriceRecordFactory.collected(record) for record in records])


async def test_saved_price_is_returned_unchanged(repository: SqlAlchemyPriceRepository) -> None:
    record = PriceRecordFactory.btc(Day.START, "0.12345678901234567891")

    assert await save(repository, record) == 1

    assert await repository.get_all(Ticker.BTC_USD, Pagination()) == [record]


async def test_second_price_in_the_same_minute_is_skipped(
    repository: SqlAlchemyPriceRepository,
) -> None:
    first = PriceRecordFactory.btc(Day.START, "1")

    assert await save(repository, first) == 1
    assert await save(repository, PriceRecordFactory.btc(Day.START + 59, "2")) == 0

    assert await repository.get_all(Ticker.BTC_USD, Pagination()) == [first]


async def test_taken_minutes_do_not_block_the_rest_of_the_batch(
    repository: SqlAlchemyPriceRepository,
) -> None:
    records = [PriceRecordFactory.btc(Day.START + offset) for offset in (0, 60, 120)]
    await save(repository, records[1])

    assert await save(repository, *records) == 2

    assert await repository.get_all(Ticker.BTC_USD, Pagination()) == records


async def test_other_minute_and_other_ticker_are_saved(
    repository: SqlAlchemyPriceRepository,
) -> None:
    minute, next_minute = CollectionMinute(Day.START), CollectionMinute(Day.START + 60)
    prices = [
        CollectedPrice(PriceRecordFactory.btc(Day.START + 33), minute),
        CollectedPrice(PriceRecordFactory.btc(Day.START + 54), next_minute),
        CollectedPrice(PriceRecordFactory.eth(Day.START + 33), minute),
    ]

    assert await repository.add_many(prices) == 3


async def test_same_exchange_second_is_saved_once(repository: SqlAlchemyPriceRepository) -> None:
    record = PriceRecordFactory.btc(Day.START)
    minutes = [CollectionMinute(Day.START), CollectionMinute(Day.START + 60)]

    assert await repository.add_many([CollectedPrice(record, minute) for minute in minutes]) == 1


async def test_simultaneous_tasks_save_one_price(database: Database) -> None:
    """Обе транзакции открыты одновременно: ни одна не видит запись другой до commit."""
    both_connected = asyncio.Barrier(2)

    async def collect(timestamp: int) -> int:
        async with database.session() as session:
            await session.connection()
            await both_connected.wait()
            return await save(SqlAlchemyPriceRepository(session), PriceRecordFactory.btc(timestamp))

    results = await asyncio.gather(collect(Day.START), collect(Day.START + 1))

    assert sorted(results) == [0, 1]
    async with database.session() as session:
        saved = await SqlAlchemyPriceRepository(session).get_all(Ticker.BTC_USD, Pagination())
    assert len(saved) == 1


async def test_records_without_minute_do_not_conflict(
    session: AsyncSession, repository: SqlAlchemyPriceRepository
) -> None:
    """Так выглядят записи, сделанные до появления колонки collection_minute."""
    old_rows = [
        {"ticker": "btc_usd", "price": 1, "timestamp": Day.START + second} for second in (33, 54)
    ]
    await session.execute(insert(PriceModel), old_rows)

    assert await save(repository, PriceRecordFactory.btc(Day.START)) == 1
    assert len(await repository.get_all(Ticker.BTC_USD, Pagination())) == 3


async def test_get_all_sorts_filters_and_paginates(repository: SqlAlchemyPriceRepository) -> None:
    records = [PriceRecordFactory.btc(Day.START + offset) for offset in (0, 60, 120)]
    await save(repository, *reversed(records), PriceRecordFactory.eth(Day.START))

    assert await repository.get_all(Ticker.BTC_USD, Pagination()) == records
    assert await repository.get_all(Ticker.BTC_USD, Pagination(limit=1, offset=1)) == [records[1]]


async def test_get_latest(repository: SqlAlchemyPriceRepository) -> None:
    newest = PriceRecordFactory.btc(Day.START + 60)
    await save(repository, newest, PriceRecordFactory.btc(Day.START))

    assert await repository.get_latest(Ticker.BTC_USD) == newest
    assert await repository.get_latest(Ticker.ETH_USD) is None


async def test_date_range_bounds(repository: SqlAlchemyPriceRepository) -> None:
    before = PriceRecordFactory.btc(Day.START - 1)
    first = PriceRecordFactory.btc(Day.START)
    last = PriceRecordFactory.btc(Day.START + 86_399)
    after = PriceRecordFactory.btc(Day.START + 86_400)
    await save(repository, before, first, last, after)

    async def find(date_from: date | None, date_to: date | None) -> list[object]:
        date_range = DateRange(date_from=date_from, date_to=date_to)
        return list(await repository.get_by_date_range(Ticker.BTC_USD, date_range, Pagination()))

    assert await find(Day.DATE, Day.DATE) == [first, last]
    assert await find(Day.DATE, None) == [first, last, after]
    assert await find(None, Day.DATE) == [before, first, last]
    assert await find(date.min, date.max) == [before, first, last, after]


async def test_failed_transaction_saves_nothing(database: Database) -> None:
    async def save_then_fail() -> None:
        async with database.session() as session:
            await save(SqlAlchemyPriceRepository(session), PriceRecordFactory.btc(Day.START))
            raise RuntimeError("сбой после записи")

    with pytest.raises(RuntimeError):
        await save_then_fail()

    async with database.session() as session:
        repository = SqlAlchemyPriceRepository(session)
        assert await repository.get_all(Ticker.BTC_USD, Pagination()) == []


async def test_query_hung_after_connection_becomes_storage_error(
    database: Database, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Соединение есть, но запрос не выполняется: таблица заблокирована другой транзакцией."""
    monkeypatch.setattr(Database, "COMMAND_TIMEOUT_SECONDS", 1.0)
    impatient = Database(settings.database_url)
    price = PriceRecordFactory.collected(PriceRecordFactory.btc(Day.START))
    async with database.session() as session:
        await session.execute(text("LOCK TABLE prices IN ACCESS EXCLUSIVE MODE"))
        async with asyncio.timeout(15):
            with pytest.raises(PriceStorageError, match="база недоступна"):
                await PostgresPriceStorage(impatient).save([price])

    assert await PostgresPriceStorage(impatient).save([price]) == 1
    await impatient.dispose()
