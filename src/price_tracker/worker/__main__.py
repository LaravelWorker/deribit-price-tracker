"""Запуск Celery: python -m price_tracker.worker worker|beat [опции].

Команде celery -A нужен глобальный объект приложения в модуле.
Собственная точка входа позволяет обойтись без него.
"""

import sys

from price_tracker.config import Settings
from price_tracker.worker.celery_app import CeleryFactory


def main() -> None:
    """Создать приложение и передать ему аргументы командной строки."""
    celery_app = CeleryFactory(Settings()).create()
    celery_app.start(sys.argv[1:])


if __name__ == "__main__":
    main()
