from django.conf import settings
from django.middleware.csrf import CsrfViewMiddleware
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError


class _CsrfEnforcer(CsrfViewMiddleware):
    def _reject(self, request, reason):
        raise PermissionDenied('CSRF verification failed.')


def enforce_csrf(request):
    """Reject cookie-authenticated writes that do not carry the CSRF token.

    DRF marks API views as CSRF-exempt, so the session cookie needs its own check.
    Django's test client sets ``_dont_enforce_csrf_checks`` unless a test opts in.
    """
    enforcer = _CsrfEnforcer(lambda req: None)
    enforcer.process_request(request)
    enforcer.process_view(request, lambda req: None, (), {})


class JWTCookieAuthentication(JWTAuthentication):
    """Accept an Authorization header or the httpOnly access cookie.

    A bearer header is not sent by the browser on its own, so it does not need
    a CSRF token. The cookie is sent automatically, so unsafe requests must
    present the CSRF token as well.
    """

    def authenticate(self, request):
        header = self.get_header(request)
        if header is not None:
            return super().authenticate(request)

        raw = request.COOKIES.get(settings.ACCESS_COOKIE_NAME)
        if not raw:
            return None
        enforce_csrf(request)
        try:
            validated = self.get_validated_token(raw)
        except (InvalidToken, TokenError):
            return None
        return self.get_user(validated), validated
