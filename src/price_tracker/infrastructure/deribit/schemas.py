"""Структура ответа метода public/get_index_price."""

from decimal import Decimal

from pydantic import BaseModel, Field, PositiveInt


class IndexPriceResult(BaseModel):
    """Полезная часть ответа."""

    index_price: Decimal = Field(gt=0, allow_inf_nan=False)


class IndexPriceResponse(BaseModel):
    """Ответ JSON-RPC; us_out — время ответа биржи в микросекундах."""

    result: IndexPriceResult
    us_out: PositiveInt = Field(alias="usOut")
