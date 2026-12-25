"""Signup, password reset, export, deletion, and AI consent."""

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import serializers
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework.views import APIView

from core.authentication import enforce_csrf
from core.auth_views import clear_auth_cookies
from core.models import (
    AccountProfile, AuditLog, BankAccount, BankAccountInstance, Bill, Category, DueBill, Recurrence, Status,
)
from core.signals import skip_audit_logging
from core.turnstile import TurnstileError, client_ip, verify_turnstile


class SignupRateThrottle(AnonRateThrottle):
    scope = 'signup'


class ResetRateThrottle(AnonRateThrottle):
    scope = 'password'


class AccountRateThrottle(UserRateThrottle):
    scope = 'password'


def profile_for(user):
    profile, _created = AccountProfile.objects.get_or_create(user=user)
    return profile


def _turnstile_or_error(request):
    data = request.data if hasattr(request.data, 'get') else {}
    try:
        verify_turnstile(data.get('turnstile_token'), client_ip(request))
    except TurnstileError as exc:
        return Response({'detail': str(exc)}, status=400)
    return None


def _password_errors(password, user):
    try:
        validate_password(password, user)
    except DjangoValidationError as exc:
        return list(exc.messages)
    return []


class SiteConfigView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({
            'support_email': settings.SUPPORT_EMAIL,
            'password_reset_available': settings.PASSWORD_RESET_AVAILABLE,
        })


class SignupView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [SignupRateThrottle]

    def post(self, request):
        enforce_csrf(request)
        blocked = _turnstile_or_error(request)
        if blocked:
            return blocked
        username = str(request.data.get('username') or '').strip()
        email = str(request.data.get('email') or '').strip().lower()
        password = str(request.data.get('password') or '')
        confirm = str(request.data.get('confirm_password') or '')
        errors = {}
        if not username:
            errors['username'] = 'Enter a username.'
        elif User.objects.filter(username__iexact=username).exists():
            errors['username'] = 'That username is already taken.'
        if not email or '@' not in email:
            errors['email'] = 'Enter an email address.'
        elif User.objects.filter(email__iexact=email).exists():
            errors['email'] = 'That email is already used.'
        if password != confirm:
            errors['confirm_password'] = 'Enter the same password in both fields.'
        candidate = User(username=username or 'new-user', email=email)
        password_errors = _password_errors(password, candidate)
        if password_errors:
            errors['password'] = password_errors[0]
        if errors:
            return Response(errors, status=400)
        user = User.objects.create_user(username=username, email=email, password=password)
        user.is_staff = False
        user.is_superuser = False
        user.save(update_fields=['is_staff', 'is_superuser'])
        AccountProfile.objects.create(user=user)
        return Response({'detail': 'Account created. Sign in to open your budget.'}, status=201)


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ResetRateThrottle]

    def post(self, request):
        enforce_csrf(request)
        blocked = _turnstile_or_error(request)
        if blocked:
            return blocked
        generic = {'detail': 'If that email has an account, a reset link is on its way.'}
        if not settings.PASSWORD_RESET_AVAILABLE:
            return Response({'detail': 'Password reset email is not configured.'}, status=503)
        email = str(request.data.get('email') or '').strip()
        user = User.objects.filter(email__iexact=email, is_active=True).exclude(email='').first()
        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            link = f'{settings.PUBLIC_ORIGIN.rstrip("/")}/reset-password?uid={uid}&token={token}'
            send_mail(
                'Reset your Budg password',
                f'Use this link to choose a new password. It expires after one use.\n\n{link}\n',
                settings.DEFAULT_FROM_EMAIL,
                [user.email],
                fail_silently=False,
            )
        return Response(generic)


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ResetRateThrottle]

    def post(self, request):
        enforce_csrf(request)
        uid = str(request.data.get('uid') or '')
        token = str(request.data.get('token') or '')
        password = str(request.data.get('new_password') or '')
        confirm = str(request.data.get('confirm_password') or '')
        if password != confirm:
            return Response({'confirm_password': 'Enter the same password in both fields.'}, status=400)
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(uid)), is_active=True)
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            return Response({'detail': 'That reset link is not valid.'}, status=400)
        if not default_token_generator.check_token(user, token):
            return Response({'detail': 'That reset link is not valid.'}, status=400)
        errors = _password_errors(password, user)
        if errors:
            return Response({'new_password': errors[0]}, status=400)
        user.set_password(password)
        user.save(update_fields=['password'])
        return Response({'detail': 'Password updated. Sign in with the new password.'})


class AccountEmailView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [AccountRateThrottle]

    def post(self, request):
        email = str(request.data.get('email') or '').strip().lower()
        if not email or '@' not in email:
            return Response({'email': 'Enter an email address.'}, status=400)
        taken = User.objects.filter(email__iexact=email).exclude(pk=request.user.pk).exists()
        if taken:
            return Response({'email': 'That email is already used.'}, status=400)
        request.user.email = email
        request.user.save(update_fields=['email'])
        return Response({'email': email})


class AiConsentView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = profile_for(request.user)
        return Response({'ai_chat_enabled': profile.ai_chat_enabled})

    def post(self, request):
        enabled = request.data.get('enabled')
        if enabled not in (True, False):
            return Response({'detail': 'Choose whether AI chat may send your budget to xAI.'}, status=400)
        profile = profile_for(request.user)
        profile.ai_chat_enabled = enabled
        profile.ai_consent_at = timezone.now() if enabled else None
        profile.save(update_fields=['ai_chat_enabled', 'ai_consent_at'])
        return Response({'ai_chat_enabled': profile.ai_chat_enabled})


def _rows(queryset, fields):
    return list(queryset.values(*fields))


class AccountExportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        payload = {
            'username': user.get_username(),
            'email': user.email,
            'statuses': _rows(Status.objects.filter(user=user), ['id', 'name', 'highlight_color']),
            'recurrences': _rows(Recurrence.objects.filter(user=user), ['id', 'name', 'calculation']),
            'categories': _rows(Category.objects.filter(user=user), ['id', 'name']),
            'bank_accounts': _rows(
                BankAccount.objects.filter(user=user),
                ['id', 'name', 'font_color', 'url', 'pay_on'],
            ),
            'bank_account_balances': _rows(
                BankAccountInstance.objects.filter(bank_account__user=user),
                ['id', 'bank_account_id', 'balance', 'due_date', 'pay_date', 'status_id'],
            ),
            'bills': _rows(
                Bill.objects.filter(user=user),
                ['id', 'name', 'default_amount_due', 'total_balance', 'url', 'draft_account_id', 'category_id', 'recurrence_id', 'priority'],
            ),
            'due_bills': _rows(
                DueBill.objects.filter(bill__user=user),
                ['id', 'bill_id', 'recurrence_id', 'amount_due', 'total_balance', 'draft_account_id', 'due_date', 'pay_date', 'status_id', 'priority'],
            ),
        }
        response = Response(payload)
        response['Content-Disposition'] = 'attachment; filename="budg-export.json"'
        return response


class AccountDeleteSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm = serializers.CharField(write_only=True, trim_whitespace=False)


class AccountDeleteView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [AccountRateThrottle]

    def post(self, request):
        serializer = AccountDeleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data['confirm'] != 'DELETE':
            return Response({'confirm': 'Type DELETE to remove this account.'}, status=400)
        if not request.user.check_password(serializer.validated_data['password']):
            return Response({'password': 'Current password is incorrect.'}, status=400)
        user = request.user
        with skip_audit_logging():
            AuditLog.objects.filter(user=user).delete()
            user.delete()
        response = Response(status=204)
        clear_auth_cookies(response)
        return response
