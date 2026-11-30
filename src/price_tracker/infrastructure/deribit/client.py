"""HTTP-клиент Deribit на aiohttp."""

import json
from decimal import Decimal
from http import HTTPStatus
from typing import ClassVar

import aiohttp

from price_tracker.application.interfaces import PriceProvider
from price_tracker.domain.exceptions import PriceProviderError
from price_tracker.domain.price_record import PriceRecord
from price_tracker.domain.ticker import Ticker
from price_tracker.infrastructure.deribit.schemas import IndexPriceResponse


class DeribitClient(PriceProvider):
    """Получает индексную цену через публичный метод API, ключ не нужен."""

    INDEX_PRICE_PATH: ClassVar[str] = "/public/get_index_price"
    MICROSECONDS_PER_SECOND: ClassVar[int] = 1_000_000
    ERROR_BODY_LIMIT: ClassVar[int] = 200

    def __init__(self, session: aiohttp.ClientSession, api_url: str) -> None:
        self._session = session
        self._index_price_url = f"{api_url.rstrip('/')}{self.INDEX_PRICE_PATH}"

    async def get_current_price(self, ticker: Ticker) -> PriceRecord:
        """Запросить индексную цену тикера."""
        body = await self._fetch(ticker)
        response = self._parse(body)
        return PriceRecord(
            ticker=ticker,
            price=response.result.index_price,
            timestamp=response.us_out // self.MICROSECONDS_PER_SECOND,
        )

    async def _fetch(self, ticker: Ticker) -> str:
        try:
            async with self._session.get(
                self._index_price_url, params={"index_name": ticker.value}
            ) as response:
                body = await response.text()
                status = response.status
        except (aiohttp.ClientError, TimeoutError, UnicodeDecodeError) as error:
            raise PriceProviderError(f"Deribit недоступен: {error!r}") from error
        if status != HTTPStatus.OK:
            raise PriceProviderError(f"Deribit ответил кодом {status}: {self._shorten(body)}")
        return body

    def _parse(self, body: str) -> IndexPriceResponse:
        try:
            # parse_float=Decimal: цена не проходит через float и не теряет точность.
            return IndexPriceResponse.model_validate(json.loads(body, parse_float=Decimal))
        except (ValueError, ArithmeticError, RecursionError) as error:
            # ValueError: невалидный JSON, непрошедшая проверку схема (ValidationError — его
            # подкласс) или слишком длинное число. ArithmeticError: Decimal не вместил
            # показатель степени. RecursionError: слишком глубокая вложенность.
            raise PriceProviderError(
                f"Некорректный ответ Deribit: {self._shorten(body)}"
            ) from error

    def _shorten(self, body: str) -> str:
        return body[: self.ERROR_BODY_LIMIT]
