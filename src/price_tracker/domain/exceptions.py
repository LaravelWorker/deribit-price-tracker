"""Ошибки предметной области."""


class PriceTrackerError(Exception):
    """Базовая ошибка приложения."""


class PriceProviderError(PriceTrackerError):
    """Источник цен недоступен или вернул некорректный ответ."""


class PriceBufferError(PriceTrackerError):
    """Буфер собранных цен недоступен."""


class PriceStorageError(PriceTrackerError):
    """Хранилище цен недоступно или не приняло запись."""


class PriceNotFoundError(PriceTrackerError):
    """Для тикера ещё нет сохранённых цен."""


class InvalidDateRangeError(PriceTrackerError):
    """Период задан неверно."""
