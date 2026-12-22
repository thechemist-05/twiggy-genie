#!/bin/sh
# Bring the database up to date, then serve. Both steps are safe to repeat.
set -e
alembic upgrade head
python -m app.ingest --data-dir ../data/raw --report-dir /tmp/reports
exec uvicorn app.main:app --host "${HOST:-0.0.0.0}" --port "${PORT:-8000}" --no-access-log
