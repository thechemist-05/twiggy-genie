.PHONY: install migrate seed serve test lint check eval web web-check
install: ; cd backend && uv sync
migrate: ; cd backend && uv run alembic upgrade head
seed: migrate ; cd backend && uv run python -m app.ingest --data-dir ../data/raw --report-dir ../reports
serve: ; cd backend && uv run uvicorn app.main:app --port 8000 --no-access-log
test: ; cd backend && uv run pytest
lint: ; cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app evals
check: lint test
eval: ; cd backend && uv run python -m evals.run
web: ; cd frontend && npm install && npm run dev
web-check: ; cd frontend && npm ci && npm run lint && npm run build && npm test
