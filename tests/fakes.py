"""Подменные реализации интерфейсов для unit-тестов."""

from collections.abc import Sequence
from decimal import Decimal

from price_tracker.application.interfaces import Clock, PriceProvider, PriceRepository
from price_tracker.application.pagination import Pagination
from price_tracker.domain.collection_minute import CollectionMinute
from price_tracker.domain.date_range import DateRange
from price_tracker.domain.exceptions import PriceProviderError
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


class InMemoryPriceRepository(PriceRepository):
    """Хранит цены в списке и соблюдает контракт репозитория."""

    def __init__(self, records: Sequence[PriceRecord] = ()) -> None:
        self.records = list(records)
        self._collected: set[tuple[Ticker, CollectionMinute]] = set()

    async def add(self, record: PriceRecord, minute: CollectionMinute) -> bool:
        key = (record.ticker, minute)
        if key in self._collected:
            return False
        self._collected.add(key)
        self.records.append(record)
        return True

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
        tail = records[pagination.offset :]
        return tail if pagination.limit is None else tail[: pagination.limit]


class PriceRecordFactory:
    """Создаёт записи с короткой формой записи в тестах."""

    @staticmethod
    def btc(timestamp: int, price: str = "59295.63") -> PriceRecord:
        return PriceRecord(Ticker.BTC_USD, Decimal(price), timestamp)

    @staticmethod
    def eth(timestamp: int, price: str = "1653.21") -> PriceRecord:
        return PriceRecord(Ticker.ETH_USD, Decimal(price), timestamp)
