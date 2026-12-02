from decimal import Decimal, InvalidOperation

from django import forms
from django.conf import settings


class AnalysisForm(forms.Form):
    business_type = forms.CharField(
        max_length=200, label='Business type',
        widget=forms.TextInput(attrs={'placeholder': 'e.g. Freelance designer, Etsy shop, SaaS founder'}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.tasks = []        # cleaned [(name, Decimal hours)]
        self.task_rows = [{'name': '', 'hours': ''}]  # raw rows to re-render
        self.task_errors = []

    def bind_tasks(self, data):
        """Read the repeated task_name / task_hours fields from POST data."""
        names, hours = data.getlist('task_name'), data.getlist('task_hours')
        self.task_rows = [
            {'name': n, 'hours': hours[i] if i < len(hours) else ''} for i, n in enumerate(names)
        ] or self.task_rows

    def is_valid(self):
        valid = super().is_valid()
        self.task_errors = []
        tasks = []
        max_hours = Decimal(settings.MAX_HOURS_PER_TASK)
        for row in self.task_rows:
            name, raw_hours = row['name'].strip(), str(row['hours']).strip()
            if not name and not raw_hours:
                continue  # blank row, ignore
            if not name:
                self.task_errors.append('Every task needs a name.')
                continue
            if len(name) > 200:
                self.task_errors.append(f'"{name[:30]}…" is too long (max 200 characters).')
                continue
            try:
                hours = Decimal(raw_hours)
                if not hours.is_finite():
                    raise InvalidOperation
            except InvalidOperation:
                self.task_errors.append(f'Enter hours per week for "{name}".')
                continue
            if not 0 < hours <= max_hours:
                self.task_errors.append(f'Hours for "{name}" must be between 0 and {max_hours}.')
                continue
            tasks.append((name, hours.quantize(Decimal('0.1'))))
        if not tasks and not self.task_errors:
            self.task_errors.append('Add at least one task.')
        if len(tasks) > settings.MAX_TASKS_PER_ANALYSIS:
            self.task_errors.append(f'Please list at most {settings.MAX_TASKS_PER_ANALYSIS} tasks.')
        self.tasks = tasks
        return valid and not self.task_errors
