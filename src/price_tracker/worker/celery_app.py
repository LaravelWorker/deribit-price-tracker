"""Сборка приложения Celery."""

from typing import Any, ClassVar

from celery import Celery
from celery.schedules import crontab

from price_tracker.config import Settings
from price_tracker.domain.ticker import Ticker
from price_tracker.infrastructure.system_clock import SystemClock
from price_tracker.worker.collect_price_task import CollectPriceTask
from price_tracker.worker.price_collection_job import PriceCollectionJob


class CeleryFactory:
    """Создаёт приложение Celery с переданными настройками."""

    # Меньше минуты: после простоя worker не выполняет накопившиеся задачи,
    # иначе он засыпал бы биржу запросами, из которых сохранился бы один.
    TASK_EXPIRES_SECONDS: ClassVar[int] = 50
    # Зависшая задача принудительно завершается и не занимает процесс до следующей минуты.
    TASK_TIME_LIMIT_SECONDS: ClassVar[int] = 50

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def create(self) -> Celery:
        """Собрать приложение: настройки, задача и расписание."""
        celery_app = Celery("price_tracker", broker=self._settings.celery_broker_url)
        celery_app.conf.update(
            timezone="UTC",
            task_ignore_result=True,
            task_time_limit=self.TASK_TIME_LIMIT_SECONDS,
            broker_connection_retry_on_startup=True,
            beat_schedule=self._build_beat_schedule(),
        )
        job = PriceCollectionJob(self._settings, SystemClock())
        celery_app.register_task(CollectPriceTask(job))
        return celery_app

    def _build_beat_schedule(self) -> dict[str, dict[str, Any]]:
        return {
            f"collect-{ticker}": {
                "task": CollectPriceTask.name,
                "schedule": crontab(minute="*"),
                "args": (ticker.value,),
                "options": {"expires": self.TASK_EXPIRES_SECONDS},
            }
            for ticker in Ticker
        }
