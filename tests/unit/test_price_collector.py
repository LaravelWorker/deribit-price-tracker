import pytest

from price_tracker.application.price_collector import CollectionResult, PriceCollector
from price_tracker.domain.exceptions import PriceProviderError
from price_tracker.domain.ticker import Ticker
from tests.fakes import FakeClock, FakePriceProvider, InMemoryPriceRepository, PriceRecordFactory

MINUTE_START = 1_795_996_800  # 2026-11-30 00:00:00 UTC


async def test_collect_saves_current_price() -> None:
    record = PriceRecordFactory.btc(timestamp=100)
    repository = InMemoryPriceRepository()
    collector = PriceCollector(FakePriceProvider([record]), repository, FakeClock(MINUTE_START))

    result = await collector.collect(Ticker.BTC_USD)

    assert result == CollectionResult(record, is_saved=True)
    assert repository.records == [record]


async def test_second_collection_in_the_same_minute_is_skipped() -> None:
    first, second = PriceRecordFactory.btc(MINUTE_START), PriceRecordFactory.btc(MINUTE_START + 33)
    repository = InMemoryPriceRepository()
    clock = FakeClock(MINUTE_START)
    await PriceCollector(FakePriceProvider([first]), repository, clock).collect(Ticker.BTC_USD)

    clock.timestamp = MINUTE_START + 59
    result = await PriceCollector(FakePriceProvider([second]), repository, clock).collect(
        Ticker.BTC_USD
    )

    assert result == CollectionResult(second, is_saved=False)
    assert repository.records == [first]


async def test_minute_is_taken_from_collector_clock_not_from_exchange() -> None:
    """Оба сбора попали в одну минуту биржи, но это разные минуты расписания."""
    late, scheduled = (
        PriceRecordFactory.btc(MINUTE_START + 33),
        PriceRecordFactory.btc(MINUTE_START + 54),
    )
    repository = InMemoryPriceRepository()
    clock = FakeClock(MINUTE_START + 39)
    await PriceCollector(FakePriceProvider([late]), repository, clock).collect(Ticker.BTC_USD)

    clock.timestamp = MINUTE_START + 60
    await PriceCollector(FakePriceProvider([scheduled]), repository, clock).collect(Ticker.BTC_USD)

    assert repository.records == [late, scheduled]


async def test_tickers_do_not_block_each_other() -> None:
    btc, eth = PriceRecordFactory.btc(100), PriceRecordFactory.eth(100)
    repository = InMemoryPriceRepository()
    collector = PriceCollector(FakePriceProvider([btc, eth]), repository, FakeClock(MINUTE_START))

    await collector.collect(Ticker.BTC_USD)
    await collector.collect(Ticker.ETH_USD)

    assert repository.records == [btc, eth]


async def test_provider_error_is_propagated_and_nothing_is_saved() -> None:
    repository = InMemoryPriceRepository()
    collector = PriceCollector(FakePriceProvider(), repository, FakeClock(MINUTE_START))

    with pytest.raises(PriceProviderError):
        await collector.collect(Ticker.ETH_USD)

    assert repository.records == []
