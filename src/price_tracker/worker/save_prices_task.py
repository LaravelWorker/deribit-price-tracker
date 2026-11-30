"""Задача Celery для переноса цен из буфера в базу."""

import asyncio
import logging

from celery import Task

from price_tracker.application.price_saver import SavingResult
from price_tracker.domain.exceptions import PriceStorageError
from price_tracker.worker.price_saving_job import PriceSavingJob


class SavePricesTask(Task):  # type: ignore[type-arg]
    """Переносит накопленные цены.

    Недоступная база — ожидаемая ситуация: цены остаются в буфере до следующего запуска,
    повторять задачу незачем.
    """

    name = "price_tracker.save_prices"
    # Зависший перенос не должен занимать процесс, который нужен для сбора.
    time_limit = 30

    def __init__(self, job: PriceSavingJob) -> None:
        self._job = job
        self._logger = logging.getLogger(type(self).__module__)

    def run(self) -> None:
        """Запустить асинхронный перенос внутри синхронной задачи."""
        try:
            result = asyncio.run(self._job.execute())
        except PriceStorageError as error:
            self._logger.warning("Цены остаются в буфере: %s", error)
        else:
            self._log(result)

    def _log(self, result: SavingResult) -> None:
        if result.saved:
            self._logger.info("Записано цен: %s", result.saved)
        if result.skipped:
            self._logger.warning("Пропущено лишних цен: %s", result.skipped)
