from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from core.authentication import enforce_csrf
from core.turnstile import TurnstileError, client_ip, verify_turnstile


class LoginRateThrottle(AnonRateThrottle):
    scope = 'login'


class RefreshRateThrottle(AnonRateThrottle):
    scope = 'refresh'


class PasswordChangeRateThrottle(UserRateThrottle):
    scope = 'password'


def _set_cookie(response, name, value, max_age, path):
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        path=path,
        secure=not settings.DEBUG,
        httponly=True,
        samesite='Lax',
    )


def _clear_cookie(response, name, path):
    response.set_cookie(
        name,
        '',
        max_age=0,
        path=path,
        secure=not settings.DEBUG,
        httponly=True,
        samesite='Lax',
    )


def set_auth_cookies(response, access, refresh):
    access_seconds = int(settings.SIMPLE_JWT['ACCESS_TOKEN_LIFETIME'].total_seconds())
    refresh_seconds = int(settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'].total_seconds())
    _set_cookie(response, settings.ACCESS_COOKIE_NAME, access, access_seconds, settings.ACCESS_COOKIE_PATH)
    _set_cookie(response, settings.REFRESH_COOKIE_NAME, refresh, refresh_seconds, settings.REFRESH_COOKIE_PATH)


def clear_auth_cookies(response):
    _clear_cookie(response, settings.ACCESS_COOKIE_NAME, settings.ACCESS_COOKIE_PATH)
    _clear_cookie(response, settings.REFRESH_COOKIE_NAME, settings.REFRESH_COOKIE_PATH)


class CookieLoginView(TokenObtainPairView):
    """Sign in and store both tokens in httpOnly cookies. The body does not contain them."""

    throttle_classes = [LoginRateThrottle]

    def post(self, request, *args, **kwargs):
        enforce_csrf(request)
        data = request.data if hasattr(request.data, 'get') else {}
        try:
            verify_turnstile(data.get('turnstile_token'), client_ip(request))
        except TurnstileError as exc:
            return Response({'detail': str(exc)}, status=400)
        response = super().post(request, *args, **kwargs)
        if response.status_code == 200:
            access = response.data.pop('access')
            refresh = response.data.pop('refresh')
            response.data = {'detail': 'Signed in.'}
            set_auth_cookies(response, access, refresh)
        return response


class CookieRefreshView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [RefreshRateThrottle]

    def post(self, request):
        enforce_csrf(request)
        raw = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        if not raw:
            return Response({'detail': 'Session expired.'}, status=401)
        serializer = TokenRefreshSerializer(data={'refresh': raw})
        try:
            serializer.is_valid(raise_exception=True)
        except (InvalidToken, TokenError, ValidationError):
            response = Response({'detail': 'Session expired.'}, status=401)
            clear_auth_cookies(response)
            return response
        access = serializer.validated_data['access']
        refresh = serializer.validated_data.get('refresh', raw)
        response = Response({'detail': 'Refreshed.'})
        set_auth_cookies(response, access, refresh)
        return response


class CookieLogoutView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        enforce_csrf(request)
        raw = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        if raw:
            try:
                from rest_framework_simplejwt.tokens import RefreshToken
                RefreshToken(raw).blacklist()
            except (InvalidToken, TokenError):
                pass
        response = Response(status=204)
        clear_auth_cookies(response)
        return response


@method_decorator(ensure_csrf_cookie, name='dispatch')
class CsrfView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({'detail': 'ok'})


class TurnstileConfigView(APIView):
    """The site key is public. The secret stays on the server."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({'site_key': settings.TURNSTILE_SITE_KEY})


class SessionView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({'username': request.user.get_username()})


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        errors = {}
        if not self.context['request'].user.check_password(attrs['current_password']):
            errors['current_password'] = 'Current password is incorrect.'
        if attrs['new_password'] != attrs['confirm_password']:
            errors['confirm_password'] = 'Enter the same password in both fields.'
        elif attrs['new_password'] == attrs['current_password']:
            errors['new_password'] = 'Choose a different password than your current one.'
        else:
            try:
                validate_password(attrs['new_password'], self.context['request'].user)
            except DjangoValidationError as exc:
                errors['new_password'] = list(exc.messages)
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class ChangePasswordView(APIView):
    """Replace the signed-in user's password and end their other sessions."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [PasswordChangeRateThrottle]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data['new_password'])
        user.save(update_fields=['password'])
        for outstanding in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=outstanding)
        refresh = RefreshToken.for_user(user)
        response = Response({'detail': 'Password changed.'})
        set_auth_cookies(response, str(refresh.access_token), str(refresh))
        return response
