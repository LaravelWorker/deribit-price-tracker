import pytest
from aiohttp.test_utils import unused_port

from price_tracker.domain.exceptions import PriceBufferError
from price_tracker.infrastructure.buffer.price_buffer import RedisPriceBuffer
from tests.fakes import PriceRecordFactory


async def test_unavailable_redis_becomes_buffer_error() -> None:
    price = PriceRecordFactory.collected(PriceRecordFactory.btc(100))
    async with RedisPriceBuffer.open(f"redis://127.0.0.1:{unused_port()}/0") as buffer:
        with pytest.raises(PriceBufferError):
            await buffer.add(price)
