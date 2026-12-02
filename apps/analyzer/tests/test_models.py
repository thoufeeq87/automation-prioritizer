from django.test import TestCase

# Create your tests here.
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from ..models import Analysis, TaskResult


class ModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('u', password='S3cure-pass-xyz')
        self.analysis = Analysis.objects.create(
            user=self.user, business_type='Freelance designer', total_hours_saved=Decimal('5.5'))

    def test_defaults_and_yearly_total(self):
        self.assertEqual(self.analysis.status, Analysis.Status.PENDING)
        self.assertEqual(self.analysis.total_hours_saved_per_year, Decimal('286.0'))

    def test_tasks_ordered_by_rank_and_top_task(self):
        TaskResult.objects.create(analysis=self.analysis, name='B', hours_per_week=2, rank=2)
        TaskResult.objects.create(analysis=self.analysis, name='A', hours_per_week=3, rank=1)
        self.assertEqual([t.name for t in self.analysis.tasks.all()], ['A', 'B'])
        self.assertEqual(self.analysis.top_task.name, 'A')

    def test_hours_saved_cannot_exceed_hours(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            TaskResult.objects.create(
                analysis=self.analysis, name='X', hours_per_week=1, hours_saved_per_week=2)

    def test_score_cannot_exceed_100(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            TaskResult.objects.create(
                analysis=self.analysis, name='X', hours_per_week=1, automation_score=101)


class AdminTests(TestCase):
    def test_admin_pages_load(self):
        admin = User.objects.create_superuser('root', password='S3cure-pass-xyz')
        analysis = Analysis.objects.create(user=admin, business_type='Coach')
        TaskResult.objects.create(analysis=analysis, name='Invoicing', hours_per_week=2, rank=1)
        self.client.force_login(admin)
        for name, args in [
            ('admin:analyzer_analysis_changelist', []),
            ('admin:analyzer_analysis_change', [analysis.pk]),
            ('admin:analyzer_taskresult_changelist', []),
        ]:
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200, name)
