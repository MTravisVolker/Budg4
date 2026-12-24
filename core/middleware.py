from contextvars import ContextVar

_current_request = ContextVar('current_request', default=None)


def get_current_user():
    """Return the user attached to the active request.

    Read it when the log line is written. JWT authentication runs inside the
    view, after middleware has started, so a snapshot taken on the way in
    would still be anonymous.
    """
    request = _current_request.get()
    if request is None:
        return None
    return getattr(request, 'user', None)


class CurrentUserMiddleware:
    """Remember the request in a context variable for audit logging.

    Context variables follow the request on both sync workers and async views.
    A thread-local would attribute a log line to the wrong person under ASGI.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = _current_request.set(request)
        try:
            return self.get_response(request)
        finally:
            _current_request.reset(token)


class SecurityHeadersMiddleware:
    """Add response headers Django does not set on its own."""

    API_POLICY = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    ADMIN_POLICY = (
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; font-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    PAGE_POLICY = (
        "default-src 'self'; "
        "script-src 'self' https://cdn.jsdelivr.net https://challenges.cloudflare.com 'unsafe-eval'; "
        "style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; "
        "img-src 'self' data:; "
        "font-src 'self' https://cdn.jsdelivr.net; "
        "connect-src 'self' https://challenges.cloudflare.com; "
        "frame-src https://challenges.cloudflare.com; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith('/api/'):
            policy = self.API_POLICY
        elif request.path.startswith('/admin/'):
            policy = self.ADMIN_POLICY
        else:
            policy = self.PAGE_POLICY
        response.headers.setdefault('Content-Security-Policy', policy)
        response.headers.setdefault('Referrer-Policy', 'same-origin')
        response.headers.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')
        return response
