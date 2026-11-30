"""Буфер проверяется на настоящем Redis."""

import os

import pytest
from aiohttp.test_utils import unused_port
from redis.asyncio import Redis

from price_tracker.domain.exceptions import PriceBufferError
from price_tracker.infrastructure.buffer.price_buffer import RedisPriceBuffer
from tests.fakes import PriceRecordFactory

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif("TEST_REDIS_URL" not in os.environ, reason="нет тестового Redis"),
]

MINUTE_START = 1_795_996_800  # 2026-11-30 00:00:00 UTC


async def test_price_is_returned_unchanged(buffer: RedisPriceBuffer) -> None:
    record = PriceRecordFactory.btc(MINUTE_START, "0.12345678901234567891")
    price = PriceRecordFactory.collected(record)

    assert await buffer.add(price)

    assert await buffer.get_all() == [price]


async def test_first_price_of_the_minute_wins(buffer: RedisPriceBuffer) -> None:
    first = PriceRecordFactory.collected(PriceRecordFactory.btc(MINUTE_START))
    second = PriceRecordFactory.collected(PriceRecordFactory.btc(MINUTE_START + 59))

    assert await buffer.add(first)
    assert not await buffer.add(second)

    assert await buffer.get_all() == [first]


async def test_remove_keeps_other_prices(buffer: RedisPriceBuffer) -> None:
    btc = PriceRecordFactory.collected(PriceRecordFactory.btc(MINUTE_START))
    eth = PriceRecordFactory.collected(PriceRecordFactory.eth(MINUTE_START))
    next_btc = PriceRecordFactory.collected(PriceRecordFactory.btc(MINUTE_START + 60))
    for price in (btc, eth, next_btc):
        await buffer.add(price)

    await buffer.remove([btc, next_btc])

    assert await buffer.get_all() == [eth]


async def test_unavailable_redis_becomes_buffer_error() -> None:
    price = PriceRecordFactory.collected(PriceRecordFactory.btc(MINUTE_START))
    async with RedisPriceBuffer.open(f"redis://127.0.0.1:{unused_port()}/0") as buffer:
        with pytest.raises(PriceBufferError):
            await buffer.add(price)


async def test_unreadable_value_is_not_lost(buffer: RedisPriceBuffer, redis: Redis) -> None:
    """Повреждённая запись даёт заметную ошибку и остаётся на месте."""
    await redis.hset(RedisPriceBuffer.KEY, "btc_usd:0", "не JSON")

    with pytest.raises(ValueError, match="JSON"):
        await buffer.get_all()

    assert await redis.hlen(RedisPriceBuffer.KEY) == 1
