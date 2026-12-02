#!/bin/sh
# Container start-up: apply migrations, make sure the rate-limit cache table exists, run gunicorn.
set -e

python manage.py migrate --noinput
python manage.py createcachetable
# Idempotent: matches tools by slug, never duplicates, never overwrites admin edits.
python manage.py seed_tools

# gthread workers: Claude calls take many seconds, so threads keep a worker free for other
# requests while one waits. The long timeout covers the slowest case (retry after a bad reply).
exec gunicorn config.wsgi:application \
  --bind "0.0.0.0:${PORT:-8000}" \
  --worker-class gthread \
  --workers "${WEB_CONCURRENCY:-2}" \
  --threads "${GUNICORN_THREADS:-4}" \
  --timeout "${GUNICORN_TIMEOUT:-300}" \
  --access-logfile - \
  --error-logfile -
