from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from ..models import Analysis
from ..services.llm import AnalysisError, AnalysisResult
from ..services.ranking import ScoredTask

PW = 'S3cure-pass-xyz'


def fake_result():
    return AnalysisResult(summary='Do invoicing first.', tasks=[
        ScoredTask('Invoicing', Decimal('3.0'), 90, Decimal('2.5'), 'Rule based.', 'Use Stripe.', rank=1),
        ScoredTask('Calls', Decimal('5.0'), 10, Decimal('0.5'), 'Human.', 'Keep.', rank=2),
    ])


def post_data(**kw):
    d = {'business_type': 'Designer', 'task_name': ['Invoicing', 'Calls', ''],
         'task_hours': ['3', '5', '']}
    d.update(kw)
    return d


class NewAnalysisTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('u', password=PW)
        self.client.force_login(self.user)
        self.url = reverse('analyzer:new')

    def test_login_required(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.assertEqual(self.client.post(self.url, post_data()).status_code, 302)

    def test_get_renders_form(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'name="task_name"')

    @mock.patch('apps.analyzer.views.analyze_tasks', return_value=fake_result())
    def test_success_saves_and_redirects(self, m):
        r = self.client.post(self.url, post_data())
        a = Analysis.objects.get()
        self.assertRedirects(r, reverse('analyzer:detail', args=[a.pk]))
        self.assertEqual(a.status, Analysis.Status.DONE)
        self.assertEqual(a.total_hours_saved, Decimal('3.0'))
        self.assertEqual([t.name for t in a.tasks.all()], ['Invoicing', 'Calls'])
        # blank row ignored; parsed hours passed to the service
        self.assertEqual(m.call_args.args[1], [('Invoicing', Decimal('3.0')), ('Calls', Decimal('5.0'))])

    @mock.patch('apps.analyzer.views.analyze_tasks')
    def test_validation_errors_do_not_call_llm(self, m):
        bad = [
            post_data(task_name=[''], task_hours=['']),                       # no tasks
            post_data(task_name=['A'], task_hours=['0']),                     # zero hours
            post_data(task_name=['A'], task_hours=['999']),                   # too many hours
            post_data(task_name=['A'], task_hours=['abc']),                   # not a number
            post_data(task_name=['A'], task_hours=['nan']),                   # non-finite
            post_data(task_name=[''], task_hours=['2']),                      # no name
            post_data(business_type=''),                                      # no business type
        ]
        for data in bad:
            r = self.client.post(self.url, data)
            self.assertEqual(r.status_code, 200, data)
        m.assert_not_called()
        self.assertFalse(Analysis.objects.exists())

    @override_settings(MAX_TASKS_PER_ANALYSIS=2)
    @mock.patch('apps.analyzer.views.analyze_tasks')
    def test_too_many_tasks(self, m):
        r = self.client.post(self.url, post_data(task_name=['a', 'b', 'c'], task_hours=['1', '1', '1']))
        self.assertContains(r, 'at most 2')
        m.assert_not_called()

    @mock.patch('apps.analyzer.views.analyze_tasks', side_effect=AnalysisError('AI is busy'))
    def test_llm_failure_marks_failed_and_keeps_input(self, m):
        r = self.client.post(self.url, post_data())
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'AI is busy')
        self.assertContains(r, 'value="Invoicing"')
        a = Analysis.objects.get()
        self.assertEqual((a.status, a.error_message), (Analysis.Status.FAILED, 'AI is busy'))

    @mock.patch('apps.analyzer.views.analyze_tasks', side_effect=RuntimeError('kaboom'))
    def test_unexpected_error_is_hidden(self, m):
        r = self.client.post(self.url, post_data())
        self.assertContains(r, 'Something went wrong')
        self.assertNotContains(r, 'kaboom')
        self.assertEqual(Analysis.objects.get().status, Analysis.Status.FAILED)


class DetailAndHistoryTests(TestCase):
    def setUp(self):
        self.u1 = User.objects.create_user('u1', password=PW)
        self.u2 = User.objects.create_user('u2', password=PW)
        self.client.force_login(self.u1)
        with mock.patch('apps.analyzer.views.analyze_tasks', return_value=fake_result()):
            self.client.post(reverse('analyzer:new'), post_data())
        self.analysis = Analysis.objects.get()

    def test_detail_shows_top_pick_and_ranking(self):
        r = self.client.get(reverse('analyzer:detail', args=[self.analysis.pk]))
        self.assertContains(r, 'Best first automation')
        self.assertContains(r, 'Invoicing')
        self.assertContains(r, '156 hrs')  # 3.0 * 52

    def test_other_user_gets_404(self):
        self.client.force_login(self.u2)
        self.assertEqual(self.client.get(reverse('analyzer:detail', args=[self.analysis.pk])).status_code, 404)

    def test_history_only_lists_own(self):
        Analysis.objects.create(user=self.u2, business_type='Secret biz')
        r = self.client.get(reverse('analyzer:history'))
        self.assertContains(r, 'Designer')
        self.assertNotContains(r, 'Secret biz')
        self.assertContains(r, 'Start with: Invoicing')

    def test_failed_detail_shows_error(self):
        a = Analysis.objects.create(user=self.u1, business_type='X', status='failed', error_message='nope')
        self.assertContains(self.client.get(reverse('analyzer:detail', args=[a.pk])), 'nope')
