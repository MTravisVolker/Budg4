from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Q
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import Status, Recurrence, Category, BankAccount, BankAccountInstance, Bill, DueBill, AuditLog
from .ai.grok import GrokError, answer_with_grok
from .month_plan import build_month_plan, month_end, month_start, occurrence_date
from .serializers import (
    StatusSerializer, RecurrenceSerializer, CategorySerializer, BankAccountSerializer,
    BankAccountInstanceSerializer, BillSerializer, DueBillSerializer, AuditLogSerializer
)
from .throttles import AiChatRateThrottle

# Create your views here.

class CatalogViewSet(viewsets.ModelViewSet):
    """Shared catalog rows (user is null) plus rows owned by the signed-in user.

    Only a staff user can change a shared row. Everyone else can add their own.
    """

    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        return super().get_queryset().filter(Q(user=user) | Q(user__isnull=True))

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def _require_editable(self, instance):
        if instance.user_id is None and not self.request.user.is_staff:
            raise PermissionDenied('Shared entries can only be changed by an admin.')
        if instance.user_id is not None and instance.user_id != self.request.user.id:
            raise PermissionDenied('That entry is not yours.')

    def perform_update(self, serializer):
        self._require_editable(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._require_editable(instance)
        instance.delete()


class StatusViewSet(CatalogViewSet):
    queryset = Status.objects.all()
    serializer_class = StatusSerializer

class RecurrenceViewSet(CatalogViewSet):
    queryset = Recurrence.objects.all()
    serializer_class = RecurrenceSerializer

class CategoryViewSet(CatalogViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer

# User-specific models
class BankAccountViewSet(viewsets.ModelViewSet):
    serializer_class = BankAccountSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return BankAccount.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

class BankAccountInstanceViewSet(viewsets.ModelViewSet):
    serializer_class = BankAccountInstanceSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = BankAccountInstance.objects.filter(bank_account__user=self.request.user)
        start_date = self.request.query_params.get('start_date')
        end_date = self.request.query_params.get('end_date')
        
        if start_date and end_date:
            queryset = queryset.filter(
                pay_date__isnull=False,
                pay_date__gte=start_date,
                pay_date__lte=end_date
            )
        return queryset

class BillViewSet(viewsets.ModelViewSet):
    serializer_class = BillSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Bill.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

class DueBillViewSet(viewsets.ModelViewSet):
    serializer_class = DueBillSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = DueBill.objects.filter(bill__user=self.request.user)
        start_date = self.request.query_params.get('start_date')
        end_date = self.request.query_params.get('end_date')
        
        if start_date and end_date:
            queryset = queryset.filter(
                pay_date__isnull=False,
                pay_date__gte=start_date,
                pay_date__lte=end_date
            )
        return queryset

class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditLogSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return AuditLog.objects.filter(user=self.request.user)


def _parse_date(value, field_name):
    if value in (None, ''):
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    try:
        return datetime.strptime(str(value), '%Y-%m-%d').date()
    except ValueError:
        raise ValueError(f'{field_name} must be a YYYY-MM-DD date.')


def _parse_month(value):
    if value in (None, ''):
        return None
    try:
        parsed = datetime.strptime(str(value).strip(), '%Y-%m')
    except ValueError:
        raise ValueError('Month must be YYYY-MM.')
    return date(parsed.year, parsed.month, 1)


def _parse_money(value, field_name):
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise ValueError(f'{field_name} must be a number.')
    return amount.quantize(Decimal('0.01'))


class MonthPlanView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            target = _parse_month(request.query_params.get('month'))
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=400)
        user = request.user
        due_rows = list(DueBill.objects.filter(bill__user=user).select_related('bill'))
        account_rows = list(
            BankAccountInstance.objects.filter(bank_account__user=user).select_related('bank_account')
        )
        due_bills = [
            {
                'bill_id': row.bill_id,
                'name': row.bill.name,
                'amount_due': row.amount_due,
                'total_balance': row.total_balance,
                'draft_account': row.draft_account_id,
                'recurrence': row.recurrence_id,
                'priority': row.priority,
                'due_date': row.due_date,
                'pay_date': row.pay_date,
            }
            for row in due_rows
        ]
        accounts = [
            {
                'bank_account_id': row.bank_account_id,
                'name': row.bank_account.name,
                'balance': row.balance,
                'due_date': row.due_date,
                'pay_date': row.pay_date,
                'pay_on': row.bank_account.pay_on,
            }
            for row in account_rows
        ]
        upcoming = Status.objects.filter(name__iexact='upcoming').order_by('id').first()
        plan = build_month_plan(
            due_bills,
            accounts,
            {(row.bill_id, row.due_date) for row in due_rows},
            {(row.bank_account_id, row.due_date) for row in account_rows},
            upcoming.id if upcoming else None,
            target=target,
        )
        return Response(plan)

    def post(self, request):
        user = request.user
        bills = request.data.get('bills') or []
        accounts = request.data.get('accounts') or []
        if not isinstance(bills, list) or not isinstance(accounts, list):
            return Response({'detail': 'Choose the bills and accounts to create.'}, status=400)
        if not bills and not accounts:
            return Response({'detail': 'Choose at least one bill or account.'}, status=400)

        owned_bills = set(Bill.objects.filter(user=user).values_list('id', flat=True))
        owned_accounts = set(BankAccount.objects.filter(user=user).values_list('id', flat=True))
        visible = Q(user=user) | Q(user__isnull=True)
        status_ids = set(Status.objects.filter(visible).values_list('id', flat=True))
        recurrence_ids = set(Recurrence.objects.filter(visible).values_list('id', flat=True))
        created_dates = []
        created_bills = 0
        created_accounts = 0

        try:
            with transaction.atomic():
                for item in bills:
                    bill_id = int(item.get('bill') or 0)
                    if bill_id not in owned_bills:
                        raise ValueError('One of the bills is not yours.')
                    due_date = _parse_date(item.get('due_date'), 'Due date')
                    if due_date is None:
                        raise ValueError('Each bill needs a due date.')
                    pay_date = _parse_date(item.get('pay_date'), 'Pay date') or due_date
                    draft_account = item.get('draft_account') or None
                    if draft_account is not None and int(draft_account) not in owned_accounts:
                        raise ValueError('One of the draft accounts is not yours.')
                    status = item.get('status') or None
                    if status is not None and int(status) not in status_ids:
                        raise ValueError('That status does not exist.')
                    recurrence = item.get('recurrence') or None
                    if recurrence is not None and int(recurrence) not in recurrence_ids:
                        raise ValueError('That recurrence is not yours.')
                    if DueBill.objects.filter(bill_id=bill_id, due_date=due_date).exists():
                        continue
                    DueBill.objects.create(
                        bill_id=bill_id,
                        recurrence_id=int(recurrence) if recurrence else None,
                        amount_due=_parse_money(item.get('amount_due'), 'Amount due'),
                        total_balance=_parse_money(item.get('total_balance') or 0, 'Total balance'),
                        draft_account_id=int(draft_account) if draft_account else None,
                        due_date=due_date,
                        pay_date=pay_date,
                        status_id=int(status) if status else None,
                        priority=int(item.get('priority') or 0),
                    )
                    created_bills += 1
                    created_dates.append(occurrence_date(due_date, pay_date))

                for item in accounts:
                    account_id = int(item.get('bank_account') or 0)
                    if account_id not in owned_accounts:
                        raise ValueError('One of the bank accounts is not yours.')
                    due_date = _parse_date(item.get('due_date'), 'Due date')
                    if due_date is None:
                        raise ValueError('Each account needs a due date.')
                    pay_date = _parse_date(item.get('pay_date'), 'Pay date') or due_date
                    status = item.get('status') or None
                    if status is not None and int(status) not in status_ids:
                        raise ValueError('That status does not exist.')
                    if BankAccountInstance.objects.filter(bank_account_id=account_id, due_date=due_date).exists():
                        continue
                    BankAccountInstance.objects.create(
                        bank_account_id=account_id,
                        balance=_parse_money(item.get('balance'), 'Balance'),
                        due_date=due_date,
                        pay_date=pay_date,
                        status_id=int(status) if status else None,
                    )
                    created_accounts += 1
                    created_dates.append(occurrence_date(due_date, pay_date))
        except (ValueError, TypeError) as exc:
            message = str(exc) if isinstance(exc, ValueError) else 'One of the rows has a value that cannot be saved.'
            return Response({'detail': message}, status=400)

        if not created_dates:
            return Response({'detail': 'Those rows are already on the plan.'}, status=400)
        start = month_start(min(created_dates))
        end = month_end(max(created_dates))
        return Response({
            'created_bills': created_bills,
            'created_accounts': created_accounts,
            'start': start.isoformat(),
            'end': end.isoformat(),
        }, status=201)


AI_PROVIDERS = {
    'grok': answer_with_grok,
}


class AiChatView(APIView):
    """Answer a budget question with the user's own model key. The key is not stored or logged."""
    permission_classes = [IsAuthenticated]
    throttle_classes = [AiChatRateThrottle]

    def post(self, request):
        provider = (request.data.get('provider') or 'grok').strip().lower()
        answer_with = AI_PROVIDERS.get(provider)
        if answer_with is None:
            return Response({'detail': 'That AI provider is not available yet.'}, status=400)
        profile = getattr(request.user, 'account_profile', None)
        if profile is None or not profile.ai_chat_enabled:
            return Response({'detail': 'Turn on AI chat before sending a question. Your bills are sent to xAI only after you agree.'}, status=403)
        api_key = str(request.data.get('api_key') or '').strip()
        if not api_key:
            return Response({'detail': 'Add your Grok API key to chat.'}, status=400)
        messages = request.data.get('messages')
        if not isinstance(messages, list) or not messages:
            return Response({'detail': 'Send a question to ask.'}, status=400)
        cleaned = []
        for message in messages[-30:]:
            if not isinstance(message, dict):
                return Response({'detail': 'A chat message was not readable.'}, status=400)
            role = message.get('role')
            content = str(message.get('content') or '').strip()
            if role not in ('user', 'assistant') or not content:
                return Response({'detail': 'A chat message was not readable.'}, status=400)
            if len(content) > 8000:
                return Response({'detail': 'That message is too long.'}, status=400)
            cleaned.append({'role': role, 'content': content})
        if cleaned[-1]['role'] != 'user':
            return Response({'detail': 'Send a question to ask.'}, status=400)
        try:
            answer = answer_with(request.user, api_key, cleaned)
        except GrokError as exc:
            return Response({'detail': str(exc)}, status=exc.status)
        return Response({'answer': answer})
