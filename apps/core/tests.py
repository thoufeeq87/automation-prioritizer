from django.test import TestCase

# Create your tests here.


from django.test import TestCase
from django.urls import clear_script_prefix, reverse, set_script_prefix


class ScriptPrefixTests(TestCase):
    def tearDown(self):
        clear_script_prefix()

    def test_links_honour_script_prefix(self):
        set_script_prefix('/proxy/8000/')
        self.assertEqual(reverse('analyzer:history'), '/proxy/8000/tools/analyze/')
        r = self.client.get('/tools/')
        self.assertContains(r, 'href="/proxy/8000/tools/"')
        self.assertContains(r, 'href="/proxy/8000/tools/accounts/login/"')
        self.assertNotContains(r, 'href="/tools/analyze/')


from django.http import HttpResponse, HttpResponseRedirect
from django.test import RequestFactory, override_settings

from config.middleware import StripProxyPrefixFromRedirects


@override_settings(FORCE_SCRIPT_NAME='/proxy/8000')
class StripRedirectPrefixTests(TestCase):
    def run_mw(self, response):
        return StripProxyPrefixFromRedirects(lambda r: response)(RequestFactory().get('/'))

    def test_strips_prefix_from_location(self):
        r = self.run_mw(HttpResponseRedirect('/proxy/8000/tools/analyze/'))
        self.assertEqual(r['Location'], '/tools/analyze/')

    def test_keeps_next_query_and_exact_prefix(self):
        r = self.run_mw(HttpResponseRedirect('/proxy/8000/tools/accounts/login/?next=/proxy/8000/tools/analyze/new/'))
        self.assertEqual(r['Location'], '/tools/accounts/login/?next=/proxy/8000/tools/analyze/new/')
        self.assertEqual(self.run_mw(HttpResponseRedirect('/proxy/8000'))['Location'], '/')

    def test_leaves_other_locations_and_non_redirects(self):
        self.assertEqual(self.run_mw(HttpResponseRedirect('/proxy/80001/x'))['Location'], '/proxy/80001/x')
        self.assertEqual(self.run_mw(HttpResponseRedirect('https://example.com/'))['Location'], 'https://example.com/')
        self.assertFalse(self.run_mw(HttpResponse('ok')).has_header('Location'))


from django.conf import settings
from django.contrib.auth.models import User
from django.urls import get_resolver


class UrlPrefixTests(TestCase):
    """The whole app must live under /tools/: pages, admin, static files and the health check."""

    def test_prefix_default(self):
        self.assertEqual(settings.URL_PREFIX, 'tools')

    def test_only_one_top_level_route_and_it_is_the_prefix(self):
        patterns = [str(p.pattern) for p in get_resolver().url_patterns]
        self.assertEqual(patterns, ['tools/'])

    def test_every_named_url_is_under_the_prefix(self):
        for name in ['core:home', 'core:healthz', 'accounts:login', 'accounts:signup', 'accounts:logout',
                     'analyzer:history', 'analyzer:new', 'admin:index', 'admin:login']:
            self.assertTrue(reverse(name).startswith('/tools/'), name)
        self.assertTrue(reverse('analyzer:detail', args=[1]).startswith('/tools/'))
        self.assertTrue(settings.STATIC_URL.startswith('/tools/static/'), settings.STATIC_URL)

    def test_index_health_and_admin_served_under_prefix(self):
        self.assertEqual(self.client.get('/tools/').status_code, 200)
        r = self.client.get('/tools/healthz/')
        self.assertEqual((r.status_code, r.content), (200, b'ok'))
        self.assertEqual(self.client.get('/tools/admin/login/').status_code, 200)
        self.assertEqual(self.client.get('/tools/accounts/login/').status_code, 200)

    def test_nothing_is_served_outside_the_prefix(self):
        for path in ['/', '/admin/', '/admin/login/', '/analyze/', '/accounts/login/', '/healthz/', '/static/x.css']:
            self.assertEqual(self.client.get(path).status_code, 404, path)

    def _assert_links_under_prefix(self, pages):
        import re
        for page in pages:
            r = self.client.get(page)
            self.assertEqual(r.status_code, 200, page)
            for url in re.findall(r'(?:href|src|action)="(/[^"]*)"', r.content.decode()):
                if url.startswith('//'):
                    continue
                self.assertTrue(url.startswith('/tools/'), f'{page} links to {url}')

    def test_every_internal_link_on_pages_is_under_the_prefix(self):
        self._assert_links_under_prefix(['/tools/', '/tools/accounts/login/', '/tools/accounts/signup/',
                                         '/tools/admin/login/'])
        User.objects.create_superuser('root', password='S3cure-pass-xyz')
        self.client.login(username='root', password='S3cure-pass-xyz')
        self._assert_links_under_prefix([
            '/tools/', '/tools/analyze/', '/tools/analyze/new/', '/tools/admin/',
            '/tools/admin/analyzer/analysis/', '/tools/admin/auth/user/'])
