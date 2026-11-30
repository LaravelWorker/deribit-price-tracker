"""Буфер цен на Redis."""

from collections.abc import AsyncIterator, Iterator, Sequence
from contextlib import asynccontextmanager, contextmanager
from typing import ClassVar, Self

from redis.asyncio import Redis
from redis.exceptions import RedisError

from price_tracker.application.interfaces import PriceBuffer
from price_tracker.domain.collected_price import CollectedPrice
from price_tracker.domain.exceptions import PriceBufferError
from price_tracker.infrastructure.buffer.schemas import BufferedPrice


class RedisPriceBuffer(PriceBuffer):
    """Хранит цены в хэше Redis, ключ поля — тикер и минута сбора.

    Поэтому за одну минуту в буфере не бывает двух цен тикера, а убрать можно
    ровно те записи, которые уже сохранены: новые при этом не пострадают.
    """

    KEY: ClassVar[str] = "price_buffer"
    TIMEOUT_SECONDS: ClassVar[float] = 5.0

    def __init__(self, client: Redis) -> None:
        self._client = client

    @classmethod
    @asynccontextmanager
    async def open(cls, url: str) -> AsyncIterator[Self]:
        """Подключиться к Redis и закрыть соединение после работы."""
        async with Redis.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=cls.TIMEOUT_SECONDS,
            socket_timeout=cls.TIMEOUT_SECONDS,
        ) as client:
            yield cls(client)

    async def add(self, price: CollectedPrice) -> bool:
        """Положить цену; False, если за эту минуту цена тикера уже лежит."""
        value = BufferedPrice.from_domain(price).model_dump_json()
        with self._redis_errors():
            return bool(await self._client.hsetnx(self.KEY, self._field(price), value))

    async def get_all(self) -> Sequence[CollectedPrice]:
        """Вернуть все цены, не убирая их из буфера."""
        with self._redis_errors():
            values = await self._client.hvals(self.KEY)
        return [BufferedPrice.model_validate_json(value).to_domain() for value in values]

    async def remove(self, prices: Sequence[CollectedPrice]) -> None:
        """Убрать цены, которые уже записаны в хранилище."""
        with self._redis_errors():
            await self._client.hdel(self.KEY, *(self._field(price) for price in prices))

    @staticmethod
    def _field(price: CollectedPrice) -> str:
        return f"{price.record.ticker}:{price.minute.start_timestamp}"

    @staticmethod
    @contextmanager
    def _redis_errors() -> Iterator[None]:
        try:
            yield
        except RedisError as error:
            raise PriceBufferError(f"Буфер цен недоступен: {error!r}") from error
