import pytest
from pydantic import ValidationError

from price_tracker.config import Settings


@pytest.fixture(autouse=True)
def environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"):
        monkeypatch.setenv(name, "test")
    monkeypatch.delenv("PRICE_RETENTION_DAYS", raising=False)


def test_prices_are_kept_forever_by_default() -> None:
    assert Settings().price_retention_days is None


def test_empty_variable_means_not_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRICE_RETENTION_DAYS", "")

    assert Settings().price_retention_days is None


def test_retention_is_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRICE_RETENTION_DAYS", "7")

    assert Settings().price_retention_days == 7


@pytest.mark.parametrize("value", ["0", "-1", "неделя"])
def test_invalid_retention_is_rejected(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("PRICE_RETENTION_DAYS", value)

    with pytest.raises(ValidationError):
        Settings()
