import inspect
import json
from datetime import date, timedelta
from decimal import Decimal

from core.models import BankAccount, BankAccountInstance, Bill, DueBill
from core.month_plan import add_months, month_end, occurrence_date


class ToolError(Exception):
    pass


def _money(value):
    if value is None:
        return None
    return f'{Decimal(value):.2f}'


def _visible_name(related, user):
    """Hide a related label when the row belongs to a different user."""
    if related is None:
        return None
    owner_id = getattr(related, 'user_id', None)
    if owner_id is not None and owner_id != user.id:
        return None
    return related.name


def _parse_month(value, today):
    if not value:
        return today.replace(day=1)
    try:
        year_text, month_text = str(value).split('-')
        year, month = int(year_text), int(month_text)
        return date(year, month, 1)
    except (TypeError, ValueError):
        raise ToolError('month must be YYYY-MM.')


def _parse_day(value, field_name):
    if not value:
        return None
    try:
        year_text, month_text, day_text = str(value).split('-')
        return date(int(year_text), int(month_text), int(day_text))
    except (TypeError, ValueError):
        raise ToolError(f'{field_name} must be YYYY-MM-DD.')


def _clip(rows, limit):
    limit = max(1, min(int(limit or 100), 200))
    trimmed = rows[:limit]
    return trimmed, len(rows) > limit, len(rows)


def bills_missing_from_period(user, month=None, months_back=6, today=None):
    """Bills with a listing in the lookback window and none in the target month."""
    today = today or date.today()
    try:
        months_back = int(months_back)
    except (TypeError, ValueError):
        raise ToolError('months_back must be a whole number.')
    if months_back < 1 or months_back > 36:
        raise ToolError('months_back must be from 1 to 36.')
    target_start = _parse_month(month, today)
    target_end = month_end(target_start)
    history_start = add_months(target_start, -months_back)
    history_end = target_start - timedelta(days=1)

    listed_in_target = set()
    history = {}
    rows = DueBill.objects.filter(bill__user=user).select_related('bill', 'draft_account')
    for row in rows:
        when = occurrence_date(row.due_date, row.pay_date)
        if when is None:
            continue
        if target_start <= when <= target_end:
            listed_in_target.add(row.bill_id)
        elif history_start <= when <= history_end:
            history.setdefault(row.bill_id, []).append(row)

    missing = []
    for bill_id, occurrences in history.items():
        if bill_id in listed_in_target:
            continue
        latest = max(occurrences, key=lambda row: occurrence_date(row.due_date, row.pay_date))
        when = occurrence_date(latest.due_date, latest.pay_date)
        missing.append({
            'bill': latest.bill.name,
            'last_listed': when.isoformat(),
            'last_amount_due': _money(latest.amount_due),
            'draft_account': _visible_name(latest.draft_account, user),
            'times_in_lookback': len(occurrences),
        })
    missing.sort(key=lambda row: row['bill'].lower())
    return {
        'today': today.isoformat(),
        'month': target_start.strftime('%Y-%m'),
        'lookback_start': history_start.isoformat(),
        'lookback_end': history_end.isoformat(),
        'missing_count': len(missing),
        'missing': missing,
    }


def list_bills(user):
    bills = Bill.objects.filter(user=user).select_related('category', 'recurrence', 'draft_account')
    return {
        'bills': [
            {
                'name': bill.name,
                'default_amount_due': _money(bill.default_amount_due),
                'total_balance': _money(bill.total_balance),
                'category': _visible_name(bill.category, user),
                'recurrence': _visible_name(bill.recurrence, user),
                'draft_account': _visible_name(bill.draft_account, user),
                'priority': bill.priority,
            }
            for bill in bills.order_by('name')
        ]
    }


def list_accounts(user):
    labels = dict(BankAccount.PAY_ON_CHOICES)
    accounts = BankAccount.objects.filter(user=user).order_by('name')
    return {
        'accounts': [
            {'name': account.name, 'shows_up_on': labels.get(account.pay_on, account.pay_on)}
            for account in accounts
        ]
    }


def search_due_bills(user, start_date=None, end_date=None, bill=None, limit=100):
    start = _parse_day(start_date, 'start_date')
    end = _parse_day(end_date, 'end_date')
    rows = DueBill.objects.filter(bill__user=user).select_related('bill', 'status', 'draft_account')
    if bill:
        rows = rows.filter(bill__name__icontains=str(bill).strip())
    matched = []
    for row in rows.order_by('due_date', 'bill__name'):
        when = occurrence_date(row.due_date, row.pay_date)
        if start and (when is None or when < start):
            continue
        if end and (when is None or when > end):
            continue
        matched.append({
            'bill': row.bill.name,
            'amount_due': _money(row.amount_due),
            'total_balance': _money(row.total_balance),
            'due_date': row.due_date.isoformat(),
            'pay_date': row.pay_date.isoformat() if row.pay_date else None,
            'listed_on': when.isoformat() if when else None,
            'status': _visible_name(row.status, user),
            'draft_account': _visible_name(row.draft_account, user),
            'priority': row.priority,
        })
    page, truncated, total = _clip(matched, limit)
    return {'total': total, 'truncated': truncated, 'due_bills': page}


def search_balances(user, start_date=None, end_date=None, account=None, limit=100):
    start = _parse_day(start_date, 'start_date')
    end = _parse_day(end_date, 'end_date')
    rows = BankAccountInstance.objects.filter(bank_account__user=user).select_related('bank_account', 'status')
    if account:
        rows = rows.filter(bank_account__name__icontains=str(account).strip())
    matched = []
    for row in rows.order_by('due_date', 'bank_account__name'):
        when = occurrence_date(row.due_date, row.pay_date)
        if start and (when is None or when < start):
            continue
        if end and (when is None or when > end):
            continue
        matched.append({
            'account': row.bank_account.name,
            'balance': _money(row.balance),
            'due_date': row.due_date.isoformat(),
            'pay_date': row.pay_date.isoformat() if row.pay_date else None,
            'listed_on': when.isoformat() if when else None,
            'status': _visible_name(row.status, user),
        })
    page, truncated, total = _clip(matched, limit)
    return {'total': total, 'truncated': truncated, 'balances': page}


def month_summary(user, month=None, today=None):
    today = today or date.today()
    target_start = _parse_month(month, today)
    target_end = month_end(target_start)
    due_rows = search_due_bills(
        user,
        start_date=target_start.isoformat(),
        end_date=target_end.isoformat(),
        limit=200,
    )['due_bills']
    balance_rows = search_balances(
        user,
        start_date=target_start.isoformat(),
        end_date=target_end.isoformat(),
        limit=200,
    )['balances']
    amount = sum((Decimal(row['amount_due']) for row in due_rows), Decimal('0'))
    return {
        'month': target_start.strftime('%Y-%m'),
        'due_bill_count': len(due_rows),
        'amount_due_total': _money(amount),
        'bills': sorted({row['bill'] for row in due_rows}),
        'balance_count': len(balance_rows),
        'accounts': sorted({row['account'] for row in balance_rows}),
    }


TOOL_HANDLERS = {
    'bills_missing_from_period': bills_missing_from_period,
    'list_bills': list_bills,
    'list_accounts': list_accounts,
    'search_due_bills': search_due_bills,
    'search_balances': search_balances,
    'month_summary': month_summary,
}

TOOLS = [
    {
        'type': 'function',
        'name': 'bills_missing_from_period',
        'description': (
            'Find bills that were listed at least once in the months before a target month, '
            'but have no listing in that target month. Use this for questions like '
            '"what bills are not listed this month that were listed in the past 6 months."'
        ),
        'parameters': {
            'type': 'object',
            'properties': {
                'month': {'type': 'string', 'description': 'Target month as YYYY-MM. Omit for the current month.'},
                'months_back': {'type': 'integer', 'description': 'How many months before the target month to search. Default 6.'},
            },
        },
    },
    {
        'type': 'function',
        'name': 'list_bills',
        'description': 'List every bill defined for this user, including the default amount, category, recurrence, and draft account.',
        'parameters': {'type': 'object', 'properties': {}},
    },
    {
        'type': 'function',
        'name': 'list_accounts',
        'description': 'List bank accounts and whether each shows up on my paydays, her paydays, or the first of the month.',
        'parameters': {'type': 'object', 'properties': {}},
    },
    {
        'type': 'function',
        'name': 'search_due_bills',
        'description': 'Search listed due bills by date range and bill name. A bill is listed on its pay date, or its due date when the pay date is empty.',
        'parameters': {
            'type': 'object',
            'properties': {
                'start_date': {'type': 'string', 'description': 'YYYY-MM-DD inclusive.'},
                'end_date': {'type': 'string', 'description': 'YYYY-MM-DD inclusive.'},
                'bill': {'type': 'string', 'description': 'Part of the bill name.'},
                'limit': {'type': 'integer', 'description': 'Maximum rows to return, up to 200.'},
            },
        },
    },
    {
        'type': 'function',
        'name': 'search_balances',
        'description': 'Search recorded bank account balances by date range and account name.',
        'parameters': {
            'type': 'object',
            'properties': {
                'start_date': {'type': 'string', 'description': 'YYYY-MM-DD inclusive.'},
                'end_date': {'type': 'string', 'description': 'YYYY-MM-DD inclusive.'},
                'account': {'type': 'string', 'description': 'Part of the account name.'},
                'limit': {'type': 'integer', 'description': 'Maximum rows to return, up to 200.'},
            },
        },
    },
    {
        'type': 'function',
        'name': 'month_summary',
        'description': 'Summarize one month: which bills and accounts are listed, how many, and the total amount due.',
        'parameters': {
            'type': 'object',
            'properties': {
                'month': {'type': 'string', 'description': 'YYYY-MM. Omit for the current month.'},
            },
        },
    },
]


def run_tool(user, name, arguments):
    handler = TOOL_HANDLERS.get(name)
    if handler is None:
        return {'error': f'Unknown tool: {name}'}
    try:
        if not isinstance(arguments, dict):
            arguments = json.loads(arguments or '{}')
    except json.JSONDecodeError:
        return {'error': 'Tool arguments were not valid JSON.'}
    if not isinstance(arguments, dict):
        return {'error': 'Tool arguments must be an object.'}
    accepted = {
        parameter
        for parameter in inspect.signature(handler).parameters
        if parameter not in ('user', 'today')
    }
    try:
        return handler(user, **{key: value for key, value in arguments.items() if key in accepted})
    except ToolError as exc:
        return {'error': str(exc)}
