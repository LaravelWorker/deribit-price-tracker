from collections.abc import Sequence

import pytest

from price_tracker.application.price_saver import PriceSaver, SavingResult
from price_tracker.domain.collected_price import CollectedPrice
from price_tracker.domain.exceptions import PriceStorageError
from tests.fakes import FakePriceStorage, InMemoryPriceBuffer, PriceRecordFactory

MINUTE_START = 1_795_996_800  # 2026-11-30 00:00:00 UTC


def collected_btc(minutes: int) -> list[CollectedPrice]:
    """Цены BTC за несколько минут подряд."""
    records = [PriceRecordFactory.btc(MINUTE_START + 60 * number) for number in range(minutes)]
    return [PriceRecordFactory.collected(record) for record in records]


async def test_prices_move_from_buffer_to_storage() -> None:
    prices = collected_btc(minutes=2)
    buffer, storage = InMemoryPriceBuffer(prices), FakePriceStorage()

    result = await PriceSaver(buffer, storage).save_buffered()

    assert result == SavingResult(saved=2, skipped=0)
    assert storage.prices == prices
    assert await buffer.get_all() == []


async def test_empty_buffer_does_not_touch_storage() -> None:
    storage = FakePriceStorage()
    storage.is_available = False

    result = await PriceSaver(InMemoryPriceBuffer(), storage).save_buffered()

    assert result == SavingResult(saved=0, skipped=0)


async def test_hour_without_storage_loses_nothing() -> None:
    """База не работает час: цены копятся, после её возвращения записываются все."""
    prices = collected_btc(minutes=60)
    buffer, storage = InMemoryPriceBuffer(), FakePriceStorage()
    saver = PriceSaver(buffer, storage)
    storage.is_available = False
    for price in prices:
        await buffer.add(price)
        with pytest.raises(PriceStorageError):
            await saver.save_buffered()
    assert storage.prices == []

    storage.is_available = True
    result = await saver.save_buffered()

    assert result == SavingResult(saved=60, skipped=0)
    assert storage.prices == prices
    assert await buffer.get_all() == []


async def test_prices_are_saved_in_batches_and_in_chronological_order() -> None:
    prices = collected_btc(minutes=PriceSaver.BATCH_SIZE + 1)
    storage = FakePriceStorage()

    await PriceSaver(InMemoryPriceBuffer(prices[::-1]), storage).save_buffered()

    assert storage.batch_sizes == [PriceSaver.BATCH_SIZE, 1]
    assert storage.prices == prices


async def test_failure_between_batches_keeps_only_unsaved_prices() -> None:
    class StorageFailingOnSecondBatch(FakePriceStorage):
        async def save(self, prices: Sequence[CollectedPrice]) -> int:
            self.is_available = not self.batch_sizes
            return await super().save(prices)

    prices = collected_btc(minutes=PriceSaver.BATCH_SIZE + 1)
    buffer, storage = InMemoryPriceBuffer(prices), StorageFailingOnSecondBatch()

    with pytest.raises(PriceStorageError):
        await PriceSaver(buffer, storage).save_buffered()

    assert storage.prices == prices[:-1]
    assert await buffer.get_all() == prices[-1:]


async def test_interruption_before_cleanup_does_not_create_duplicates() -> None:
    """Процесс убит после записи в базу, но до очистки буфера."""

    class BufferInterruptedOnce(InMemoryPriceBuffer):
        is_interrupted = False

        async def remove(self, prices: Sequence[CollectedPrice]) -> None:
            if not self.is_interrupted:
                self.is_interrupted = True
                raise ConnectionAbortedError
            await super().remove(prices)

    prices = collected_btc(minutes=3)
    buffer, storage = BufferInterruptedOnce(prices), FakePriceStorage()
    saver = PriceSaver(buffer, storage)
    with pytest.raises(ConnectionAbortedError):
        await saver.save_buffered()

    result = await saver.save_buffered()

    assert result == SavingResult(saved=0, skipped=3)
    assert storage.prices == prices
    assert await buffer.get_all() == []


async def test_price_collected_during_saving_is_kept() -> None:
    """Пока переносится одна цена, в буфер попадает следующая."""
    first, second = collected_btc(minutes=2)
    buffer = InMemoryPriceBuffer([first])

    class StorageWithConcurrentCollection(FakePriceStorage):
        async def save(self, prices: Sequence[CollectedPrice]) -> int:
            await buffer.add(second)
            return await super().save(prices)

    await PriceSaver(buffer, StorageWithConcurrentCollection()).save_buffered()

    assert await buffer.get_all() == [second]
