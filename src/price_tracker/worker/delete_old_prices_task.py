"""Задача Celery для удаления устаревших цен."""

import asyncio
import logging

from celery import Task

from price_tracker.domain.exceptions import PriceStorageError
from price_tracker.worker.price_cleaning_job import PriceCleaningJob


class DeleteOldPricesTask(Task):  # type: ignore[type-arg]
    """Удаляет цены, срок хранения которых истёк.

    Если база недоступна, те же цены удалит следующий запуск.
    """

    name = "price_tracker.delete_old_prices"

    def __init__(self, job: PriceCleaningJob) -> None:
        self._job = job
        self._logger = logging.getLogger(type(self).__module__)

    def run(self) -> None:
        """Запустить асинхронное удаление внутри синхронной задачи."""
        try:
            deleted = asyncio.run(self._job.execute())
        except PriceStorageError as error:
            self._logger.warning("Старые цены не удалены: %s", error)
        else:
            self._logger.info("Удалено старых цен: %s", deleted)
