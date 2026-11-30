from unittest.mock import AsyncMock, create_autospec

import pytest
from celery import Celery
from celery.exceptions import Retry
from pydantic import SecretStr

from price_tracker.application.price_collector import CollectionResult
from price_tracker.application.price_saver import SavingResult
from price_tracker.config import Settings
from price_tracker.domain.exceptions import (
    PriceBufferError,
    PriceProviderError,
    PriceStorageError,
)
from price_tracker.domain.ticker import Ticker
from price_tracker.worker.celery_app import CeleryFactory
from price_tracker.worker.collect_price_task import CollectPriceTask
from price_tracker.worker.delete_old_prices_task import DeleteOldPricesTask
from price_tracker.worker.price_cleaning_job import PriceCleaningJob
from price_tracker.worker.price_collection_job import PriceCollectionJob
from price_tracker.worker.price_saving_job import PriceSavingJob
from price_tracker.worker.save_prices_task import SavePricesTask
from tests.fakes import PriceRecordFactory


@pytest.fixture
def settings() -> Settings:
    return Settings(postgres_user="test", postgres_password=SecretStr("test"), postgres_db="test")


@pytest.fixture
def celery_app(settings: Settings) -> Celery:
    return CeleryFactory(settings).create()


@pytest.fixture
def job() -> AsyncMock:
    mock: AsyncMock = create_autospec(PriceCollectionJob, instance=True)
    return mock


@pytest.fixture
def saving_job() -> AsyncMock:
    mock: AsyncMock = create_autospec(PriceSavingJob, instance=True)
    return mock


@pytest.fixture
def cleaning_job() -> AsyncMock:
    mock: AsyncMock = create_autospec(PriceCleaningJob, instance=True)
    return mock


def test_schedule_collects_every_ticker_each_minute(celery_app: Celery) -> None:
    entries = [
        entry
        for entry in celery_app.conf.beat_schedule.values()
        if entry["task"] == CollectPriceTask.name
    ]

    assert {entry["args"] for entry in entries} == {("btc_usd",), ("eth_usd",)}
    for entry in entries:
        assert entry["task"] in celery_app.tasks
        assert entry["schedule"].minute == set(range(60))
        assert entry["options"]["expires"] < 60
    assert celery_app.conf.task_time_limit < 60


def test_schedule_saves_prices_several_times_a_minute(celery_app: Celery) -> None:
    entry = celery_app.conf.beat_schedule["save-prices"]

    assert entry["task"] in celery_app.tasks
    assert entry["schedule"].total_seconds() == 10
    assert entry["options"]["expires"] == 10


def test_nothing_is_deleted_by_default(celery_app: Celery) -> None:
    tasks = {entry["task"] for entry in celery_app.conf.beat_schedule.values()}

    assert tasks == {CollectPriceTask.name, SavePricesTask.name}
    assert DeleteOldPricesTask.name not in celery_app.tasks


def test_schedule_deletes_old_prices_hourly_when_retention_is_set(settings: Settings) -> None:
    celery_app = CeleryFactory(settings.model_copy(update={"price_retention_days": 7})).create()
    entry = celery_app.conf.beat_schedule["delete-old-prices"]

    assert entry["task"] in celery_app.tasks
    assert entry["schedule"].minute == {30}
    assert entry["schedule"].hour == set(range(24))
    assert len(celery_app.conf.beat_schedule) == len(Ticker) + 2


def test_collection_does_not_need_database(celery_app: Celery) -> None:
    """Сбор повторяется при сбое биржи или буфера, а ошибки базы до него не доходят."""
    assert set(CollectPriceTask.RETRYABLE_ERRORS) == {PriceProviderError, PriceBufferError}
    assert PriceStorageError not in CollectPriceTask.RETRYABLE_ERRORS


def test_task_collects_requested_ticker(job: AsyncMock) -> None:
    job.execute.return_value = CollectionResult(PriceRecordFactory.eth(100), is_buffered=True)

    CollectPriceTask(job).run("eth_usd")

    job.execute.assert_awaited_once_with(Ticker.ETH_USD)


@pytest.mark.parametrize(("is_buffered", "message"), [(True, "Собрана"), (False, "пропущена")])
def test_log_tells_whether_price_was_buffered(
    job: AsyncMock, caplog: pytest.LogCaptureFixture, is_buffered: bool, message: str
) -> None:
    job.execute.return_value = CollectionResult(PriceRecordFactory.btc(100), is_buffered)

    with caplog.at_level("INFO"):
        CollectPriceTask(job).run("btc_usd")

    assert message in caplog.text


@pytest.mark.parametrize("error", [PriceProviderError("сбой"), PriceBufferError("сбой")])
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
    collected = CollectionResult(PriceRecordFactory.btc(100), is_buffered=True)
    job.execute.side_effect = [PriceProviderError("сбой"), collected]
    task = CollectPriceTask(job)
    Celery("test").register_task(task)

    result = task.apply(args=("btc_usd",))

    assert job.execute.await_count == 2
    assert result.successful()


def test_unexpected_error_is_not_retried(job: AsyncMock) -> None:
    job.execute.side_effect = ZeroDivisionError

    with pytest.raises(ZeroDivisionError):
        CollectPriceTask(job).run("btc_usd")


def test_unavailable_database_is_not_a_task_failure(
    saving_job: AsyncMock, caplog: pytest.LogCaptureFixture
) -> None:
    saving_job.execute.side_effect = PriceStorageError("база недоступна")

    SavePricesTask(saving_job).run()

    assert "Цены остаются в буфере: база недоступна" in caplog.text


@pytest.mark.parametrize(
    ("result", "messages"),
    [
        (SavingResult(saved=2, skipped=0), ["Записано цен: 2"]),
        (SavingResult(saved=1, skipped=3), ["Записано цен: 1", "Пропущено лишних цен: 3"]),
        (SavingResult(saved=0, skipped=0), []),
    ],
)
def test_saving_log(
    saving_job: AsyncMock,
    caplog: pytest.LogCaptureFixture,
    result: SavingResult,
    messages: list[str],
) -> None:
    saving_job.execute.return_value = result

    with caplog.at_level("INFO", logger="price_tracker"):
        SavePricesTask(saving_job).run()

    assert [
        record.getMessage() for record in caplog.records if record.name.startswith("price_tracker")
    ] == messages


def test_deletion_log(cleaning_job: AsyncMock, caplog: pytest.LogCaptureFixture) -> None:
    cleaning_job.execute.return_value = 5

    with caplog.at_level("INFO"):
        DeleteOldPricesTask(cleaning_job).run()

    assert "Удалено старых цен: 5" in caplog.text


def test_failed_deletion_waits_for_next_run(
    cleaning_job: AsyncMock, caplog: pytest.LogCaptureFixture
) -> None:
    cleaning_job.execute.side_effect = PriceStorageError("база недоступна")

    DeleteOldPricesTask(cleaning_job).run()

    assert "Старые цены не удалены: база недоступна" in caplog.text
