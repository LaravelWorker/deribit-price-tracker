import pytest

from price_tracker.application.price_collector import PriceCollector
from price_tracker.domain.exceptions import PriceProviderError
from price_tracker.domain.ticker import Ticker
from tests.fakes import FakePriceProvider, InMemoryPriceRepository, PriceRecordFactory


async def test_collect_saves_current_price() -> None:
    record = PriceRecordFactory.btc(timestamp=100)
    repository = InMemoryPriceRepository()
    collector = PriceCollector(FakePriceProvider([record]), repository)

    result = await collector.collect(Ticker.BTC_USD)

    assert result == record
    assert repository.records == [record]


async def test_provider_error_is_propagated_and_nothing_is_saved() -> None:
    repository = InMemoryPriceRepository()
    collector = PriceCollector(FakePriceProvider(), repository)

    with pytest.raises(PriceProviderError):
        await collector.collect(Ticker.ETH_USD)

    assert repository.records == []
