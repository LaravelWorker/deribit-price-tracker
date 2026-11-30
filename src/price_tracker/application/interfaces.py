"""Интерфейсы внешних зависимостей."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from price_tracker.application.pagination import Pagination
from price_tracker.domain.collection_minute import CollectionMinute
from price_tracker.domain.date_range import DateRange
from price_tracker.domain.price_record import PriceRecord
from price_tracker.domain.ticker import Ticker


class Clock(ABC):
    """Часы сборщика."""

    @abstractmethod
    def now(self) -> int:
        """Вернуть текущее время, UNIX timestamp в секундах."""


class PriceProvider(ABC):
    """Источник текущих цен."""

    @abstractmethod
    async def get_current_price(self, ticker: Ticker) -> PriceRecord:
        """Вернуть текущую цену или выбросить PriceProviderError."""


class PriceRepository(ABC):
    """Хранилище цен. Списки отсортированы по возрастанию времени."""

    @abstractmethod
    async def add(self, record: PriceRecord, minute: CollectionMinute) -> bool:
        """Сохранить цену, если за эту минуту у тикера её ещё нет.

        Возвращает False, если запись пропущена.
        """

    @abstractmethod
    async def get_all(self, ticker: Ticker, pagination: Pagination) -> Sequence[PriceRecord]:
        """Вернуть сохранённые цены тикера."""

    @abstractmethod
    async def get_latest(self, ticker: Ticker) -> PriceRecord | None:
        """Вернуть самую позднюю цену тикера."""

    @abstractmethod
    async def get_by_date_range(
        self, ticker: Ticker, date_range: DateRange, pagination: Pagination
    ) -> Sequence[PriceRecord]:
        """Вернуть цены тикера за период."""
