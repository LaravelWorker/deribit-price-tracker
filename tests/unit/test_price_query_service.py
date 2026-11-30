from datetime import date

import pytest

from price_tracker.application.pagination import Pagination
from price_tracker.application.price_query_service import PriceQueryService
from price_tracker.domain.date_range import DateRange
from price_tracker.domain.exceptions import PriceNotFoundError
from price_tracker.domain.ticker import Ticker
from tests.fakes import InMemoryPriceRepository, PriceRecordFactory


async def test_get_all_returns_only_requested_ticker() -> None:
    btc, eth = PriceRecordFactory.btc(100), PriceRecordFactory.eth(100)
    service = PriceQueryService(InMemoryPriceRepository([btc, eth]))

    assert await service.get_all(Ticker.BTC_USD, Pagination()) == [btc]


async def test_get_all_passes_pagination() -> None:
    records = [PriceRecordFactory.btc(timestamp) for timestamp in (100, 160, 220)]
    service = PriceQueryService(InMemoryPriceRepository(records))

    page = await service.get_all(Ticker.BTC_USD, Pagination(limit=1, offset=1))

    assert page == [records[1]]


async def test_get_latest_returns_newest_price() -> None:
    old, new = PriceRecordFactory.btc(100), PriceRecordFactory.btc(160)
    service = PriceQueryService(InMemoryPriceRepository([new, old]))

    assert await service.get_latest(Ticker.BTC_USD) == new


async def test_get_latest_without_data_raises_error() -> None:
    service = PriceQueryService(InMemoryPriceRepository([PriceRecordFactory.eth(100)]))

    with pytest.raises(PriceNotFoundError):
        await service.get_latest(Ticker.BTC_USD)


async def test_get_by_date_range_filters_by_days() -> None:
    day_start = 1_795_996_800
    inside = PriceRecordFactory.btc(day_start)
    outside = PriceRecordFactory.btc(day_start + 86_400)
    service = PriceQueryService(InMemoryPriceRepository([inside, outside]))
    day = date(2026, 11, 30)

    records = await service.get_by_date_range(Ticker.BTC_USD, DateRange(day, day), Pagination())

    assert records == [inside]
