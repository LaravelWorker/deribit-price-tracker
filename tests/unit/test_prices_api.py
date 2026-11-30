from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from price_tracker.api.app import ApplicationFactory
from price_tracker.api.dependencies import get_price_query_service
from price_tracker.application.price_query_service import PriceQueryService
from price_tracker.config import Settings
from tests.fakes import InMemoryPriceRepository, PriceRecordFactory
from tests.moments import Day


@pytest.fixture
def repository() -> InMemoryPriceRepository:
    return InMemoryPriceRepository(
        [
            PriceRecordFactory.btc(Day.START - 60, "58000.5"),
            PriceRecordFactory.btc(Day.START, "59000.1"),
            PriceRecordFactory.btc(Day.START + 86_400, "60000"),
        ]
    )


@pytest.fixture
async def client(repository: InMemoryPriceRepository) -> AsyncIterator[AsyncClient]:
    settings = Settings(
        postgres_user="test", postgres_password=SecretStr("test"), postgres_db="test"
    )
    app = ApplicationFactory(settings).create()
    app.dependency_overrides[get_price_query_service] = lambda: PriceQueryService(repository)
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as client:
        yield client


async def test_get_prices_returns_all_records_from_old_to_new(client: AsyncClient) -> None:
    response = await client.get("/api/v1/prices", params={"ticker": "btc_usd"})

    assert response.status_code == 200
    assert response.json() == [
        {"ticker": "btc_usd", "price": "58000.5", "timestamp": Day.START - 60},
        {"ticker": "btc_usd", "price": "59000.1", "timestamp": Day.START},
        {"ticker": "btc_usd", "price": "60000", "timestamp": Day.START + 86_400},
    ]


async def test_get_prices_supports_pagination(client: AsyncClient) -> None:
    params = {"ticker": "btc_usd", "limit": 1, "offset": 1}

    response = await client.get("/api/v1/prices", params=params)

    assert [item["timestamp"] for item in response.json()] == [Day.START]


@pytest.mark.parametrize(
    ("path", "params"),
    [("", {}), ("/by-date", {"date_from": "2026-11-30"})],
)
async def test_default_page_is_one_day_of_records(
    client: AsyncClient, repository: InMemoryPriceRepository, path: str, params: dict[str, str]
) -> None:
    repository.records = [PriceRecordFactory.btc(Day.START + 60 * n) for n in range(1_441)]

    response = await client.get(f"/api/v1/prices{path}", params={"ticker": "btc_usd", **params})

    timestamps = [item["timestamp"] for item in response.json()]
    assert timestamps == [Day.START + 60 * n for n in range(1_440)]


async def test_all_records_can_be_read_page_by_page(
    client: AsyncClient, repository: InMemoryPriceRepository
) -> None:
    repository.records = [PriceRecordFactory.btc(Day.START + 60 * n) for n in range(1_441)]

    second_page = await client.get("/api/v1/prices", params={"ticker": "btc_usd", "offset": 1_440})

    assert [item["timestamp"] for item in second_page.json()] == [Day.START + 60 * 1_440]


async def test_defaults_are_shown_in_documentation(client: AsyncClient) -> None:
    schema = (await client.get("/openapi.json")).json()
    parameters = schema["paths"]["/api/v1/prices"]["get"]["parameters"]

    defaults = {item["name"]: item["schema"].get("default") for item in parameters}
    assert defaults == {"ticker": None, "limit": 1_440, "offset": 0}


async def test_get_prices_without_data_returns_empty_list(client: AsyncClient) -> None:
    response = await client.get("/api/v1/prices", params={"ticker": "eth_usd"})

    assert response.status_code == 200
    assert response.json() == []


async def test_get_latest_price(client: AsyncClient) -> None:
    response = await client.get("/api/v1/prices/latest", params={"ticker": "btc_usd"})

    assert response.status_code == 200
    assert response.json()["timestamp"] == Day.START + 86_400


async def test_get_latest_price_without_data_returns_404(client: AsyncClient) -> None:
    response = await client.get("/api/v1/prices/latest", params={"ticker": "eth_usd"})

    assert response.status_code == 404
    assert "eth_usd" in response.json()["detail"]


async def test_get_prices_by_date_includes_both_bounds(client: AsyncClient) -> None:
    params = {"ticker": "btc_usd", "date_from": "2026-11-30", "date_to": "2026-11-30"}

    response = await client.get("/api/v1/prices/by-date", params=params)

    assert [item["timestamp"] for item in response.json()] == [Day.START]


async def test_period_without_prices_returns_empty_list(client: AsyncClient) -> None:
    params = {"ticker": "btc_usd", "date_from": "2027-01-01"}

    response = await client.get("/api/v1/prices/by-date", params=params)

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize(
    "dates",
    [
        {},
        {"date_from": "2026-12-01", "date_to": "2026-11-30"},
        {"date_from": "30.11.2026"},
    ],
)
async def test_invalid_dates_return_422(client: AsyncClient, dates: dict[str, str]) -> None:
    response = await client.get("/api/v1/prices/by-date", params={"ticker": "btc_usd", **dates})

    assert response.status_code == 422


@pytest.mark.parametrize("path", ["", "/latest", "/by-date"])
@pytest.mark.parametrize("params", [{}, {"ticker": "doge_usd"}])
async def test_ticker_is_required_and_validated(
    client: AsyncClient, path: str, params: dict[str, str]
) -> None:
    query = {"date_from": "2026-11-30", **params}

    response = await client.get(f"/api/v1/prices{path}", params=query)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", "ticker"]


@pytest.mark.parametrize("pagination", [{"limit": 0}, {"limit": 10_001}, {"offset": -1}])
async def test_invalid_pagination_returns_422(
    client: AsyncClient, pagination: dict[str, int]
) -> None:
    response = await client.get("/api/v1/prices", params={"ticker": "btc_usd", **pagination})

    assert response.status_code == 422


async def test_liveness_answers_without_database(client: AsyncClient) -> None:
    response = await client.get("/liveness")

    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


async def test_documentation_contains_only_price_methods(client: AsyncClient) -> None:
    """Задание: все методы GET, у каждого обязательный параметр ticker."""
    paths = (await client.get("/openapi.json")).json()["paths"]

    assert set(paths) == {"/api/v1/prices", "/api/v1/prices/latest", "/api/v1/prices/by-date"}
    for methods in paths.values():
        assert set(methods) == {"get"}
        required = [item["name"] for item in methods["get"]["parameters"] if item["required"]]
        assert required == ["ticker"]
