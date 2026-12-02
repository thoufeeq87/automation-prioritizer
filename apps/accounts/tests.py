from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class AuthFlowTests(TestCase):
    def test_signup_creates_user_and_logs_in(self):
        r = self.client.post(reverse('accounts:signup'), {
            'username': 'founder', 'email': 'f@example.com',
            'password1': 'S3cure-pass-xyz', 'password2': 'S3cure-pass-xyz'})
        self.assertRedirects(r, reverse('analyzer:history'))
        self.assertTrue(User.objects.filter(username='founder').exists())
        self.assertEqual(self.client.get(reverse('analyzer:history')).status_code, 200)

    def test_signup_rejects_mismatched_passwords(self):
        r = self.client.post(reverse('accounts:signup'), {
            'username': 'x', 'password1': 'S3cure-pass-xyz', 'password2': 'different'})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.exists())

    def test_login_and_logout(self):
        User.objects.create_user('a', password='S3cure-pass-xyz')
        r = self.client.post(reverse('accounts:login'), {'username': 'a', 'password': 'S3cure-pass-xyz'})
        self.assertRedirects(r, reverse('analyzer:history'))
        self.client.post(reverse('accounts:logout'))
        r = self.client.get(reverse('analyzer:history'))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse('accounts:login'), r.url)

    def test_bad_login_fails(self):
        User.objects.create_user('a', password='S3cure-pass-xyz')
        r = self.client.post(reverse('accounts:login'), {'username': 'a', 'password': 'nope'})
        self.assertEqual(r.status_code, 200)

    def test_history_requires_login(self):
        r = self.client.get(reverse('analyzer:history'))
        self.assertEqual(r.status_code, 302)
