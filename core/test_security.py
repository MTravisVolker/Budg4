from decimal import Decimal

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from core.ai.tools import list_bills
from core.turnstile import DUMMY_TOKEN
from core.models import AuditLog, BankAccount, BankAccountInstance, Bill, Category, DueBill, Status


class OwnershipTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='owner', password='secret')
        self.other = User.objects.create_user(username='other', password='secret')
        self.account = BankAccount.objects.create(user=self.user, name='Checking', font_color='#000')
        self.foreign_account = BankAccount.objects.create(user=self.other, name='Secret Account', font_color='#111')
        self.bill = Bill.objects.create(
            user=self.user, name='Rent', default_amount_due=Decimal('1000.00'), total_balance=Decimal('0.00'),
        )
        self.foreign_bill = Bill.objects.create(
            user=self.other, name='Secret Bill', default_amount_due=Decimal('5.00'), total_balance=Decimal('0.00'),
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_cannot_create_a_due_bill_on_someone_elses_bill(self):
        response = self.client.post('/api/duebills/', {
            'bill': self.foreign_bill.id,
            'amount_due': '5.00',
            'total_balance': '0.00',
            'due_date': '2026-12-01',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(DueBill.objects.filter(bill=self.foreign_bill).exists())

    def test_cannot_point_a_bill_at_someone_elses_account(self):
        response = self.client.patch(f'/api/bills/{self.bill.id}/', {
            'draft_account': self.foreign_account.id,
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.bill.refresh_from_db()
        self.assertIsNone(self.bill.draft_account_id)

    def test_can_point_a_bill_at_a_shared_category(self):
        shared = Category.objects.create(name='Housing')
        response = self.client.patch(f'/api/bills/{self.bill.id}/', {
            'category': shared.id,
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.bill.refresh_from_db()
        self.assertEqual(self.bill.category_id, shared.id)

    def test_cannot_use_another_users_category(self):
        private = Category.objects.create(user=self.other, name='Hidden')
        response = self.client.patch(f'/api/bills/{self.bill.id}/', {
            'category': private.id,
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.bill.refresh_from_db()
        self.assertIsNone(self.bill.category_id)

    def test_cannot_record_a_balance_on_someone_elses_account(self):
        response = self.client.post('/api/bankaccountinstances/', {
            'bank_account': self.foreign_account.id,
            'balance': '10.00',
            'due_date': '2026-12-01',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(BankAccountInstance.objects.filter(bank_account=self.foreign_account).exists())

    def test_ai_hides_a_foreign_account_name(self):
        self.bill.draft_account = self.foreign_account
        self.bill.save()
        result = list_bills(self.user)
        self.assertIsNone(result['bills'][0]['draft_account'])

    def test_catalog_rows_stay_with_their_owner(self):
        shared = Status.objects.create(name='Upcoming', highlight_color='#ccc')
        created = self.client.post('/api/statuses/', {
            'name': 'Mine',
            'highlight_color': '#fff',
        }, format='json')
        self.assertEqual(created.status_code, 201)
        self.assertTrue(created.data['editable'])
        self.assertEqual(created.data['user'], self.user.id)

        listed = self.client.get('/api/statuses/')
        self.assertEqual(listed.status_code, 200)
        self.assertEqual({row['id'] for row in listed.data}, {shared.id, created.data['id']})

        other_client = APIClient()
        other_client.force_authenticate(self.other)
        other_rows = other_client.get('/api/statuses/').data
        self.assertEqual([row['id'] for row in other_rows], [shared.id])
        self.assertFalse(other_rows[0]['editable'])
        self.assertEqual(other_client.get(f"/api/statuses/{created.data['id']}/").status_code, 404)

        blocked = self.client.delete(f'/api/statuses/{shared.id}/')
        self.assertEqual(blocked.status_code, 403)
        self.assertTrue(Status.objects.filter(id=shared.id).exists())

        staff = User.objects.create_user(username='staff', password='secret', is_staff=True)
        staff_client = APIClient()
        staff_client.force_authenticate(staff)
        renamed = staff_client.patch(f'/api/statuses/{shared.id}/', {'name': 'Upcoming'}, format='json')
        self.assertEqual(renamed.status_code, 200)

    def test_audit_log_cannot_be_written_through_the_api(self):
        self.client.patch(f'/api/bills/{self.bill.id}/', {'name': 'Rent'}, format='json')
        log = AuditLog.objects.filter(user=self.user).first()
        self.assertIsNotNone(log)
        self.assertEqual(self.client.get('/api/auditlogs/').status_code, 200)
        self.assertEqual(self.client.post('/api/auditlogs/', {
            'table_name': 'Bill',
            'row_id': self.bill.id,
            'action': 'add',
        }, format='json').status_code, 405)
        self.assertEqual(self.client.delete(f'/api/auditlogs/{log.id}/').status_code, 405)
        self.assertTrue(AuditLog.objects.filter(id=log.id).exists())


def sign_in(client, username='owner', password='secret', token=DUMMY_TOKEN, **extra):
    return client.post('/api/token/', {
        'username': username,
        'password': password,
        'turnstile_token': token,
    }, format='json', **extra)


class SessionCookieTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='owner', password='secret')
        self.client = APIClient()

    def test_login_sets_httponly_cookies_and_hides_the_tokens(self):
        response = sign_in(self.client)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('access', response.data)
        self.assertNotIn('refresh', response.data)
        access = response.cookies['budg_access']
        refresh = response.cookies['budg_refresh']
        self.assertTrue(access['httponly'])
        self.assertTrue(refresh['httponly'])
        self.assertEqual(access['path'], '/api/')
        self.assertEqual(refresh['path'], '/api/token/')
        session = self.client.get('/api/session/')
        self.assertEqual(session.status_code, 200)
        self.assertEqual(session.data['username'], 'owner')

    def test_logout_revokes_the_session(self):
        sign_in(self.client)
        self.assertEqual(self.client.post('/api/token/logout/').status_code, 204)
        self.assertEqual(self.client.get('/api/session/').status_code, 401)
        self.assertEqual(self.client.post('/api/token/refresh/').status_code, 401)

    def test_refresh_rotates_the_cookie(self):
        sign_in(self.client)
        first = self.client.cookies['budg_refresh'].value
        refreshed = self.client.post('/api/token/refresh/')
        self.assertEqual(refreshed.status_code, 200)
        self.assertNotEqual(self.client.cookies['budg_refresh'].value, first)
        self.assertEqual(self.client.get('/api/session/').status_code, 200)

    def test_login_requires_a_csrf_token_when_the_client_enforces_it(self):
        client = APIClient(enforce_csrf_checks=True)
        blocked = sign_in(client)
        self.assertEqual(blocked.status_code, 403)
        client.get('/api/csrf/')
        token = client.cookies['csrftoken'].value
        allowed = sign_in(client, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(allowed.status_code, 200)

    def test_login_is_rate_limited(self):
        for _ in range(5):
            response = sign_in(self.client)
            self.assertEqual(response.status_code, 200)
        blocked = sign_in(self.client)
        self.assertEqual(blocked.status_code, 429)


class ChangePasswordTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username='owner', password='secret')
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.new_password = 'purple-finance-notebook'

    def test_changes_the_password_and_signs_out_other_sessions(self):
        browser = APIClient()
        sign_in(browser)
        old_refresh = browser.cookies['budg_refresh'].value
        response = browser.post('/api/account/password/', {
            'current_password': 'secret',
            'new_password': self.new_password,
            'confirm_password': self.new_password,
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['detail'], 'Password changed.')
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.new_password))
        self.assertEqual(browser.get('/api/session/').status_code, 200)

        other_device = APIClient()
        other_device.cookies['budg_refresh'] = old_refresh
        self.assertEqual(other_device.post('/api/token/refresh/').status_code, 401)
        self.assertEqual(sign_in(APIClient(), password='secret').status_code, 401)
        self.assertEqual(sign_in(APIClient(), password=self.new_password).status_code, 200)

    def test_rejects_a_short_password(self):
        response = self.client.post('/api/account/password/', {
            'current_password': 'secret',
            'new_password': 'short-pass',
            'confirm_password': 'short-pass',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('12', response.data['new_password'][0])
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('secret'))

    def test_rejects_the_wrong_current_password(self):
        response = self.client.post('/api/account/password/', {
            'current_password': 'not-the-password',
            'new_password': self.new_password,
            'confirm_password': self.new_password,
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('incorrect', response.data['current_password'][0])

    def test_rejects_a_confirmation_that_does_not_match(self):
        response = self.client.post('/api/account/password/', {
            'current_password': 'secret',
            'new_password': self.new_password,
            'confirm_password': 'purple-finance-notebooks',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('same password', response.data['confirm_password'][0])

    def test_requires_a_signed_in_user(self):
        guest = APIClient()
        response = guest.post('/api/account/password/', {
            'current_password': 'secret',
            'new_password': self.new_password,
            'confirm_password': self.new_password,
        }, format='json')
        self.assertEqual(response.status_code, 401)
