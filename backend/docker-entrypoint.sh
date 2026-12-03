#!/usr/bin/env sh
set -eu

if [ "${RUN_MIGRATIONS:-false}" = "true" ]; then
  echo "Applying PostgreSQL Alembic migrations..."
  python -m alembic upgrade head
fi

exec "$@"
