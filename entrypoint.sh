#!/bin/sh
set -e

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
    echo "Running Django database migrations..."
    python manage.py migrate --noinput
fi

exec "$@"
