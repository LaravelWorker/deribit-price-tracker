from unittest.mock import AsyncMock, create_autospec

import pytest
from celery import Celery
from celery.exceptions import Retry
from pydantic import SecretStr
from sqlalchemy.exc import DBAPIError

from price_tracker.application.price_collector import CollectionResult
from price_tracker.config import Settings
from price_tracker.domain.exceptions import PriceProviderError
from price_tracker.domain.ticker import Ticker
from price_tracker.worker.celery_app import CeleryFactory
from price_tracker.worker.collect_price_task import CollectPriceTask
from price_tracker.worker.price_collection_job import PriceCollectionJob
from tests.fakes import PriceRecordFactory


@pytest.fixture
def celery_app() -> Celery:
    settings = Settings(
        postgres_user="test", postgres_password=SecretStr("test"), postgres_db="test"
    )
    return CeleryFactory(settings).create()


@pytest.fixture
def job() -> AsyncMock:
    mock: AsyncMock = create_autospec(PriceCollectionJob, instance=True)
    return mock


def test_schedule_collects_every_ticker_each_minute(celery_app: Celery) -> None:
    entries = list(celery_app.conf.beat_schedule.values())

    assert {entry["args"] for entry in entries} == {("btc_usd",), ("eth_usd",)}
    for entry in entries:
        assert entry["task"] in celery_app.tasks
        assert entry["schedule"].minute == set(range(60))
        assert entry["options"]["expires"] < 60
    assert celery_app.conf.task_time_limit < 60


def test_task_collects_requested_ticker(job: AsyncMock) -> None:
    job.execute.return_value = CollectionResult(PriceRecordFactory.eth(100), is_saved=True)

    CollectPriceTask(job).run("eth_usd")

    job.execute.assert_awaited_once_with(Ticker.ETH_USD)


@pytest.mark.parametrize(("is_saved", "message"), [(True, "Сохранена"), (False, "пропущена")])
def test_log_tells_whether_price_was_saved(
    job: AsyncMock, caplog: pytest.LogCaptureFixture, is_saved: bool, message: str
) -> None:
    job.execute.return_value = CollectionResult(PriceRecordFactory.btc(100), is_saved)

    with caplog.at_level("INFO"):
        CollectPriceTask(job).run("btc_usd")

    assert message in caplog.text


@pytest.mark.parametrize(
    "error",
    [
        PriceProviderError("сбой"),
        ConnectionRefusedError(),
        DBAPIError(None, None, Exception("the database system is starting up")),
    ],
)
def test_temporary_error_schedules_retry(
    job: AsyncMock, error: Exception, monkeypatch: pytest.MonkeyPatch
) -> None:
    job.execute.side_effect = error
    task = CollectPriceTask(job)
    retry = create_autospec(task.retry, side_effect=Retry())
    monkeypatch.setattr(task, "retry", retry)

    with pytest.raises(Retry):
        task.run("btc_usd")

    retry.assert_called_once_with(exc=error)


def test_failing_task_is_attempted_three_times_then_fails(job: AsyncMock) -> None:
    """Настоящий механизм повторов Celery: первая попытка и две повторные."""
    error = PriceProviderError("сбой")
    job.execute.side_effect = error
    task = CollectPriceTask(job)
    Celery("test").register_task(task)

    result = task.apply(args=("btc_usd",))

    assert job.execute.await_count == 3
    assert result.failed()
    assert result.result is error


def test_task_succeeds_when_retry_succeeds(job: AsyncMock) -> None:
    result = CollectionResult(PriceRecordFactory.btc(100), is_saved=True)
    job.execute.side_effect = [PriceProviderError("сбой"), result]
    task = CollectPriceTask(job)
    Celery("test").register_task(task)

    task_result = task.apply(args=("btc_usd",))

    assert job.execute.await_count == 2
    assert task_result.successful()


def test_unexpected_error_is_not_retried(job: AsyncMock) -> None:
    job.execute.side_effect = ZeroDivisionError

    with pytest.raises(ZeroDivisionError):
        CollectPriceTask(job).run("btc_usd")
