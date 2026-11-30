"""Подменные реализации интерфейсов для тестов."""

from collections.abc import Sequence
from decimal import Decimal

from price_tracker.application.interfaces import (
    Clock,
    PriceBuffer,
    PriceProvider,
    PriceRepository,
    PriceStorage,
)
from price_tracker.application.pagination import Pagination
from price_tracker.domain.collected_price import CollectedPrice
from price_tracker.domain.collection_minute import CollectionMinute
from price_tracker.domain.date_range import DateRange
from price_tracker.domain.exceptions import PriceProviderError, PriceStorageError
from price_tracker.domain.price_record import PriceRecord
from price_tracker.domain.ticker import Ticker


class FakeClock(Clock):
    """Показывает заданное время."""

    def __init__(self, timestamp: int) -> None:
        self.timestamp = timestamp

    def now(self) -> int:
        return self.timestamp


class FakePriceProvider(PriceProvider):
    """Отдаёт заранее заданные цены, для остальных тикеров падает."""

    def __init__(self, records: Sequence[PriceRecord] = ()) -> None:
        self._records = {record.ticker: record for record in records}

    async def get_current_price(self, ticker: Ticker) -> PriceRecord:
        if ticker not in self._records:
            raise PriceProviderError("Источник недоступен")
        return self._records[ticker]


class InMemoryPriceBuffer(PriceBuffer):
    """Хранит цены в словаре и соблюдает контракт буфера."""

    def __init__(self, prices: Sequence[CollectedPrice] = ()) -> None:
        self._prices = {self._key(price): price for price in prices}

    async def add(self, price: CollectedPrice) -> bool:
        if self._key(price) in self._prices:
            return False
        self._prices[self._key(price)] = price
        return True

    async def get_all(self) -> Sequence[CollectedPrice]:
        return list(self._prices.values())

    async def remove(self, prices: Sequence[CollectedPrice]) -> None:
        for price in prices:
            self._prices.pop(self._key(price), None)

    @staticmethod
    def _key(price: CollectedPrice) -> tuple[Ticker, CollectionMinute]:
        return price.record.ticker, price.minute


class FakePriceStorage(PriceStorage):
    """Хранит цены в списке; может изображать недоступную базу."""

    def __init__(self) -> None:
        self.is_available = True
        self.prices: list[CollectedPrice] = []
        self.batch_sizes: list[int] = []

    async def save(self, prices: Sequence[CollectedPrice]) -> int:
        if not self.is_available:
            raise PriceStorageError("база недоступна")
        self.batch_sizes.append(len(prices))
        taken = {(price.record.ticker, price.minute) for price in self.prices}
        new = [price for price in prices if (price.record.ticker, price.minute) not in taken]
        self.prices.extend(new)
        return len(new)

    async def delete_older_than(self, timestamp: int) -> int:
        kept = [price for price in self.prices if price.record.timestamp >= timestamp]
        deleted = len(self.prices) - len(kept)
        self.prices = kept
        return deleted


class InMemoryPriceRepository(PriceRepository):
    """Хранит цены в списке и соблюдает контракт репозитория."""

    def __init__(self, records: Sequence[PriceRecord] = ()) -> None:
        self.records = list(records)

    async def add_many(self, prices: Sequence[CollectedPrice]) -> int:
        self.records.extend(price.record for price in prices)
        return len(prices)

    async def delete_older_than(self, timestamp: int) -> int:
        kept = [record for record in self.records if record.timestamp >= timestamp]
        deleted = len(self.records) - len(kept)
        self.records = kept
        return deleted

    async def get_all(self, ticker: Ticker, pagination: Pagination) -> Sequence[PriceRecord]:
        return self._paginate(self._select(ticker), pagination)

    async def get_latest(self, ticker: Ticker) -> PriceRecord | None:
        records = self._select(ticker)
        return records[-1] if records else None

    async def get_by_date_range(
        self, ticker: Ticker, date_range: DateRange, pagination: Pagination
    ) -> Sequence[PriceRecord]:
        start, end = date_range.start_timestamp, date_range.end_timestamp
        records = [
            record
            for record in self._select(ticker)
            if (start is None or record.timestamp >= start)
            and (end is None or record.timestamp < end)
        ]
        return self._paginate(records, pagination)

    def _select(self, ticker: Ticker) -> list[PriceRecord]:
        records = [record for record in self.records if record.ticker == ticker]
        return sorted(records, key=lambda record: record.timestamp)

    @staticmethod
    def _paginate(records: list[PriceRecord], pagination: Pagination) -> list[PriceRecord]:
        return records[pagination.offset : pagination.offset + pagination.limit]


class PriceRecordFactory:
    """Создаёт записи с короткой формой записи в тестах."""

    @staticmethod
    def btc(timestamp: int, price: str = "59295.63") -> PriceRecord:
        return PriceRecord(Ticker.BTC_USD, Decimal(price), timestamp)

    @staticmethod
    def eth(timestamp: int, price: str = "1653.21") -> PriceRecord:
        return PriceRecord(Ticker.ETH_USD, Decimal(price), timestamp)

    @staticmethod
    def collected(record: PriceRecord) -> CollectedPrice:
        """Собранная цена так, будто часы сборщика совпадают с часами биржи."""
        return CollectedPrice(record, CollectionMinute.containing(record.timestamp))
