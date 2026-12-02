"""Anthropic client wrapper: calls Claude, validates the result, returns ScoredTasks."""
import json
import logging
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import anthropic
from django.conf import settings

from .prompts import OUTPUT_SCHEMA, SYSTEM_PROMPT, TOOL_NAME, build_user_prompt
from .ranking import ScoredTask, rank_tasks

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 2  # one retry on malformed output
REQUEST_TIMEOUT = 60.0  # seconds per API request, so a hung call cannot pin a worker
_TENTH = Decimal('0.1')


class AnalysisError(Exception):
    """Raised with a user-safe message when an analysis cannot be produced."""


@dataclass(frozen=True)
class AnalysisResult:
    summary: str
    tasks: list  # ranked ScoredTask list


def _dec(value, field):
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f'{field} is not a number: {value!r}')
    if not d.is_finite():
        raise ValueError(f'{field} is not finite')
    return d


def parse_response(payload, tasks):
    """Validate the model's payload against the input tasks.

    tasks: list of (name, hours_per_week Decimal). Returns (summary, [ScoredTask]).
    Out-of-range numbers are clamped; missing, duplicate or unknown tasks raise ValueError.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get('tasks'), list):
        raise ValueError('payload has no tasks list')
    seen = {}
    for item in payload['tasks']:
        if not isinstance(item, dict):
            raise ValueError('task entry is not an object')
        try:
            idx = int(item['index'])
        except (KeyError, TypeError, ValueError):
            raise ValueError('task entry has no valid index')
        if not 1 <= idx <= len(tasks):
            raise ValueError(f'unknown task index {idx}')
        if idx in seen:
            raise ValueError(f'duplicate task index {idx}')
        seen[idx] = item
    missing = set(range(1, len(tasks) + 1)) - seen.keys()
    if missing:
        raise ValueError(f'missing tasks: {sorted(missing)}')

    scored = []
    for idx, (name, hours) in enumerate(tasks, start=1):
        item = seen[idx]
        score = int(max(0, min(100, _dec(item.get('automation_score'), 'automation_score'))))
        saved = _dec(item.get('hours_saved_per_week'), 'hours_saved_per_week')
        saved = max(Decimal('0'), min(hours, saved)).quantize(_TENTH, ROUND_HALF_UP)
        scored.append(ScoredTask(
            name=name,
            hours_per_week=hours,
            automation_score=score,
            hours_saved_per_week=min(saved, hours),
            rationale=str(item.get('rationale', '')).strip(),
            suggested_approach=str(item.get('suggested_approach', '')).strip(),
        ))
    return str(payload.get('summary', '')).strip(), scored


def _json_from_text(text):
    """Fallback: pull a JSON object out of a plain-text reply (optionally in a code fence)."""
    start, end = text.find('{'), text.rfind('}')
    if start == -1 or end <= start:
        raise ValueError('model returned no tool result or JSON')
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise ValueError(f'model returned invalid JSON: {exc}')


def _call_model(client, business_type, tasks):
    # Some models reject a forced tool_choice ("tool"/"any"), so let the model decide
    # (auto) and rely on the prompt; a JSON text reply is accepted as a fallback.
    response = client.messages.create(
        model=settings.ANTHROPIC_MODEL,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        tools=[{
            'name': TOOL_NAME,
            'description': 'Submit the automation scores for every task.',
            'input_schema': OUTPUT_SCHEMA,
        }],
        tool_choice={'type': 'auto'},
        messages=[{'role': 'user', 'content': build_user_prompt(business_type, tasks)}],
    )
    texts = []
    for block in response.content:
        kind = getattr(block, 'type', None)
        if kind == 'tool_use' and block.name == TOOL_NAME:
            return block.input
        if kind == 'text':
            texts.append(block.text)
    return _json_from_text('\n'.join(texts))


def analyze_tasks(business_type, tasks, client=None):
    """tasks: list of (name, hours_per_week). Returns AnalysisResult with ranked tasks."""
    if not tasks:
        raise AnalysisError('Add at least one task to analyze.')
    tasks = [(name, _dec(hours, 'hours')) for name, hours in tasks]
    if client is None:
        if not settings.ANTHROPIC_API_KEY:
            logger.error('ANTHROPIC_API_KEY is not set')
            raise AnalysisError('The AI service is unavailable right now. Please try again later.')
        client = anthropic.Anthropic(
            api_key=settings.ANTHROPIC_API_KEY, timeout=REQUEST_TIMEOUT, max_retries=1)

    last_problem = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            payload = _call_model(client, business_type, tasks)
            summary, scored = parse_response(payload, tasks)
        except ValueError as exc:  # malformed output: retry once
            last_problem = exc
            logger.warning('Malformed LLM output (attempt %s): %s', attempt, exc)
            continue
        except anthropic.AuthenticationError:
            logger.error('Anthropic authentication failed')
            raise AnalysisError('The AI service is unavailable right now. Please try again later.')
        except anthropic.RateLimitError:
            raise AnalysisError('The AI service is busy right now. Please try again in a minute.')
        except anthropic.APIConnectionError:
            raise AnalysisError('Could not reach the AI service. Please try again.')
        except anthropic.APIError as exc:
            logger.exception(
                'Anthropic API error: %s status=%s model=%s body=%s', type(exc).__name__,
                getattr(exc, 'status_code', None), settings.ANTHROPIC_MODEL, getattr(exc, 'body', None))
            raise AnalysisError('The AI service returned an error. Please try again.')
        return AnalysisResult(summary=summary, tasks=rank_tasks(scored))

    logger.error('LLM output invalid after %s attempts: %s', MAX_ATTEMPTS, last_problem)
    raise AnalysisError('The AI returned an unusable answer. Please try again.')
