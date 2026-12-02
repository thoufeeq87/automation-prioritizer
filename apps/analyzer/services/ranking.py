"""Pure ranking helpers. Ranking is done here, never trusted to the LLM."""
from dataclasses import dataclass, replace
from decimal import Decimal

WEEKS_PER_YEAR = 52


@dataclass(frozen=True)
class ScoredTask:
    name: str
    hours_per_week: Decimal
    automation_score: int
    hours_saved_per_week: Decimal
    rationale: str = ''
    suggested_approach: str = ''
    rank: int = 0


def rank_tasks(tasks):
    """Best first: most hours saved, then higher score, then more current hours."""
    ordered = sorted(
        tasks,
        key=lambda t: (-t.hours_saved_per_week, -t.automation_score, -t.hours_per_week, t.name.lower()),
    )
    return [replace(t, rank=i) for i, t in enumerate(ordered, start=1)]


def total_hours_saved(tasks):
    return sum((t.hours_saved_per_week for t in tasks), Decimal('0'))


def yearly_hours(weekly_hours):
    return weekly_hours * WEEKS_PER_YEAR
