"""Структура ответа метода public/get_index_price.

Пределы не дают принять значение, которое не поместится в базу: оно застряло бы
в буфере и задержало остальные цены.
"""

from decimal import Decimal

from pydantic import BaseModel, Field


class IndexPriceResult(BaseModel):
    """Полезная часть ответа."""

    index_price: Decimal = Field(gt=0, max_digits=40, allow_inf_nan=False)


class IndexPriceResponse(BaseModel):
    """Ответ JSON-RPC; us_out — время ответа биржи в микросекундах."""

    result: IndexPriceResult
    us_out: int = Field(alias="usOut", gt=0, lt=2**63)
