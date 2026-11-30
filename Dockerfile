# syntax=docker/dockerfile:1

FROM python:3.13-slim AS builder
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /venv
ENV PATH="/venv/bin:$PATH"
WORKDIR /build
COPY pyproject.toml ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/pip pip install .

# Образ для тестов: те же зависимости плюс dev-инструменты.
FROM builder AS test
RUN --mount=type=cache,target=/root/.cache/pip pip install ".[dev]"
COPY alembic.ini ./
COPY migrations ./migrations
COPY tests ./tests

# Основной образ: без исходников сборки и от обычного пользователя.
FROM python:3.13-slim AS runtime
ENV PATH="/venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --create-home --uid 1000 app
WORKDIR /app
COPY --from=builder /venv /venv
COPY alembic.ini ./
COPY migrations ./migrations
USER app
CMD ["uvicorn", "--factory", "price_tracker.api.app:create_app", "--host", "0.0.0.0", "--port", "8000"]
