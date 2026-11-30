"""Сборка приложения Celery."""

from datetime import timedelta
from typing import Any, ClassVar

from celery import Celery
from celery.schedules import crontab

from price_tracker.config import Settings
from price_tracker.domain.ticker import Ticker
from price_tracker.infrastructure.system_clock import SystemClock
from price_tracker.worker.collect_price_task import CollectPriceTask
from price_tracker.worker.price_collection_job import PriceCollectionJob
from price_tracker.worker.price_saving_job import PriceSavingJob
from price_tracker.worker.save_prices_task import SavePricesTask


class CeleryFactory:
    """Создаёт приложение Celery с переданными настройками."""

    # Меньше минуты: после простоя worker не выполняет накопившиеся задачи,
    # иначе он засыпал бы биржу запросами, из которых сохранился бы один.
    COLLECTION_EXPIRES_SECONDS: ClassVar[int] = 50
    # Зависшая задача принудительно завершается и не занимает процесс до следующей минуты.
    TASK_TIME_LIMIT_SECONDS: ClassVar[int] = 50
    # Определяет, как быстро цена появится в API и как скоро после возвращения базы
    # в неё попадут накопленные цены.
    SAVING_INTERVAL_SECONDS: ClassVar[int] = 10

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def create(self) -> Celery:
        """Собрать приложение: настройки, задачи и расписание."""
        celery_app = Celery("price_tracker", broker=self._settings.celery_broker_url)
        celery_app.conf.update(
            timezone="UTC",
            task_ignore_result=True,
            task_time_limit=self.TASK_TIME_LIMIT_SECONDS,
            broker_connection_retry_on_startup=True,
            beat_schedule=self._build_collection_schedule() | self._build_saving_schedule(),
        )
        celery_app.register_task(
            CollectPriceTask(PriceCollectionJob(self._settings, SystemClock()))
        )
        celery_app.register_task(SavePricesTask(PriceSavingJob(self._settings)))
        return celery_app

    def _build_collection_schedule(self) -> dict[str, dict[str, Any]]:
        return {
            f"collect-{ticker}": {
                "task": CollectPriceTask.name,
                "schedule": crontab(minute="*"),
                "args": (ticker.value,),
                "options": {"expires": self.COLLECTION_EXPIRES_SECONDS},
            }
            for ticker in Ticker
        }

    def _build_saving_schedule(self) -> dict[str, dict[str, Any]]:
        return {
            "save-prices": {
                "task": SavePricesTask.name,
                "schedule": timedelta(seconds=self.SAVING_INTERVAL_SECONDS),
                "options": {"expires": self.SAVING_INTERVAL_SECONDS},
            }
        }
