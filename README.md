# Automation Prioritizer

A Django web app for solo founders. Enter your business type and weekly tasks (with hours per
week). Claude scores each task for automation potential and estimates hours saved, and the app
shows a ranked list with the best first automation highlighted.

**Stack:** Django 5.2, Django templates, Tailwind CSS (CDN), SQLite, Anthropic API.
See [plan.md](plan.md) for the original project plan.

## Setup

```bash
python3 -m venv .venv            # or: uv venv --python 3.12 .venv
source .venv/bin/activate
pip install -r requirements.txt  # or: uv pip install -r requirements.txt
cp .env.example .env             # then set ANTHROPIC_API_KEY
python manage.py migrate
python manage.py createsuperuser # for /admin/
python manage.py runserver
```

Open http://127.0.0.1:8000, sign up, and click **Get started**.

## Configuration (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | none (required) | Claude API key |
| `ANTHROPIC_MODEL` | `claude-sonnet-5-5` | Model used for scoring |
| `DJANGO_SECRET_KEY` | insecure dev key | Set a long random value outside development |
| `DJANGO_DEBUG` | `1` | Set `0` in production |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated hosts |

### Behind a reverse proxy (dev only)

To serve the app through code-server's `/proxy/<port>/` (which strips the prefix), add these
to `.env`, then restart `runserver`:

```
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,code.thoufeeq.ae
DJANGO_CSRF_TRUSTED_ORIGINS=https://code.thoufeeq.ae
DJANGO_FORCE_SCRIPT_NAME=/proxy/8000
DJANGO_BEHIND_PROXY=1
DJANGO_PROXY_REWRITES_LOCATION=1
```

`DJANGO_PROXY_REWRITES_LOCATION=1` is needed because code-server re-adds the prefix to redirects
on `/proxy/` URLs; without it, logging in lands on `/proxy/8000/proxy/8000/...` (404).

Then open `https://code.thoufeeq.ae/proxy/8000/`. Remove `DJANGO_FORCE_SCRIPT_NAME` to browse
`http://127.0.0.1:8000/` directly, because links carry the prefix when it is set.

Input limits (`MAX_TASKS_PER_ANALYSIS`, `MAX_HOURS_PER_TASK`) are in `config/settings.py`.

## Structure

```
config/                    settings and root URLs
apps/core/                 home page
apps/accounts/             signup, login, logout
apps/analyzer/             models, form, views, admin
  services/prompts.py      system prompt and output schema (tune scoring here)
  services/llm.py          Claude call, validation, one retry, error mapping
  services/ranking.py      ranking and totals (pure functions)
  tests/                   model, service and view tests
templates/                 base.html plus per-app templates
```

## How it works

1. The form posts the business type and task rows to `/analyze/new/`.
2. `analyze_tasks()` sends them to Claude, forcing a structured tool-call response. Output is
   validated (every task exactly once, scores clamped to 0-100, hours saved never above the
   task's hours). Malformed output is retried once.
3. `rank_tasks()` sorts in code by hours saved, then score. The model never decides the order.
4. Results are saved and shown at `/analyze/<id>/`. History is at `/analyze/`, per user.

## Tests

```bash
python manage.py test
```

The LLM is mocked, so tests need no API key and make no network calls.

## Notes

- Each user sees only their own analyses (other users' URLs return 404).
- Failed analyses are kept in history with their error message.
- Manage users and analyses in `/admin/`.
- Before deploying: set `DJANGO_DEBUG=0`, a real `DJANGO_SECRET_KEY`, and `DJANGO_ALLOWED_HOSTS`,
  serve over HTTPS, and run `python manage.py check --deploy`.
