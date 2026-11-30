"""Общие фикстуры интеграционных тестов: настоящие PostgreSQL и Redis."""

import os
from collections.abc import AsyncIterator

import pytest
from pydantic import SecretStr
from redis.asyncio import Redis
from sqlalchemy import delete, make_url

from price_tracker.config import Settings
from price_tracker.infrastructure.buffer.price_buffer import RedisPriceBuffer
from price_tracker.infrastructure.database.database import Database
from price_tracker.infrastructure.database.models import PriceModel


@pytest.fixture
def settings() -> Settings:
    """Настройки с тестовыми базой и Redis; если они не заданы, тест пропускается."""
    if not {"TEST_DATABASE_URL", "TEST_REDIS_URL"} <= os.environ.keys():
        pytest.skip("нужны TEST_DATABASE_URL и TEST_REDIS_URL")
    url = make_url(os.environ["TEST_DATABASE_URL"])
    return Settings(
        postgres_host=url.host or "localhost",
        postgres_port=url.port or 5432,
        postgres_user=url.username or "",
        postgres_password=SecretStr(url.password or ""),
        postgres_db=url.database or "",
        price_buffer_url=os.environ["TEST_REDIS_URL"],
    )


@pytest.fixture
async def database(settings: Settings) -> AsyncIterator[Database]:
    """База с пустой таблицей цен; после теста таблица очищается снова."""
    database = Database(settings.database_url)
    try:
        async with database.session() as session:
            await session.execute(delete(PriceModel))
        yield database
        async with database.session() as session:
            await session.execute(delete(PriceModel))
    finally:
        await database.dispose()


@pytest.fixture
async def redis(settings: Settings) -> AsyncIterator[Redis]:
    """Redis без буфера цен; после теста буфер удаляется снова."""
    async with Redis.from_url(settings.price_buffer_url, decode_responses=True) as client:
        await client.delete(RedisPriceBuffer.KEY)
        yield client
        await client.delete(RedisPriceBuffer.KEY)


@pytest.fixture
def buffer(redis: Redis) -> RedisPriceBuffer:
    return RedisPriceBuffer(redis)
