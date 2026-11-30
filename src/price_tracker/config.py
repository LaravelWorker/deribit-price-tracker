"""Настройки приложения, читаются из переменных окружения."""

from pydantic import PositiveFloat, SecretStr
from pydantic_settings import BaseSettings
from sqlalchemy import URL


class Settings(BaseSettings):
    """Единый источник конфигурации для API, worker и миграций.

    Экземпляр создаётся только в точках входа и передаётся дальше через конструкторы.
    """

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str
    postgres_password: SecretStr
    postgres_db: str

    celery_broker_url: str = "redis://localhost:6379/0"
    price_buffer_url: str = "redis://localhost:6379/1"

    deribit_api_url: str = "https://www.deribit.com/api/v2"
    deribit_timeout_seconds: PositiveFloat = 10.0

    @property
    def database_url(self) -> URL:
        """Адрес базы; URL.create экранирует спецсимволы в пароле."""
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )
