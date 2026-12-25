from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from core.models import AccountProfile, Bill
from core.turnstile import DUMMY_TOKEN


@override_settings(
    PASSWORD_RESET_AVAILABLE=True,
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    PUBLIC_ORIGIN='https://budg.example',
    DEFAULT_FROM_EMAIL='budg@example.com',
)
class AccountLifecycleTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_signup_creates_a_customer_who_is_not_staff(self):
        response = self.client.post('/api/account/signup/', {
            'username': 'casey',
            'email': 'casey@example.com',
            'password': 'purple-finance-notebook',
            'confirm_password': 'purple-finance-notebook',
            'turnstile_token': DUMMY_TOKEN,
        }, format='json')
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(username='casey')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(AccountProfile.objects.filter(user=user, ai_chat_enabled=False).exists())

    def test_signup_rejects_a_short_password(self):
        response = self.client.post('/api/account/signup/', {
            'username': 'casey',
            'email': 'casey@example.com',
            'password': 'short',
            'confirm_password': 'short',
            'turnstile_token': DUMMY_TOKEN,
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(username='casey').exists())

    def test_password_reset_emails_a_link_and_accepts_it_once(self):
        user = User.objects.create_user(
            username='casey', email='casey@example.com', password='purple-finance-notebook',
        )
        requested = self.client.post('/api/account/password-reset/', {
            'email': 'casey@example.com',
            'turnstile_token': DUMMY_TOKEN,
        }, format='json')
        self.assertEqual(requested.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body
        query = body.strip().split('reset-password?')[1]
        parts = dict(item.split('=') for item in query.split('&'))
        confirmed = self.client.post('/api/account/password-reset/confirm/', {
            'uid': parts['uid'],
            'token': parts['token'],
            'new_password': 'another-long-password',
            'confirm_password': 'another-long-password',
        }, format='json')
        self.assertEqual(confirmed.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.check_password('another-long-password'))
        reused = self.client.post('/api/account/password-reset/confirm/', {
            'uid': parts['uid'],
            'token': parts['token'],
            'new_password': 'third-long-password',
            'confirm_password': 'third-long-password',
        }, format='json')
        self.assertEqual(reused.status_code, 400)

    def test_export_and_delete_stay_with_the_signed_in_user(self):
        user = User.objects.create_user(username='casey', password='purple-finance-notebook')
        other = User.objects.create_user(username='other', password='purple-finance-notebook')
        Bill.objects.create(user=user, name='Rent', default_amount_due='10.00', total_balance='0.00')
        Bill.objects.create(user=other, name='Secret', default_amount_due='5.00', total_balance='0.00')
        self.client.force_authenticate(user)
        exported = self.client.get('/api/account/export/')
        self.assertEqual(exported.status_code, 200)
        names = [row['name'] for row in exported.data['bills']]
        self.assertEqual(names, ['Rent'])
        deleted = self.client.post('/api/account/delete/', {
            'password': 'purple-finance-notebook',
            'confirm': 'DELETE',
        }, format='json')
        self.assertEqual(deleted.status_code, 204)
        self.assertFalse(User.objects.filter(username='casey').exists())
        self.assertTrue(User.objects.filter(username='other').exists())
        self.assertTrue(Bill.objects.filter(name='Secret').exists())
