# Automation Prioritizer: Django App Plan

## Context
A solo founder enters their business type and weekly tasks (with hours per week). An LLM scores each task for automation potential and estimates hours saved. The app shows a ranked list with the best first automation highlighted. The workspace `/config/workspace` is empty, and Python is not installed.

## Decisions (from your answers)
- LLM: Anthropic Claude via the `anthropic` SDK. The key is read from `.env` (`ANTHROPIC_API_KEY`). The model ID is configurable via `ANTHROPIC_MODEL`, default `claude-sonnet-5-5`.
- Auth: login required. Django built-in auth with signup, login and logout. Each user sees only their own analyses.
- Persistence: SQLite through the Django ORM. Analyses are saved and shown in a per-user history.
- Input UI: dynamic rows (name + hours/week) with small vanilla JS to add and remove rows.
- Stack: Django templates + Tailwind via CDN, Django admin for management.
- Environment: install Python 3 + venv first (apt or uv), then create `/config/workspace/automation-prioritizer/.venv`.

## Project structure (modular)
```
automation-prioritizer/
├── plan.md                  # copy of this plan (required deliverable)
├── manage.py
├── requirements.txt         # django, anthropic, python-dotenv
├── .env.example  .gitignore  README.md
├── config/                  # project settings (settings, urls, wsgi/asgi)
├── apps/
│   ├── accounts/            # signup view + login/logout templates
│   ├── analyzer/            # core: models, forms, views, urls, admin, tests
│   │   └── services/
│   │       ├── prompts.py   # system prompt + JSON schema (easy to tune)
│   │       ├── llm.py       # Anthropic client wrapper, parsing, validation
│   │       └── ranking.py   # sort, totals, top pick (pure functions)
│   └── core/                # landing/home view
└── templates/               # base.html (Tailwind CDN, nav), per-app templates
```

## Data model (`analyzer`)
- `Analysis`: user FK, business_type, created_at, status (pending/done/failed), summary, total_hours_saved, error_message.
- `TaskResult`: analysis FK, name, hours_per_week (input), automation_score (0–100), hours_saved_per_week, rank, rationale, suggested_approach.

## Flow
1. `/analyze/new/`: form with business type + dynamic task rows (a Django formset or a validated JSON field), with limits (max about 20 tasks, hours between 0 and 80).
2. The view builds the prompt and `services/llm.py` calls Claude, asking for strict JSON (per-task score, hours saved capped at the task's hours, rationale, approach). The response is validated, with one retry on malformed output and clear error handling for API failures.
3. `ranking.py` sorts by hours saved, with score as tie-breaker. It assigns ranks, picks the top pick and computes totals. The ranking is done in code, not trusted to the LLM.
4. Save `Analysis` + `TaskResult` rows and redirect to `/analyze/<id>/`. The result page shows a hero card for the best first automation, the ranked list (score bar, hours saved, rationale) and weekly/yearly totals.
5. `/analyze/` is the history list. It is login-required and filtered to the owner, and the detail view 404s for other users.
6. Admin: register both models with list filters, search and inline `TaskResult`.

## Build steps (step by step, pausing for your feedback between steps)
1. Install Python + venv, create `.venv`, install dependencies, `django-admin startproject config`.
2. Scaffold apps, settings (env loading, templates dir, auth redirects), `base.html`, `plan.md`. Check this first milestone with you.
3. Accounts: signup, login, logout.
4. Models, migrations, admin.
5. LLM service (prompts, client, validation) + unit tests with a mocked client.
6. Form with dynamic rows, views, result and history templates.
7. Tests (ranking, permissions, view flow with mocked LLM), README, final run-through.

## Verification
- `python manage.py check` and `python manage.py test`, with the LLM mocked so no API calls are made.
- Run `runserver` and click through: sign up, submit tasks, see the ranked result, check history and admin.
- With a real key in `.env`, run one live analysis to check the JSON parsing.
- Confirm another user cannot open someone else's analysis (404).
