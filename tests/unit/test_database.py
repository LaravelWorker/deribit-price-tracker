import asyncio

import pytest
from aiohttp.test_utils import unused_port
from sqlalchemy import make_url, text

from price_tracker.infrastructure.database.database import Database


async def test_hung_server_does_not_block_longer_than_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Сервер принимает соединение и молчит: так ведёт себя зависший PostgreSQL."""
    monkeypatch.setattr(Database, "CONNECT_TIMEOUT_SECONDS", 0.1)
    port = unused_port()
    released = asyncio.Event()

    async def stay_silent(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await released.wait()
        writer.close()

    server = await asyncio.start_server(stay_silent, "127.0.0.1", port)
    database = Database(make_url(f"postgresql+asyncpg://user:password@127.0.0.1:{port}/db"))
    try:
        async with asyncio.timeout(5):
            with pytest.raises(TimeoutError):
                async with database.session() as session:
                    await session.execute(text("SELECT 1"))
    finally:
        released.set()
        await database.dispose()
        server.close()
