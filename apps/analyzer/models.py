from django.conf import settings
from django.db import models


class Analysis(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        DONE = 'done', 'Done'
        FAILED = 'failed', 'Failed'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='analyses')
    business_type = models.CharField(max_length=200)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    summary = models.TextField(blank=True)
    total_hours_saved = models.DecimalField(max_digits=6, decimal_places=1, default=0)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'analyses'

    def __str__(self):
        return f'{self.business_type} ({self.user})'

    @property
    def total_hours_saved_per_year(self):
        return self.total_hours_saved * 52

    @property
    def top_task(self):
        return self.tasks.order_by('rank').first()


class TaskResult(models.Model):
    analysis = models.ForeignKey(Analysis, on_delete=models.CASCADE, related_name='tasks')
    name = models.CharField(max_length=200)
    hours_per_week = models.DecimalField(max_digits=4, decimal_places=1)
    automation_score = models.PositiveSmallIntegerField(default=0, help_text='0-100')
    hours_saved_per_week = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    rank = models.PositiveSmallIntegerField(default=0)
    rationale = models.TextField(blank=True)
    suggested_approach = models.TextField(blank=True)

    class Meta:
        ordering = ['rank']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(automation_score__lte=100), name='task_score_lte_100'),
            models.CheckConstraint(
                condition=models.Q(hours_saved_per_week__lte=models.F('hours_per_week')),
                name='task_saved_lte_hours'),
        ]

    def __str__(self):
        return f'#{self.rank} {self.name}'
