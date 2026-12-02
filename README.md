# Automation Prioritizer

A Django web app for solo founders. Enter your business type and weekly tasks (with hours per
week). Claude scores each task for automation potential and estimates hours saved, and the app
shows a ranked list with the best first automation highlighted.

**Stack:** Django 5.2, Django templates, Tailwind CSS (CDN), PostgreSQL (SQLite for local
development), Anthropic API, gunicorn + WhiteNoise, Docker.
See [plan.md](plan.md) for the original project plan.

## Local development

```bash
python3 -m venv .venv            # or: uv venv --python 3.12 .venv
source .venv/bin/activate
pip install -r requirements.txt  # or: uv pip install -r requirements.txt
cp .env.example .env             # keep DEBUG=1 and set ANTHROPIC_API_KEY
python manage.py migrate
python manage.py createcachetable   # table used by the rate limiter
python manage.py createsuperuser    # for /tools/admin/
python manage.py runserver
```

Open http://127.0.0.1:8000/tools/ (the tool catalogue), sign up, and open **Automation Idea Generator**.

**The whole app is served under `/tools/`**: the index page at `/tools/`, the admin at
`/tools/admin/`, accounts at `/tools/accounts/`, the live tool at `/tools/automation-idea-generator/`, static files at
`/tools/static/` and the health check at `/tools/healthz/`. Nothing is served outside the prefix
(`/` returns 404).

Without `DATABASE_URL` the app uses SQLite (`db.sqlite3`), so no database setup is needed.

## Configuration

All settings come from environment variables (a local `.env` file is read in development; it is
git-ignored and excluded from the Docker image).

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | none | **Required when `DEBUG` is off.** The app refuses to start without it, or with a placeholder. |
| `DEBUG` | `False` | Set `1` for local development only. |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated hostnames. `localhost` is always allowed so health checks pass. |
| `CSRF_TRUSTED_ORIGINS` | empty | Comma-separated origins with scheme, e.g. `https://prioritizer.example.com`. |
| `ANTHROPIC_API_KEY` | none | Claude API key. |
| `DATABASE_URL` | SQLite file | e.g. `postgres://user:pass@host:5432/dbname`. Add `?sslmode=require` for an external database. |
| `URL_PREFIX` | `tools` | Path prefix the whole app is served under (leave it as `tools`). |
| `ANTHROPIC_MODEL` | `claude-sonnet-5-5` | Model used for scoring. |
| `AI_RATE_LIMIT_PER_MINUTE` | `5` | AI calls allowed per client IP per minute (`0` disables). |
| `AI_RATE_LIMIT_PER_DAY` | `20` | AI calls allowed per client IP per UTC day (`0` disables). |
| `TRUSTED_PROXY_COUNT` | `1` (`0` when `DEBUG`) | Reverse proxies in front of the app. See "Rate limiting". |
| `SECURE_SSL_REDIRECT` / `SECURE_HSTS_SECONDS` | off / `0` | Optional. Coolify already redirects HTTP to HTTPS. |
| `WEB_CONCURRENCY` / `GUNICORN_THREADS` / `GUNICORN_TIMEOUT` / `PORT` | `2` / `4` / `300` / `8000` | Container tuning. |

Dev-only, for serving through code-server's `/proxy/<port>/`: `FORCE_SCRIPT_NAME=/proxy/8000`,
`BEHIND_PROXY=1`, `PROXY_REWRITES_LOCATION=1` (code-server re-adds the prefix to redirects),
then open `https://<your-code-server-host>/proxy/8000/tools/`. Remove `FORCE_SCRIPT_NAME` to browse
`http://127.0.0.1:8000/tools/` directly.

## Deploying on Coolify

The repo contains a `Dockerfile`; Coolify builds and runs it. The image runs as a non-root user,
runs `collectstatic` at build time, and on every start runs `migrate` and `createcachetable`
before launching gunicorn (`entrypoint.sh`).

1. **Create the database.** In your Coolify project: *New Resource → Database → PostgreSQL*, and
   start it. Copy its **internal** connection URL (the `postgres://...` one on the database page).
2. **Create the application.** *New Resource → Private Repository (with GitHub App)* (or with a
   deploy key), pick this repository and the `main` branch.
   - **Build Pack:** Dockerfile
   - **Ports Exposes:** `8000`
3. **Set the domain** (e.g. `https://example.com`). Coolify issues the TLS certificate. The app
   answers only under `/tools/`, so the site is `https://example.com/tools/`. If you attach the
   domain with a `/tools` path, make sure Coolify does not strip that prefix before forwarding
   (the app expects the full `/tools/...` path); a bare `/` returns 404 by design.
4. **Add environment variables** (Configuration → Environment Variables):

   ```
   SECRET_KEY=<long random string>
   ALLOWED_HOSTS=prioritizer.example.com
   CSRF_TRUSTED_ORIGINS=https://prioritizer.example.com
   ANTHROPIC_API_KEY=<your key>
   DATABASE_URL=<internal postgres URL from step 1>
   ```

   Generate a secret key with
   `python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"`.
   Do not set `DEBUG`. The secrets are only needed at runtime, not at build time.
   If Cloudflare also proxies the domain, add `TRUSTED_PROXY_COUNT=2`.
5. **Health check** (Configuration → Healthcheck): path **`/tools/healthz/`**, port `8000`. The
   endpoint does not touch the database. (Coolify's default path `/` would return 404.)
6. **Deploy.** The first start creates the tables and the rate-limit cache table.
7. **Create the admin user:** open the application's *Terminal* in Coolify and run
   `python manage.py createsuperuser`, then sign in at `/tools/admin/`.
8. **Updates:** push to `main` and redeploy (enable the webhook for automatic deploys).

Notes:
- Keep the app and database on the same Coolify network so the internal URL resolves.
- Migrations run at container start. With more than one replica, deploy them one at a time.
- Static files are served by WhiteNoise from the image; no volume is needed. The database is the
  only state, so back up the Postgres resource.

## Rate limiting

Every call that reaches Claude is limited **per client IP**: `AI_RATE_LIMIT_PER_MINUTE` per
minute, plus a daily cap of `AI_RATE_LIMIT_PER_DAY` (per UTC day). Only submissions that pass form
validation count, so typos don't use quota. Over the limit the user gets a `429` page with a
message and `Retry-After`, and no API call is made.

- **Shared across workers:** counters live in the database cache table (`rate_limit_cache`,
  created by `createcachetable`). Each allowed call claims a unique cache key with `cache.add()`,
  which is atomic, so concurrent gunicorn workers cannot both exceed a limit.
- **Client IP:** read from `X-Forwarded-For`, counting `TRUSTED_PROXY_COUNT` entries from the
  right, so a client cannot forge it. Use `1` behind Coolify's proxy, `2` with Cloudflare in
  front, `0` when nothing is in front (otherwise a client could spoof the header).
- Expired counter rows are purged occasionally.

## Structure

```
config/                    settings, root URLs (everything under /tools/), dev proxy middleware
apps/core/                 /tools/healthz/
apps/tools/                Tool catalogue model, /tools/ page, seed_tools command
apps/accounts/             signup, login, logout
apps/analyzer/             models, form, views, admin
  services/prompts.py      system prompt and output schema (tune scoring here)
  services/llm.py          Claude call, validation, one retry, error mapping
  services/ranking.py      ranking and totals (pure functions)
  services/ratelimit.py    per-IP minute and daily limits (database cache)
  tests/                   model, service, view and rate-limit tests
templates/                 base.html plus per-app templates
Dockerfile, entrypoint.sh, .dockerignore
```

## How it works

1. The form posts the business type and task rows to `/tools/automation-idea-generator/`.
2. The rate limiter is checked, then `analyze_tasks()` sends the tasks to Claude. Output is
   validated (every task exactly once, scores clamped to 0-100, hours saved never above the
   task's hours). Malformed output is retried once.
3. `rank_tasks()` sorts in code by hours saved, then score. The model never decides the order.
4. Results are saved and shown at `/tools/automation-idea-generator/<id>/`. History is at `/tools/automation-idea-generator/history/`, per user.

## Tests

```bash
python manage.py test
```

The LLM is mocked, so tests need no API key and make no network calls.

## Notes

- Each user sees only their own analyses (other users' URLs return 404).
- Failed analyses are kept in history with their error message.
- Manage users and analyses in `/tools/admin/`.
- Logs go to the console (Coolify's *Logs* tab); in local `DEBUG` mode also to `logs/app.log`.

## Tool catalogue and site design

- `/tools/` shows 20 tools as a responsive grid. Tools with status **live** link to
  `/tools/<slug>/`; **coming soon** tools show a greyed button and no link. Only Automation Idea
  Generator is live.
- The catalogue lives in the `Tool` model (edit status/order in `/tools/admin/tools/tool/`) and is
  seeded by `python manage.py seed_tools`, which `entrypoint.sh` runs on every start. It is
  idempotent (matched by slug, never duplicates) and keeps your admin edits. Use
  `python manage.py seed_tools --update` to reset rows to the catalogue values in
  `apps/tools/catalog.py`.
- To make a new tool live: add its Django app under `config/urls.py` at `<slug>/`, then set its
  status to *live* in the admin.
- The look matches thoufai.com: theme colours and fonts are set in the Tailwind config in
  `templates/base.html`, which also holds the shared header and footer. Header/footer links to the
  main site are root paths (`/`, `/blog.html`, `/news.html`, `/about.html`, ...), never under
  `/tools/`; they only resolve when the main site and this app share one domain. **Tools** is the
  active menu item. The Django admin keeps its default look.
