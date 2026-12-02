import re
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.template.loader import render_to_string
from django.test import Client, TestCase
from django.urls import reverse

from ..catalog import TOOLS
from ..models import Tool

LIVE_SLUG = 'automation-idea-generator'


def seed(*args):
    out = StringIO()
    call_command('seed_tools', *args, stdout=out)
    return out.getvalue()


class CatalogTests(TestCase):
    def test_catalogue_has_20_unique_slugs_and_one_live_tool(self):
        slugs = [t[0] for t in TOOLS]
        self.assertEqual(len(TOOLS), 20)
        self.assertEqual(len(set(slugs)), 20)
        self.assertTrue(all(re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', s) for s in slugs), slugs)
        self.assertEqual([t[0] for t in TOOLS if t[2] == 'live'], [LIVE_SLUG])
        self.assertTrue(all(t[1] and t[3].startswith('A web app where') for t in TOOLS))

    def test_seed_creates_all_20_in_order(self):
        self.assertIn('20 created', seed())
        self.assertEqual(Tool.objects.count(), 20)
        self.assertEqual(Tool.objects.first().slug, LIVE_SLUG)
        self.assertEqual(Tool.objects.filter(status='live').count(), 1)
        self.assertEqual(Tool.objects.filter(status='coming_soon').count(), 19)
        self.assertEqual(Tool.objects.get(slug='qa-bot-from-website').name, 'Q&A Bot from Website')

    def test_seed_is_idempotent(self):
        seed(); seed(); seed()
        self.assertEqual(Tool.objects.count(), 20)
        self.assertEqual(Tool.objects.values('slug').distinct().count(), 20)
        self.assertIn('0 created', seed())

    def test_seed_keeps_admin_edits_unless_update_is_used(self):
        seed()
        Tool.objects.filter(slug='niche-scorecard').update(status='live', description='Edited in admin')
        seed()
        t = Tool.objects.get(slug='niche-scorecard')
        self.assertEqual((t.status, t.description), ('live', 'Edited in admin'))
        self.assertIn('1 updated', seed('--update'))
        t.refresh_from_db()
        self.assertEqual(t.status, 'coming_soon')
        self.assertTrue(t.description.startswith('A web app where'))
        self.assertEqual(Tool.objects.count(), 20)

    def test_seed_adds_only_missing_tools(self):
        seed()
        Tool.objects.filter(slug='call-to-follow-up').delete()
        self.assertIn('1 created', seed())
        self.assertEqual(Tool.objects.count(), 20)

    def test_absolute_url(self):
        seed()
        self.assertEqual(Tool.objects.get(slug=LIVE_SLUG).get_absolute_url(), '/tools/automation-idea-generator/')


class IndexPageTests(TestCase):
    def setUp(self):
        seed()
        self.html = self.client.get('/tools/').content.decode()
        self.boxes = re.findall(r'<li class="pop[^>]*data-tool="([^"]+)" data-status="([^"]+)"(.*?)</li>',
                                self.html, re.S)

    def test_20_boxes_each_with_name_description_and_button(self):
        self.assertEqual(len(self.boxes), 20)
        for tool in Tool.objects.all():
            self.assertIn(tool.name.replace('&', '&amp;'), self.html)
            self.assertIn(tool.description.replace("'", '&#x27;'), self.html)

    def test_live_tool_links_to_its_slug_and_the_rest_have_no_link(self):
        live = [b for b in self.boxes if b[1] == 'live']
        soon = [b for b in self.boxes if b[1] == 'coming_soon']
        self.assertEqual((len(live), len(soon)), (1, 19))
        self.assertIn('href="/tools/automation-idea-generator/"', live[0][2])
        self.assertIn('Open tool', live[0][2])
        for slug, _status, body in soon:
            self.assertNotIn('<a ', body, slug)
            self.assertNotIn('href=', body, slug)
            self.assertIn('Coming soon', body)
            self.assertIn('aria-disabled="true"', body)
            self.assertIn('btn-off', body)
            self.assertNotIn(f'/tools/{slug}/', self.html)

    def test_grid_is_responsive(self):
        self.assertIn('grid-cols-1', self.html)
        self.assertIn('sm:grid-cols-2', self.html)
        self.assertIn('lg:grid-cols-3', self.html)
        self.assertIn('name="viewport" content="width=device-width, initial-scale=1"', self.html)

    def test_live_tool_url_resolves_and_coming_soon_urls_404(self):
        r = self.client.get(f'/tools/{LIVE_SLUG}/')
        self.assertEqual(r.status_code, 302)  # the tool needs a login
        self.assertIn('/tools/accounts/login/', r['Location'])
        self.client.force_login(User.objects.create_user('u', password='S3cure-pass-xyz'))
        self.assertEqual(self.client.get(f'/tools/{LIVE_SLUG}/').status_code, 200)
        for slug, status, _ in self.boxes:
            if status == 'coming_soon':
                self.assertEqual(self.client.get(f'/tools/{slug}/').status_code, 404, slug)

    def test_empty_catalogue_message(self):
        Tool.objects.all().delete()
        self.assertContains(self.client.get('/tools/'), 'seed_tools')


class SiteChromeTests(TestCase):
    """Shared header/footer and theme, taken from thoufai.com."""

    def setUp(self):
        seed()
        self.html = self.client.get('/tools/').content.decode()

    def section(self, tag):
        return re.search(rf'<{tag}\b.*?</{tag}>', self.html, re.S).group(0)

    def test_header_nav_links_are_main_site_root_paths_and_tools_is_active(self):
        nav = re.search(r'<nav\b.*?</nav>', self.section('header'), re.S).group(0)
        links = re.findall(r'<a class="navlink" href="([^"]+)"([^>]*)>([^<]+)</a>', nav)
        self.assertEqual([(h, t) for h, _, t in links], [
            ('/', 'Home'), ('/blog.html', 'Blog'), ('/news.html', 'AI News'),
            ('/tools/', 'Tools'), ('/about.html', 'About')])
        for href, attrs, text in links:
            if text != 'Tools':
                self.assertTrue(href.startswith('/') and not href.startswith('/tools'), href)
                self.assertNotIn('aria-current', attrs, text)
        self.assertEqual(nav.count('aria-current="page"'), 1)
        self.assertRegex(nav, r'href="/tools/" aria-current="page">Tools<')

    def test_brand_logo_links_to_main_site_home(self):
        self.assertRegex(self.section('header'), r'<a [^>]*href="/" aria-label="ThoufAI home"')

    def test_footer_matches_site(self):
        footer = self.section('footer')
        hrefs = re.findall(r'href="([^"]+)"', footer)
        for expected in ['/about.html', '/disclosure.html', '/privacy.html', '/cookies.html', '/terms.html',
                         'mailto:hello@thoufai.com']:
            self.assertIn(expected, hrefs)
        self.assertTrue(all(h.startswith('/') and not h.startswith('/tools') or h.startswith('mailto:')
                            for h in hrefs), hrefs)
        self.assertIn('action="/subscribe"', footer)
        self.assertIn('Honest AI tool reviews in simple words.', footer)
        self.assertRegex(footer, r'&copy; 20\d\d ThoufAI\.com')

    def test_theme_and_fonts_match_the_site(self):
        for token in ["paper: '#f6f7fc'", "DEFAULT: '#0f1b3d'", "soft: '#4b5675'", "line: '#dce1f0'",
                      "DEFAULT: '#2a4bff'", "dark: '#1a33c9'", "wash: '#e4e9ff'", "DEFAULT: '#ffc933'",
                      "wash: '#fff4cc'", "mint: '#bff0d9'", "coral: '#ff7a6b'", "card: '14px'",
                      '"Bricolage Grotesque"', '"Source Serif 4"']:
            self.assertIn(token, self.html, token)
        self.assertIn('https://cdn.tailwindcss.com', self.html)
        self.assertIn('family=Bricolage+Grotesque', self.html)
        self.assertIn('family=Source+Serif+4', self.html)

    def test_account_strip_changes_with_login(self):
        self.assertContains(self.client.get('/tools/'), 'Log in')
        self.assertNotContains(self.client.get('/tools/'), 'My analyses')
        self.client.force_login(User.objects.create_user('u', password='S3cure-pass-xyz'))
        r = self.client.get('/tools/')
        self.assertContains(r, 'My analyses')
        self.assertContains(r, 'Log out')

    def test_pages_share_the_chrome(self):
        self.client.force_login(User.objects.create_user('u', password='S3cure-pass-xyz'))
        for url in ['/tools/automation-idea-generator/', '/tools/automation-idea-generator/history/']:
            html = self.client.get(url).content.decode()
            for needle in ['aria-label="ThoufAI home"', 'href="/blog.html"', 'action="/subscribe"',
                           'cdn.tailwindcss.com', 'width=device-width']:
                self.assertIn(needle, html, f'{url}: {needle}')
        self.client.logout()
        for url in ['/tools/accounts/login/', '/tools/accounts/signup/']:
            self.assertContains(self.client.get(url), 'href="/blog.html"')


class ErrorPageTests(TestCase):
    def test_404_is_styled_with_header_and_footer(self):
        r = self.client.get('/tools/does-not-exist/')
        self.assertEqual(r.status_code, 404)
        self.assertContains(r, 'That page does not exist', status_code=404)
        self.assertContains(r, 'aria-label="ThoufAI home"', status_code=404)
        self.assertContains(r, 'action="/subscribe"', status_code=404)
        self.assertContains(r, 'Back to tools', status_code=404)

    def test_other_error_templates_render_inside_the_site_layout(self):
        for name, text in [('403.html', 'do not have access'), ('400.html', 'could not understand'),
                           ('500.html', 'went wrong on our side'), ('403_csrf.html', 'session expired')]:
            html = render_to_string(name)
            self.assertIn(text, html, name)
            self.assertIn('aria-label="ThoufAI home"', html, name)
            self.assertIn('width=device-width', html, name)

    def test_csrf_failure_uses_the_styled_page(self):
        r = Client(enforce_csrf_checks=True).post(reverse('accounts:login'), {'username': 'a', 'password': 'b'})
        self.assertContains(r, 'Your session expired', status_code=403)
