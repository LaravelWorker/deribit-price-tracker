import pytest

from price_tracker.application.price_collector import CollectionResult, PriceCollector
from price_tracker.domain.collected_price import CollectedPrice
from price_tracker.domain.collection_minute import CollectionMinute
from price_tracker.domain.exceptions import PriceProviderError
from price_tracker.domain.ticker import Ticker
from tests.fakes import FakeClock, FakePriceProvider, InMemoryPriceBuffer, PriceRecordFactory

MINUTE_START = 1_795_996_800  # 2026-11-30 00:00:00 UTC


async def test_price_is_buffered_with_collector_minute() -> None:
    record = PriceRecordFactory.btc(timestamp=MINUTE_START - 6)
    buffer = InMemoryPriceBuffer()
    collector = PriceCollector(FakePriceProvider([record]), buffer, FakeClock(MINUTE_START + 1))

    result = await collector.collect(Ticker.BTC_USD)

    assert result == CollectionResult(record, is_buffered=True)
    assert await buffer.get_all() == [CollectedPrice(record, CollectionMinute(MINUTE_START))]


async def test_second_collection_in_the_same_minute_is_skipped() -> None:
    first, second = PriceRecordFactory.btc(MINUTE_START), PriceRecordFactory.btc(MINUTE_START + 33)
    buffer = InMemoryPriceBuffer()
    clock = FakeClock(MINUTE_START)
    await PriceCollector(FakePriceProvider([first]), buffer, clock).collect(Ticker.BTC_USD)

    clock.timestamp = MINUTE_START + 59
    collector = PriceCollector(FakePriceProvider([second]), buffer, clock)
    result = await collector.collect(Ticker.BTC_USD)

    assert result == CollectionResult(second, is_buffered=False)
    assert [price.record for price in await buffer.get_all()] == [first]


async def test_minute_is_taken_from_collector_clock_not_from_exchange() -> None:
    """Оба сбора попали в одну минуту биржи, но это разные минуты расписания."""
    late = PriceRecordFactory.btc(MINUTE_START + 33)
    scheduled = PriceRecordFactory.btc(MINUTE_START + 54)
    buffer = InMemoryPriceBuffer()
    clock = FakeClock(MINUTE_START + 39)
    await PriceCollector(FakePriceProvider([late]), buffer, clock).collect(Ticker.BTC_USD)

    clock.timestamp = MINUTE_START + 60
    await PriceCollector(FakePriceProvider([scheduled]), buffer, clock).collect(Ticker.BTC_USD)

    assert [price.record for price in await buffer.get_all()] == [late, scheduled]


async def test_tickers_do_not_block_each_other() -> None:
    btc, eth = PriceRecordFactory.btc(100), PriceRecordFactory.eth(100)
    buffer = InMemoryPriceBuffer()
    collector = PriceCollector(FakePriceProvider([btc, eth]), buffer, FakeClock(MINUTE_START))

    await collector.collect(Ticker.BTC_USD)
    await collector.collect(Ticker.ETH_USD)

    assert [price.record for price in await buffer.get_all()] == [btc, eth]


async def test_provider_error_is_propagated_and_nothing_is_buffered() -> None:
    buffer = InMemoryPriceBuffer()
    collector = PriceCollector(FakePriceProvider(), buffer, FakeClock(MINUTE_START))

    with pytest.raises(PriceProviderError):
        await collector.collect(Ticker.ETH_USD)

    assert await buffer.get_all() == []
