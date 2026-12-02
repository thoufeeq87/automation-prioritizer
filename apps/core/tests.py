from django.test import TestCase

# Create your tests here.


from django.test import TestCase
from django.urls import clear_script_prefix, reverse, set_script_prefix


class ScriptPrefixTests(TestCase):
    def tearDown(self):
        clear_script_prefix()

    def test_links_honour_script_prefix(self):
        set_script_prefix('/proxy/8000/')
        self.assertEqual(reverse('analyzer:history'), '/proxy/8000/analyze/')
        r = self.client.get('/')
        self.assertContains(r, 'href="/proxy/8000/"')
        self.assertContains(r, 'href="/proxy/8000/accounts/login/"')
        self.assertNotContains(r, 'href="/analyze/')


from django.http import HttpResponse, HttpResponseRedirect
from django.test import RequestFactory, override_settings

from config.middleware import StripProxyPrefixFromRedirects


@override_settings(FORCE_SCRIPT_NAME='/proxy/8000')
class StripRedirectPrefixTests(TestCase):
    def run_mw(self, response):
        return StripProxyPrefixFromRedirects(lambda r: response)(RequestFactory().get('/'))

    def test_strips_prefix_from_location(self):
        r = self.run_mw(HttpResponseRedirect('/proxy/8000/analyze/'))
        self.assertEqual(r['Location'], '/analyze/')

    def test_keeps_next_query_and_exact_prefix(self):
        r = self.run_mw(HttpResponseRedirect('/proxy/8000/accounts/login/?next=/proxy/8000/analyze/new/'))
        self.assertEqual(r['Location'], '/accounts/login/?next=/proxy/8000/analyze/new/')
        self.assertEqual(self.run_mw(HttpResponseRedirect('/proxy/8000'))['Location'], '/')

    def test_leaves_other_locations_and_non_redirects(self):
        self.assertEqual(self.run_mw(HttpResponseRedirect('/proxy/80001/x'))['Location'], '/proxy/80001/x')
        self.assertEqual(self.run_mw(HttpResponseRedirect('https://example.com/'))['Location'], 'https://example.com/')
        self.assertFalse(self.run_mw(HttpResponse('ok')).has_header('Location'))
