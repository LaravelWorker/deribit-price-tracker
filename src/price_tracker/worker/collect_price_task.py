"""Задача Celery для сбора цены одного тикера."""

import asyncio
import logging
from typing import ClassVar

from celery import Task
from sqlalchemy.exc import DBAPIError

from price_tracker.application.price_collector import CollectionResult
from price_tracker.domain.exceptions import PriceProviderError
from price_tracker.domain.ticker import Ticker
from price_tracker.worker.price_collection_job import PriceCollectionJob


class CollectPriceTask(Task):  # type: ignore[type-arg]
    """Собирает цену одного тикера и повторяет попытку при временных сбоях.

    На каждый тикер ставится отдельная задача: сбой по одной валюте не мешает другой.
    """

    name = "price_tracker.collect_price"
    max_retries = 2
    default_retry_delay = 10

    # DBAPIError целиком: пока PostgreSQL запускается, драйвер отвечает именно этим
    # общим классом. OSError означает, что до базы не удалось достучаться по сети.
    RETRYABLE_ERRORS: ClassVar[tuple[type[Exception], ...]] = (
        PriceProviderError,
        DBAPIError,
        OSError,
    )

    def __init__(self, job: PriceCollectionJob) -> None:
        self._job = job
        self._logger = logging.getLogger(type(self).__module__)

    def run(self, ticker: str) -> None:
        """Запустить асинхронный сбор внутри синхронной задачи."""
        try:
            result = asyncio.run(self._job.execute(Ticker(ticker)))
        except self.RETRYABLE_ERRORS as error:
            raise self.retry(exc=error) from error
        self._log(result)

    def _log(self, result: CollectionResult) -> None:
        record = result.record
        if result.is_saved:
            self._logger.info(
                "Сохранена цена %s: %s на момент %s", record.ticker, record.price, record.timestamp
            )
        else:
            self._logger.warning(
                "Запись цены %s пропущена: за эту минуту она уже есть", record.ticker
            )
