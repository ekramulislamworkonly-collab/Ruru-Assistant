#!/usr/bin/env sh
set -eu

if [ "${RUN_MIGRATIONS:-false}" = "true" ]; then
  echo "Applying PostgreSQL Alembic migrations..."
  alembic upgrade head
fi

exec "$@"
