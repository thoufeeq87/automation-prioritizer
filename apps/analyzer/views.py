import logging

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .forms import AnalysisForm
from .models import Analysis, TaskResult
from .services.llm import AnalysisError, analyze_tasks
from .services.ratelimit import check_ai_rate_limit
from .services.ranking import total_hours_saved

logger = logging.getLogger(__name__)


@login_required
def history(request):
    analyses = request.user.analyses.prefetch_related('tasks')
    return render(request, 'analyzer/history.html', {'analyses': analyses})


@login_required
@require_http_methods(['GET', 'POST'])
def new_analysis(request):
    form = AnalysisForm(request.POST or None)
    error = None
    if request.method == 'POST':
        form.bind_tasks(request.POST)
        if form.is_valid():
            decision = check_ai_rate_limit(request)
            if not decision.allowed:
                response = render(request, 'analyzer/new.html', {
                    'form': form, 'error': decision.message,
                    'max_tasks': settings.MAX_TASKS_PER_ANALYSIS}, status=429)
                response['Retry-After'] = str(decision.retry_after)
                return response
            business_type = form.cleaned_data['business_type'].strip()
            analysis = Analysis.objects.create(user=request.user, business_type=business_type)
            try:
                result = analyze_tasks(business_type, form.tasks)
            except AnalysisError as exc:
                analysis.status = Analysis.Status.FAILED
                analysis.error_message = str(exc)
                analysis.save(update_fields=['status', 'error_message'])
                error = str(exc)
            except Exception:  # never leave a pending row or show a stack trace
                logger.exception('Unexpected error analysing %s', analysis.pk)
                analysis.status = Analysis.Status.FAILED
                analysis.error_message = 'Unexpected error.'
                analysis.save(update_fields=['status', 'error_message'])
                error = 'Something went wrong. Please try again.'
            else:
                with transaction.atomic():
                    TaskResult.objects.bulk_create([
                        TaskResult(
                            analysis=analysis, name=t.name, hours_per_week=t.hours_per_week,
                            automation_score=t.automation_score,
                            hours_saved_per_week=t.hours_saved_per_week, rank=t.rank,
                            rationale=t.rationale, suggested_approach=t.suggested_approach)
                        for t in result.tasks
                    ])
                    analysis.summary = result.summary
                    analysis.total_hours_saved = total_hours_saved(result.tasks)
                    analysis.status = Analysis.Status.DONE
                    analysis.save()
                return redirect('analyzer:detail', pk=analysis.pk)
    return render(request, 'analyzer/new.html', {
        'form': form, 'error': error, 'max_tasks': settings.MAX_TASKS_PER_ANALYSIS})


@login_required
def detail(request, pk):
    analysis = get_object_or_404(Analysis, pk=pk, user=request.user)
    tasks = list(analysis.tasks.all())
    return render(request, 'analyzer/detail.html', {
        'analysis': analysis, 'tasks': tasks, 'top': tasks[0] if tasks else None,
    })
