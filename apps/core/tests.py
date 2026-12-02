import re

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.http import HttpResponse, HttpResponseRedirect
from django.test import RequestFactory, TestCase, override_settings
from django.urls import clear_script_prefix, get_resolver, reverse, set_script_prefix

from config.middleware import StripProxyPrefixFromRedirects

# The only URLs allowed outside /tools/: links in the shared header and footer that point at the
# main thoufai.com site. They are root paths on purpose (served by the main site, not this app).
MAIN_SITE_LINKS = {
    '/', '/blog.html', '/news.html', '/about.html', '/disclosure.html', '/privacy.html',
    '/cookies.html', '/terms.html', '/subscribe',
}


class ScriptPrefixTests(TestCase):
    """FORCE_SCRIPT_NAME (dev proxy) must prefix every link this app generates."""

    def tearDown(self):
        clear_script_prefix()

    def test_links_honour_script_prefix(self):
        call_command('seed_tools')
        set_script_prefix('/proxy/8000/')
        self.assertEqual(reverse('analyzer:history'), '/proxy/8000/tools/automation-idea-generator/history/')
        r = self.client.get('/tools/')
        self.assertContains(r, 'href="/proxy/8000/tools/"')
        self.assertContains(r, 'href="/proxy/8000/tools/accounts/login/"')
        self.assertContains(r, 'href="/proxy/8000/tools/automation-idea-generator/"')  # the live tool's button
        self.assertNotContains(r, 'href="/tools/')


@override_settings(FORCE_SCRIPT_NAME='/proxy/8000')
class StripRedirectPrefixTests(TestCase):
    def run_mw(self, response):
        return StripProxyPrefixFromRedirects(lambda r: response)(RequestFactory().get('/'))

    def test_strips_prefix_from_location(self):
        r = self.run_mw(HttpResponseRedirect('/proxy/8000/tools/automation-idea-generator/history/'))
        self.assertEqual(r['Location'], '/tools/automation-idea-generator/history/')

    def test_keeps_next_query_and_exact_prefix(self):
        r = self.run_mw(HttpResponseRedirect('/proxy/8000/tools/accounts/login/?next=/proxy/8000/tools/x/'))
        self.assertEqual(r['Location'], '/tools/accounts/login/?next=/proxy/8000/tools/x/')
        self.assertEqual(self.run_mw(HttpResponseRedirect('/proxy/8000'))['Location'], '/')

    def test_leaves_other_locations_and_non_redirects(self):
        self.assertEqual(self.run_mw(HttpResponseRedirect('/proxy/80001/x'))['Location'], '/proxy/80001/x')
        self.assertEqual(self.run_mw(HttpResponseRedirect('https://example.com/'))['Location'], 'https://example.com/')
        self.assertFalse(self.run_mw(HttpResponse('ok')).has_header('Location'))


class UrlPrefixTests(TestCase):
    """The whole app lives under /tools/: pages, admin, static files and the health check."""

    def test_prefix_default(self):
        self.assertEqual(settings.URL_PREFIX, 'tools')

    def test_only_one_top_level_route_and_it_is_the_prefix(self):
        self.assertEqual([str(p.pattern) for p in get_resolver().url_patterns], ['tools/'])

    def test_every_named_url_is_under_the_prefix(self):
        for name in ['tools:index', 'core:healthz', 'accounts:login', 'accounts:signup', 'accounts:logout',
                     'analyzer:new', 'analyzer:history', 'admin:index', 'admin:login']:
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

    def _internal_links(self, page):
        r = self.client.get(page)
        self.assertEqual(r.status_code, 200, page)
        html = r.content.decode()
        return [u for u in re.findall(r'(?:href|src|action)="(/[^"]*)"', html) if not u.startswith('//')]

    def _assert_links(self, pages):
        for page in pages:
            for url in self._internal_links(page):
                self.assertTrue(url.startswith('/tools/') or url in MAIN_SITE_LINKS,
                                f'{page} links to {url}, which is neither under /tools/ nor a main-site link')

    def test_every_internal_link_is_under_the_prefix_or_a_main_site_link(self):
        self._assert_links(['/tools/', '/tools/accounts/login/', '/tools/accounts/signup/', '/tools/admin/login/'])
        User.objects.create_superuser('root', password='S3cure-pass-xyz')
        self.client.login(username='root', password='S3cure-pass-xyz')
        self._assert_links([
            '/tools/', '/tools/automation-idea-generator/', '/tools/automation-idea-generator/history/',
            '/tools/admin/', '/tools/admin/analyzer/analysis/', '/tools/admin/auth/user/',
            '/tools/admin/tools/tool/'])
