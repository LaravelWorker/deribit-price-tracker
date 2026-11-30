"""Клиент проверяется на локальном HTTP-сервере, сеть не нужна."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from decimal import Decimal

import aiohttp
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer, unused_port

from price_tracker.domain.exceptions import PriceProviderError
from price_tracker.domain.price_record import PriceRecord
from price_tracker.domain.ticker import Ticker
from price_tracker.infrastructure.deribit.client import DeribitClient

type Handler = Callable[[web.Request], Awaitable[web.Response]]


@asynccontextmanager
async def deribit_client(
    handler: Handler, timeout_seconds: float = 5
) -> AsyncIterator[DeribitClient]:
    app = web.Application()
    app.router.add_get("/api/v2/public/get_index_price", handler)
    client_timeout = aiohttp.ClientTimeout(total=timeout_seconds)
    async with TestServer(app) as server, aiohttp.ClientSession(timeout=client_timeout) as session:
        yield DeribitClient(session, str(server.make_url("/api/v2/")))


def respond(body: str, status: int = 200) -> Handler:
    async def handler(request: web.Request) -> web.Response:
        return web.Response(text=body, status=status, content_type="application/json")

    return handler


async def test_returns_price_and_exchange_time_in_seconds() -> None:
    body = '{"result": {"index_price": 59295.63}, "usOut": 1796029949058728}'

    async with deribit_client(respond(body)) as client:
        record = await client.get_current_price(Ticker.BTC_USD)

    assert record == PriceRecord(Ticker.BTC_USD, Decimal("59295.63"), 1796029949)


async def test_price_keeps_precision_beyond_float() -> None:
    body = '{"result": {"index_price": 0.12345678901234567891}, "usOut": 1796029949058728}'

    async with deribit_client(respond(body)) as client:
        record = await client.get_current_price(Ticker.ETH_USD)

    assert record.price == Decimal("0.12345678901234567891")


async def test_sends_ticker_as_index_name() -> None:
    async def handler(request: web.Request) -> web.Response:
        assert request.query["index_name"] == "eth_usd"
        return web.json_response({"result": {"index_price": 1653.21}, "usOut": 1796029949058728})

    async with deribit_client(handler) as client:
        record = await client.get_current_price(Ticker.ETH_USD)

    assert record.ticker is Ticker.ETH_USD


@pytest.mark.parametrize(
    "body",
    [
        "not json",
        "[]",
        "{}",
        '{"result": {"index_price": 59295.63}}',
        '{"result": {"index_price": null}, "usOut": 1}',
        '{"result": {"index_price": -1}, "usOut": 1}',
        '{"result": {"index_price": NaN}, "usOut": 1}',
        '{"result": {"index_price": 1e999999999999999999999}, "usOut": 1}',
        '{"result": {"index_price": 1E+500000}, "usOut": 1}',
        '{"result": {"index_price": 1E-20000}, "usOut": 1}',
        '{"result": {"index_price": 1}, "usOut": 1000000000000000000000000000000}',
        '{"result": {"index_price": 1}, "usOut": ' + "1" * 5000 + "}",
        "[" * 100_000,
    ],
    ids=[
        "not_json",
        "array",
        "empty_object",
        "no_us_out",
        "null_price",
        "negative_price",
        "nan_price",
        "exponent_too_large",
        "price_too_large_for_database",
        "price_too_precise_for_database",
        "time_too_large_for_database",
        "integer_too_long",
        "nesting_too_deep",
    ],
)
async def test_malformed_body_raises_provider_error(body: str) -> None:
    async with deribit_client(respond(body)) as client:
        with pytest.raises(PriceProviderError, match="Некорректный ответ"):
            await client.get_current_price(Ticker.BTC_USD)


async def test_error_status_raises_provider_error() -> None:
    body = '{"error": {"code": -32602, "message": "Invalid params"}}'

    async with deribit_client(respond(body, status=400)) as client:
        with pytest.raises(PriceProviderError, match="кодом 400"):
            await client.get_current_price(Ticker.BTC_USD)


async def test_timeout_raises_provider_error() -> None:
    async def handler(request: web.Request) -> web.Response:
        await asyncio.sleep(1)
        return web.Response()

    async with deribit_client(handler, timeout_seconds=0.05) as client:
        with pytest.raises(PriceProviderError, match="недоступен"):
            await client.get_current_price(Ticker.BTC_USD)


async def test_refused_connection_raises_provider_error() -> None:
    async with aiohttp.ClientSession() as session:
        client = DeribitClient(session, f"http://127.0.0.1:{unused_port()}")
        with pytest.raises(PriceProviderError, match="недоступен"):
            await client.get_current_price(Ticker.BTC_USD)
