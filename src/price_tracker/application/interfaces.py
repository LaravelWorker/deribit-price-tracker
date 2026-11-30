"""Интерфейсы внешних зависимостей."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from price_tracker.application.pagination import Pagination
from price_tracker.domain.collected_price import CollectedPrice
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


class PriceBuffer(ABC):
    """Промежуточное место для собранных цен. При сбое выбрасывает PriceBufferError."""

    @abstractmethod
    async def add(self, price: CollectedPrice) -> bool:
        """Положить цену; False, если за эту минуту цена тикера уже лежит."""

    @abstractmethod
    async def get_all(self) -> Sequence[CollectedPrice]:
        """Вернуть все цены, не убирая их из буфера."""

    @abstractmethod
    async def remove(self, prices: Sequence[CollectedPrice]) -> None:
        """Убрать цены, которые уже записаны в хранилище."""


class PriceStorage(ABC):
    """Надёжное хранилище собранных цен."""

    @abstractmethod
    async def save(self, prices: Sequence[CollectedPrice]) -> int:
        """Сохранить цены одной транзакцией или выбросить PriceStorageError.

        Цены, минуты которых уже заняты, пропускаются. Возвращает число новых записей.
        """

    @abstractmethod
    async def delete_older_than(self, timestamp: int) -> int:
        """Удалить цены старше указанного времени или выбросить PriceStorageError.

        Возвращает число удалённых записей.
        """


class PriceRepository(ABC):
    """Доступ к сохранённым ценам. Списки отсортированы по возрастанию времени."""

    @abstractmethod
    async def add_many(self, prices: Sequence[CollectedPrice]) -> int:
        """Добавить цены, минуты которых ещё свободны; вернуть число новых записей."""

    @abstractmethod
    async def delete_older_than(self, timestamp: int) -> int:
        """Удалить цены старше указанного времени; вернуть число удалённых записей."""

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
