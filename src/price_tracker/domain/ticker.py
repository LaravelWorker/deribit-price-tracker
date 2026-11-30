"""Поддерживаемые валютные пары."""

from enum import StrEnum


class Ticker(StrEnum):
    """Тикер в том виде, в котором его принимает Deribit (index_name)."""

    BTC_USD = "btc_usd"
    ETH_USD = "eth_usd"
