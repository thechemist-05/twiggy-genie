#!/bin/sh
# Runs while Vercel builds the backend: bring the database up to date before the new version serves.
# Migrations use the direct connection where the database also offers a pooled one.
set -e
export DATABASE_URL="${DATABASE_URL_UNPOOLED:-$DATABASE_URL}"
python -m alembic upgrade head
python -m app.ingest --data-dir ../data/raw --report-dir /tmp/reports
