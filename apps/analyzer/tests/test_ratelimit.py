from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.db import connection
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from ..models import Analysis
from ..services import ratelimit
from ..services.llm import AnalysisResult
from ..services.ranking import ScoredTask


def req(remote='10.0.0.1', xff=None):
    extra = {'REMOTE_ADDR': remote}
    if xff is not None:
        extra['HTTP_X_FORWARDED_FOR'] = xff
    return RequestFactory().post('/', **extra)


@override_settings(TRUSTED_PROXY_COUNT=0)
class ClientIpNoProxyTests(TestCase):
    def test_uses_socket_address_and_ignores_forwarded_header(self):
        self.assertEqual(ratelimit.get_client_ip(req('10.0.0.1', '6.6.6.6')), '10.0.0.1')


@override_settings(TRUSTED_PROXY_COUNT=1)
class ClientIpProxyTests(TestCase):
    def test_uses_rightmost_entry_so_client_cannot_spoof(self):
        # The client sent "1.1.1.1"; the trusted proxy appended the address it actually saw.
        self.assertEqual(ratelimit.get_client_ip(req('172.18.0.2', '1.1.1.1, 203.0.113.9')), '203.0.113.9')

    def test_two_proxies(self):
        with override_settings(TRUSTED_PROXY_COUNT=2):
            self.assertEqual(
                ratelimit.get_client_ip(req('172.18.0.2', '9.9.9.9, 203.0.113.9, 172.70.0.1')), '203.0.113.9')

    def test_falls_back_to_socket_when_header_missing_short_or_invalid(self):
        self.assertEqual(ratelimit.get_client_ip(req('172.18.0.2')), '172.18.0.2')
        with override_settings(TRUSTED_PROXY_COUNT=2):
            self.assertEqual(ratelimit.get_client_ip(req('172.18.0.2', '203.0.113.9')), '172.18.0.2')
        self.assertEqual(ratelimit.get_client_ip(req('172.18.0.2', 'not-an-ip')), '172.18.0.2')

    def test_ipv6(self):
        self.assertEqual(ratelimit.get_client_ip(req('::1', '2001:db8::1')), '2001:db8::1')


@override_settings(TRUSTED_PROXY_COUNT=0, AI_RATE_LIMIT_PER_MINUTE=2, AI_RATE_LIMIT_PER_DAY=5)
class LimiterTests(TestCase):
    def test_per_minute_limit_blocks_third_call(self):
        self.assertTrue(ratelimit.check_ai_rate_limit(req()).allowed)
        self.assertTrue(ratelimit.check_ai_rate_limit(req()).allowed)
        d = ratelimit.check_ai_rate_limit(req())
        self.assertFalse(d.allowed)
        self.assertIn('too quickly', d.message)
        self.assertTrue(1 <= d.retry_after <= 60)

    def test_limits_are_per_ip(self):
        for _ in range(2):
            ratelimit.check_ai_rate_limit(req('10.0.0.1'))
        self.assertFalse(ratelimit.check_ai_rate_limit(req('10.0.0.1')).allowed)
        self.assertTrue(ratelimit.check_ai_rate_limit(req('10.0.0.2')).allowed)

    @override_settings(AI_RATE_LIMIT_PER_MINUTE=100, AI_RATE_LIMIT_PER_DAY=3)
    def test_daily_cap(self):
        for _ in range(3):
            self.assertTrue(ratelimit.check_ai_rate_limit(req()).allowed)
        d = ratelimit.check_ai_rate_limit(req())
        self.assertFalse(d.allowed)
        self.assertIn('Daily limit', d.message)
        self.assertIn('3 analyses per day', d.message)
        self.assertTrue(1 <= d.retry_after <= 86400)
        self.assertTrue(ratelimit.check_ai_rate_limit(req('10.0.0.9')).allowed)

    @override_settings(AI_RATE_LIMIT_PER_MINUTE=0, AI_RATE_LIMIT_PER_DAY=0)
    def test_zero_disables_limits(self):
        for _ in range(10):
            self.assertTrue(ratelimit.check_ai_rate_limit(req()).allowed)

    def test_new_minute_window_resets_minute_limit_only(self):
        for _ in range(2):
            ratelimit.check_ai_rate_limit(req())
        self.assertFalse(ratelimit.check_ai_rate_limit(req()).allowed)
        real = ratelimit.datetime
        later = real.now(ratelimit.dt_timezone.utc) + timedelta(minutes=2)
        with mock.patch.object(ratelimit, 'datetime') as m:
            m.now.return_value = later
            self.assertTrue(ratelimit.check_ai_rate_limit(req()).allowed)

    def test_counters_use_the_database_cache_table(self):
        ratelimit.check_ai_rate_limit(req('10.9.9.9'))
        table = connection.ops.quote_name(settings.CACHES['default']['LOCATION'])
        with connection.cursor() as c:
            c.execute(f"SELECT COUNT(*) FROM {table} WHERE cache_key LIKE %s", ['%rl:ai:min:10.9.9.9%'])
            self.assertEqual(c.fetchone()[0], 1)

    def test_purge_removes_only_expired_rows(self):
        from django.core.cache import cache
        cache.add('keep-me', 1, 300)
        cache.add('drop-me', 1, 300)
        table = connection.ops.quote_name(settings.CACHES['default']['LOCATION'])
        past = connection.ops.adapt_datetimefield_value(timezone.now() - timedelta(hours=1))
        with connection.cursor() as c:
            c.execute(f"UPDATE {table} SET expires = %s WHERE cache_key LIKE %s", [past, '%drop-me%'])
        ratelimit.purge_expired()
        with connection.cursor() as c:
            c.execute(f"SELECT cache_key FROM {table}")
            keys = ' '.join(row[0] for row in c.fetchall())
        self.assertIn('keep-me', keys)
        self.assertNotIn('drop-me', keys)


def post_data(**kw):
    d = {'business_type': 'Designer', 'task_name': ['Invoicing'], 'task_hours': ['3']}
    d.update(kw)
    return d


@override_settings(TRUSTED_PROXY_COUNT=0, AI_RATE_LIMIT_PER_MINUTE=2, AI_RATE_LIMIT_PER_DAY=10)
class ViewRateLimitTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user('u', password='S3cure-pass-xyz'))
        self.url = reverse('analyzer:new')
        self.result = AnalysisResult('ok', [ScoredTask('Invoicing', Decimal('3.0'), 80, Decimal('2.0'), rank=1)])

    @mock.patch('apps.analyzer.views.analyze_tasks')
    def test_third_submission_is_429_and_makes_no_llm_call(self, m):
        m.return_value = self.result
        self.assertEqual(self.client.post(self.url, post_data()).status_code, 302)
        self.assertEqual(self.client.post(self.url, post_data()).status_code, 302)
        r = self.client.post(self.url, post_data())
        self.assertEqual(r.status_code, 429)
        self.assertIn('Retry-After', r)
        self.assertContains(r, 'too quickly', status_code=429)
        self.assertContains(r, 'value="Invoicing"', status_code=429)  # input kept
        self.assertEqual(m.call_count, 2)
        self.assertEqual(Analysis.objects.count(), 2)

    @mock.patch('apps.analyzer.views.analyze_tasks')
    def test_invalid_submissions_do_not_use_quota(self, m):
        m.return_value = self.result
        for _ in range(6):
            self.assertEqual(self.client.post(self.url, post_data(task_hours=['0'])).status_code, 200)
        self.assertEqual(self.client.post(self.url, post_data()).status_code, 302)

    @mock.patch('apps.analyzer.views.analyze_tasks')
    def test_get_is_never_limited(self, m):
        for _ in range(5):
            self.assertEqual(self.client.get(self.url).status_code, 200)


class HealthzTests(TestCase):
    def test_healthz_ok_without_login(self):
        r = self.client.get(reverse('core:healthz'))
        self.assertEqual((r.status_code, r.content), (200, b'ok'))
