"""Зафиксированная цена валюты."""

from dataclasses import dataclass
from decimal import Decimal

from price_tracker.domain.ticker import Ticker


@dataclass(frozen=True, slots=True)
class PriceRecord:
    """Индексная цена тикера на момент времени (UNIX timestamp в секундах)."""

    ticker: Ticker
    price: Decimal
    timestamp: int
