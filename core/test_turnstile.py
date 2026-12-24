import json
import urllib.error
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from core.test_security import sign_in
from core.turnstile import (
    DUMMY_TOKEN,
    INTERACTIVE_SITE_KEY,
    PASS_SECRET,
    TurnstileError,
    resolve_keys,
    verify_turnstile,
)


class TurnstileKeyTests(SimpleTestCase):
    def test_local_development_uses_the_interactive_test_widget(self):
        self.assertEqual(resolve_keys(True, '', ''), (INTERACTIVE_SITE_KEY, PASS_SECRET))

    def test_a_public_site_requires_real_keys(self):
        with self.assertRaises(ImproperlyConfigured):
            resolve_keys(False, '', '')
        with self.assertRaises(ImproperlyConfigured):
            resolve_keys(False, INTERACTIVE_SITE_KEY, PASS_SECRET)
        with self.assertRaises(ImproperlyConfigured):
            resolve_keys(True, 'only-the-site-key', '')

    def test_a_public_site_keeps_a_real_pair(self):
        self.assertEqual(resolve_keys(False, 'site-key', 'secret-key'), ('site-key', 'secret-key'))


class TurnstileVerifyTests(SimpleTestCase):
    def test_the_local_test_widget_accepts_only_the_dummy_token(self):
        verify_turnstile(DUMMY_TOKEN)
        with self.assertRaises(TurnstileError):
            verify_turnstile('forged-token')
        with self.assertRaisesMessage(TurnstileError, 'Confirm you are human'):
            verify_turnstile('')

    @override_settings(TURNSTILE_SECRET_KEY='real-secret', TURNSTILE_SITE_KEY='real-site')
    @patch('urllib.request.urlopen')
    def test_a_real_widget_is_confirmed_with_cloudflare(self, urlopen):
        urlopen.return_value.__enter__.return_value.read.return_value = b'{"success": true}'
        verify_turnstile('token-from-widget', '127.0.0.1')
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, 'https://challenges.cloudflare.com/turnstile/v0/siteverify')
        self.assertIn(b'secret=real-secret', request.data)
        self.assertIn(b'response=token-from-widget', request.data)
        self.assertIn(b'remoteip=127.0.0.1', request.data)

    @override_settings(TURNSTILE_SECRET_KEY='real-secret', TURNSTILE_SITE_KEY='real-site')
    @patch('urllib.request.urlopen')
    def test_cloudflare_rejection_and_outages_stay_on_the_login_form(self, urlopen):
        urlopen.return_value.__enter__.return_value.read.return_value = json.dumps({
            'success': False,
            'error-codes': ['invalid-input-response'],
        }).encode()
        with self.assertRaisesMessage(TurnstileError, 'Human check failed'):
            verify_turnstile('token-from-widget')

        urlopen.side_effect = urllib.error.URLError('offline')
        with self.assertRaisesMessage(TurnstileError, 'could not be reached'):
            verify_turnstile('token-from-widget')


class TurnstileLoginTests(TestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_user(username='owner', password='secret')
        self.client = APIClient()

    def test_the_site_key_is_public_and_the_secret_is_not(self):
        response = self.client.get('/api/turnstile/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['site_key'], INTERACTIVE_SITE_KEY)
        self.assertNotIn('secret', response.data)

    def test_login_requires_the_human_check(self):
        missing = sign_in(self.client, token='')
        self.assertEqual(missing.status_code, 400)
        self.assertIn('human', missing.data['detail'].lower())
        self.assertNotIn('budg_access', self.client.cookies)
        self.assertEqual(self.client.get('/api/session/').status_code, 401)

        forged = sign_in(self.client, token='forged-token')
        self.assertEqual(forged.status_code, 400)
        self.assertEqual(self.client.get('/api/session/').status_code, 401)

    def test_a_wrong_password_still_fails_after_the_human_check(self):
        response = sign_in(self.client, password='nope')
        self.assertEqual(response.status_code, 401)
        self.assertNotIn('human', json.dumps(response.data).lower())

    @override_settings(TURNSTILE_SECRET_KEY='real-secret', TURNSTILE_SITE_KEY='real-site')
    @patch('urllib.request.urlopen')
    def test_login_uses_cloudflare_before_it_accepts_the_password(self, urlopen):
        urlopen.return_value.__enter__.return_value.read.return_value = b'{"success": false}'
        rejected = sign_in(self.client, token='token-from-widget')
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(self.client.get('/api/session/').status_code, 401)

        urlopen.return_value.__enter__.return_value.read.return_value = b'{"success": true}'
        accepted = sign_in(self.client, token='token-from-widget')
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(self.client.get('/api/session/').status_code, 200)
