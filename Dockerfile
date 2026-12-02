FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Unprivileged user: the app never runs as root.
RUN groupadd --system --gid 1000 app \
 && useradd --system --uid 1000 --gid app --create-home app

WORKDIR /app

# Dependencies first so this layer is cached until requirements.txt changes.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY --chown=app:app . .

# Collect static files at build time. collectstatic only needs settings to import, so a
# throwaway key is passed for this one command; it is not stored in the image environment.
RUN SECRET_KEY=build-time-placeholder python manage.py collectstatic --noinput \
 && chown -R app:app /app/staticfiles

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import os,urllib.request; e=os.environ.get; urllib.request.urlopen('http://127.0.0.1:%s/%s/healthz/' % (e('PORT','8000'), e('URL_PREFIX','tools').strip('/')), timeout=4)"

# entrypoint.sh runs migrations, creates the cache table, then execs gunicorn.
CMD ["sh", "entrypoint.sh"]
