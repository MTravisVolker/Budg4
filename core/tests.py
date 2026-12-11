from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.test import APIClient

from core.exceptions import GENERIC_DETAIL, api_exception_handler
from core.models import BankAccount, BankAccountInstance, Bill, DueBill, Status
from core.month_plan import build_month_plan


class ApiExceptionHandlerTests(TestCase):
    def test_passes_through_drf_errors(self):
        response = api_exception_handler(NotFound(), {})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(str(response.data['detail']), 'Not found.')

    def test_passes_through_validation_errors(self):
        response = api_exception_handler(ValidationError({'name': ['This field is required.']}), {})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['name'], ['This field is required.'])

    def test_unhandled_exception_is_json(self):
        response = api_exception_handler(RuntimeError('database down'), {})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.data, {'detail': GENERIC_DETAIL})


def _account_row(account_id, name, balance, due, pay_on='my_payday'):
    return {
        'bank_account_id': account_id,
        'name': name,
        'balance': Decimal(balance),
        'due_date': due,
        'pay_date': due,
        'pay_on': pay_on,
    }


def _bill_row(bill_id, name, amount, due, pay=None):
    return {
        'bill_id': bill_id,
        'name': name,
        'amount_due': Decimal(amount),
        'total_balance': Decimal('0.00'),
        'draft_account': None,
        'recurrence': None,
        'priority': 1,
        'due_date': due,
        'pay_date': pay or due,
    }


class MonthPlanTests(TestCase):
    def test_latest_month_is_copied_forward_and_older_only_rows_stay_unchecked(self):
        plan = build_month_plan(
            [
                _bill_row(1, 'Rent', '1000.00', date(2026, 10, 1)),
                _bill_row(1, 'Rent', '1100.00', date(2026, 11, 1)),
                _bill_row(2, 'Gym', '40.00', date(2026, 10, 5)),
            ],
            [{
                'bank_account_id': 7,
                'name': 'Checking',
                'balance': Decimal('250.00'),
                'due_date': date(2026, 11, 1),
                'pay_date': date(2026, 11, 1),
            }],
            set(),
            set(),
            upcoming_status_id=4,
        )
        rent = next(row for row in plan['bills'] if row['name'] == 'Rent')
        gym = next(row for row in plan['bills'] if row['name'] == 'Gym')
        self.assertEqual(plan['target_month'], '2026-12')
        self.assertEqual(plan['target_label'], 'December 2026')
        self.assertEqual(rent['due_date'], '2026-12-01')
        self.assertEqual(rent['amount_due'], '1100.00')
        self.assertTrue(rent['selected'])
        self.assertIn('1100.00', rent['note'])
        self.assertFalse(gym['selected'])
        self.assertEqual(gym['due_date'], '2026-12-05')
        self.assertEqual(plan['accounts'][0]['balance'], '250.00')
        self.assertEqual(plan['accounts'][0]['status'], 4)

    def test_rows_already_in_the_target_month_are_not_selected(self):
        plan = build_month_plan(
            [_bill_row(1, 'Rent', '1000.00', date(2026, 11, 1))],
            [],
            {(1, date(2026, 12, 1))},
            set(),
            None,
        )
        self.assertFalse(plan['bills'][0]['selected'])
        self.assertTrue(plan['bills'][0]['already_exists'])

    def test_a_single_mistyped_future_date_does_not_move_the_plan(self):
        plan = build_month_plan(
            [
                _bill_row(1, 'Rent', '1000.00', date(2026, 11, 1)),
                _bill_row(2, 'Phone', '80.00', date(2026, 11, 15)),
                _bill_row(2, 'Phone', '80.00', date(2026, 8, 27), date(2027, 8, 27)),
            ],
            [],
            set(),
            set(),
            None,
        )
        self.assertEqual(plan['target_label'], 'December 2026')
        self.assertEqual([row['name'] for row in plan['bills']], ['Rent', 'Phone'])
        self.assertTrue(all(row['due_date'].startswith('2026-12') for row in plan['bills']))

    def test_payday_accounts_land_on_the_fridays_in_the_target_month(self):
        plan = build_month_plan(
            [
                _bill_row(1, 'Rent', '1000.00', date(2026, 11, 1)),
                _bill_row(2, 'Phone', '80.00', date(2026, 11, 15)),
            ],
            [
                _account_row(7, 'Unitus', '10.00', date(2026, 11, 6), 'my_payday'),
                _account_row(7, 'Unitus', '20.00', date(2026, 11, 20), 'my_payday'),
                _account_row(8, 'U.S. Bank', '30.00', date(2026, 10, 30), 'her_payday'),
                _account_row(8, 'U.S. Bank', '40.00', date(2026, 11, 13), 'her_payday'),
                _account_row(8, 'U.S. Bank', '50.00', date(2026, 11, 27), 'her_payday'),
                _account_row(9, 'Rivermark', '60.00', date(2026, 11, 1), 'month_start'),
            ],
            set(),
            {(8, date(2026, 12, 11))},
            None,
        )
        self.assertEqual(
            [(row['name'], row['pay_date'], row['balance']) for row in plan['accounts']],
            [
                ('Rivermark', '2026-12-01', '60.00'),
                ('Unitus', '2026-12-04', '20.00'),
                ('U.S. Bank', '2026-12-11', '50.00'),
                ('Unitus', '2026-12-18', '20.00'),
                ('U.S. Bank', '2026-12-25', '50.00'),
            ],
        )
        unitus = [row for row in plan['accounts'] if row['name'] == 'Unitus']
        self.assertTrue(all(row['selected'] for row in unitus))
        self.assertIn('My payday.', unitus[0]['note'])
        hers = {row['pay_date']: row for row in plan['accounts'] if row['name'] == 'U.S. Bank'}
        self.assertFalse(hers['2026-12-11']['selected'])
        self.assertTrue(hers['2026-12-11']['already_exists'])
        self.assertTrue(hers['2026-12-25']['selected'])
        self.assertIn('Her payday.', hers['2026-12-25']['note'])
        self.assertIn('first of the month', plan['accounts'][0]['note'])

    def test_a_month_with_three_paydays_keeps_all_three(self):
        plan = build_month_plan(
            [
                _bill_row(1, 'Rent', '1000.00', date(2026, 9, 1)),
                _bill_row(2, 'Phone', '80.00', date(2026, 9, 15)),
            ],
            [
                _account_row(8, 'U.S. Bank', '10.00', date(2026, 9, 4), 'her_payday'),
                _account_row(8, 'U.S. Bank', '20.00', date(2026, 9, 18), 'her_payday'),
            ],
            set(),
            set(),
            None,
            target=date(2026, 10, 1),
        )
        self.assertEqual(
            [row['pay_date'] for row in plan['accounts']],
            ['2026-10-02', '2026-10-16', '2026-10-30'],
        )

    def test_empty_history_has_no_rows(self):
        plan = build_month_plan([], [], set(), set(), None)
        self.assertEqual(plan['bills'], [])
        self.assertIsNone(plan['target_month'])
        self.assertIn('no bills', plan['message'])

    def test_chosen_month_is_built_from_the_two_months_before_it(self):
        plan = build_month_plan(
            [
                _bill_row(1, 'Rent', '900.00', date(2026, 10, 1)),
                _bill_row(1, 'Rent', '1000.00', date(2026, 11, 1)),
                _bill_row(1, 'Rent', '1000.00', date(2026, 12, 1)),
                _bill_row(2, 'Phone', '80.00', date(2026, 12, 15)),
                _bill_row(3, 'Gym', '40.00', date(2026, 11, 5)),
            ],
            [],
            {(1, date(2026, 12, 1))},
            set(),
            None,
            target=date(2026, 12, 3),
        )
        self.assertEqual(plan['target_month'], '2026-12')
        self.assertEqual(plan['target_label'], 'December 2026')
        rent = next(row for row in plan['bills'] if row['name'] == 'Rent')
        gym = next(row for row in plan['bills'] if row['name'] == 'Gym')
        self.assertEqual(rent['due_date'], '2026-12-01')
        self.assertTrue(rent['already_exists'])
        self.assertFalse(rent['selected'])
        self.assertEqual(gym['due_date'], '2026-12-05')
        self.assertTrue(gym['selected'])
        self.assertEqual([row['name'] for row in plan['bills']], ['Rent', 'Gym'])


class MonthPlanApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='planner', password='secret')
        self.other = User.objects.create_user(username='other', password='secret')
        self.account = BankAccount.objects.create(user=self.user, name='Checking', font_color='#000')
        self.bill = Bill.objects.create(
            user=self.user,
            name='Rent',
            default_amount_due=Decimal('1000.00'),
            total_balance=Decimal('0.00'),
        )
        DueBill.objects.create(
            bill=self.bill,
            amount_due=Decimal('1000.00'),
            total_balance=Decimal('0.00'),
            draft_account=self.account,
            due_date=date(2026, 11, 1),
            pay_date=date(2026, 11, 1),
            priority=2,
        )
        BankAccountInstance.objects.create(
            bank_account=self.account,
            balance=Decimal('80.00'),
            due_date=date(2026, 11, 1),
            pay_date=date(2026, 11, 1),
        )
        Status.objects.create(name='Upcoming', highlight_color='#ccc')
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_preview_and_create_next_month(self):
        preview = self.client.get('/api/month-plan/')
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.data['target_month'], '2026-12')
        self.assertEqual(preview.data['bills'][0]['due_date'], '2026-12-01')
        created = self.client.post('/api/month-plan/', {
            'bills': preview.data['bills'],
            'accounts': preview.data['accounts'],
        }, format='json')
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data['created_bills'], 1)
        self.assertEqual(created.data['created_accounts'], 1)
        self.assertTrue(DueBill.objects.filter(bill=self.bill, due_date=date(2026, 12, 1)).exists())

    def test_preview_uses_the_chosen_month(self):
        DueBill.objects.create(
            bill=self.bill,
            amount_due=Decimal('1100.00'),
            total_balance=Decimal('0.00'),
            due_date=date(2026, 12, 1),
            pay_date=date(2026, 12, 1),
            priority=2,
        )
        preview = self.client.get('/api/month-plan/', {'month': '2026-12'})
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.data['target_month'], '2026-12')
        self.assertEqual(preview.data['target_label'], 'December 2026')
        self.assertEqual(preview.data['bills'][0]['due_date'], '2026-12-01')
        self.assertTrue(preview.data['bills'][0]['already_exists'])

    def test_invalid_month_is_rejected(self):
        response = self.client.get('/api/month-plan/', {'month': 'December'})
        self.assertEqual(response.status_code, 400)

    def test_create_rejects_another_users_bill(self):
        foreign = Bill.objects.create(
            user=self.other,
            name='Theirs',
            default_amount_due=Decimal('5.00'),
            total_balance=Decimal('0.00'),
        )
        response = self.client.post('/api/month-plan/', {
            'bills': [{
                'bill': foreign.id,
                'amount_due': '5.00',
                'total_balance': '0.00',
                'due_date': '2026-12-01',
                'pay_date': '2026-12-01',
                'priority': 0,
            }],
            'accounts': [],
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(DueBill.objects.filter(bill=foreign).exists())
