.PHONY: install migrate seed test lint check
install: ; cd backend && uv sync
migrate: ; cd backend && uv run alembic upgrade head
seed: migrate ; cd backend && uv run python -m app.ingest --data-dir ../data/raw --report-dir ../reports
test: ; cd backend && uv run pytest
lint: ; cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app
check: lint test
