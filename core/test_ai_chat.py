import json
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from core.ai.grok import answer_with_grok
from core.ai.tools import bills_missing_from_period
from core.models import AccountProfile, BankAccount, Bill, DueBill


class MissingBillsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='owner', password='secret')
        self.other = User.objects.create_user(username='other', password='secret')
        self.account = BankAccount.objects.create(user=self.user, name='Checking', font_color='#000')
        self.rent = Bill.objects.create(
            user=self.user, name='Rent', default_amount_due=Decimal('1000.00'), total_balance=Decimal('0.00'),
        )
        self.phone = Bill.objects.create(
            user=self.user, name='Phone', default_amount_due=Decimal('80.00'), total_balance=Decimal('0.00'),
        )
        self.old = Bill.objects.create(
            user=self.user, name='Old Gym', default_amount_due=Decimal('40.00'), total_balance=Decimal('0.00'),
        )
        foreign = Bill.objects.create(
            user=self.other, name='Secret', default_amount_due=Decimal('5.00'), total_balance=Decimal('0.00'),
        )
        DueBill.objects.create(
            bill=self.rent, amount_due=Decimal('1000.00'), total_balance=Decimal('0.00'),
            draft_account=self.account, due_date=date(2026, 11, 1), pay_date=date(2026, 11, 1),
        )
        DueBill.objects.create(
            bill=self.phone, amount_due=Decimal('80.00'), total_balance=Decimal('0.00'),
            due_date=date(2026, 11, 15), pay_date=date(2026, 11, 15),
        )
        DueBill.objects.create(
            bill=self.phone, amount_due=Decimal('80.00'), total_balance=Decimal('0.00'),
            due_date=date(2026, 12, 15), pay_date=date(2026, 12, 15),
        )
        DueBill.objects.create(
            bill=self.old, amount_due=Decimal('40.00'), total_balance=Decimal('0.00'),
            due_date=date(2026, 1, 5), pay_date=date(2026, 1, 5),
        )
        DueBill.objects.create(
            bill=foreign, amount_due=Decimal('5.00'), total_balance=Decimal('0.00'),
            due_date=date(2026, 11, 2), pay_date=date(2026, 11, 2),
        )

    def test_finds_bills_listed_in_the_past_six_months_but_not_this_month(self):
        result = bills_missing_from_period(
            self.user, month='2026-12', months_back=6, today=date(2026, 12, 3),
        )
        self.assertEqual(result['month'], '2026-12')
        self.assertEqual(result['lookback_start'], '2026-06-01')
        self.assertEqual([row['bill'] for row in result['missing']], ['Rent'])
        self.assertEqual(result['missing'][0]['last_listed'], '2026-11-01')
        self.assertEqual(result['missing'][0]['last_amount_due'], '1000.00')

    def test_does_not_include_another_users_bills(self):
        result = bills_missing_from_period(self.other, month='2026-12', months_back=6)
        self.assertEqual([row['bill'] for row in result['missing']], ['Secret'])


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


class AiChatApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='owner', password='secret')
        self.bill = Bill.objects.create(
            user=self.user, name='Rent', default_amount_due=Decimal('1000.00'), total_balance=Decimal('0.00'),
        )
        DueBill.objects.create(
            bill=self.bill, amount_due=Decimal('1000.00'), total_balance=Decimal('0.00'),
            due_date=date(2026, 11, 1), pay_date=date(2026, 11, 1),
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        AccountProfile.objects.create(user=self.user, ai_chat_enabled=True)

    def test_chat_stays_off_until_the_user_agrees(self):
        self.user.account_profile.ai_chat_enabled = False
        self.user.account_profile.save(update_fields=['ai_chat_enabled'])
        response = self.client.post('/api/ai/chat/', {
            'provider': 'grok',
            'api_key': 'secret-key',
            'messages': [{'role': 'user', 'content': 'What is missing?'}],
        }, format='json')
        self.assertEqual(response.status_code, 403)

    def test_requires_a_key(self):
        response = self.client.post('/api/ai/chat/', {
            'provider': 'grok',
            'messages': [{'role': 'user', 'content': 'What is missing?'}],
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('API key', response.data['detail'])

    def test_unknown_provider_is_rejected(self):
        response = self.client.post('/api/ai/chat/', {
            'provider': 'claude',
            'api_key': 'secret-key',
            'messages': [{'role': 'user', 'content': 'Hello'}],
        }, format='json')
        self.assertEqual(response.status_code, 400)

    @patch('core.ai.grok.post_responses')
    def test_tool_result_is_what_the_answer_is_based_on(self, post_responses):
        def respond(api_key, payload, timeout=120):
            self.assertEqual(api_key, 'secret-key')
            incoming = payload.get('input') or []
            if incoming and incoming[0].get('type') == 'function_call_output':
                found = json.loads(incoming[0]['output'])
                self.assertEqual(found['missing'][0]['bill'], 'Rent')
                return {'id': 'resp-2', 'output': [{
                    'type': 'message',
                    'content': [{'type': 'output_text', 'text': 'Rent was last listed on 2026-11-01.'}],
                }]}
            return {'id': 'resp-1', 'output': [{
                'type': 'function_call',
                'name': 'bills_missing_from_period',
                'call_id': 'call-1',
                'arguments': '{"month":"2026-12","months_back":6}',
            }]}

        post_responses.side_effect = respond
        response = self.client.post('/api/ai/chat/', {
            'provider': 'grok',
            'api_key': 'secret-key',
            'messages': [{'role': 'user', 'content': 'What bills are missing this month?'}],
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Rent', response.data['answer'])
        self.assertNotIn('secret-key', json.dumps(response.data))

    def test_answer_loop_stops_with_the_model_text(self):
        calls = {'n': 0}

        def respond(api_key, payload, timeout=120):
            calls['n'] += 1
            if calls['n'] == 1:
                return {'id': 'resp-1', 'output': [{
                    'type': 'function_call',
                    'name': 'list_bills',
                    'call_id': 'call-1',
                    'arguments': '{}',
                }]}
            return {'id': 'resp-2', 'output': [{
                'type': 'message',
                'content': [{'type': 'output_text', 'text': 'You have Rent.'}],
            }]}

        with patch('core.ai.grok.post_responses', side_effect=respond):
            answer = answer_with_grok(
                self.user,
                'secret-key',
                [{'role': 'user', 'content': 'What bills do I have?'}],
                today=date(2026, 12, 3),
            )
        self.assertEqual(answer, 'You have Rent.')
