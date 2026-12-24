"""Cloudflare Turnstile. The widget token is checked before a password is accepted."""

import json
import socket
import urllib.error
import urllib.parse
import urllib.request

from django.core.exceptions import ImproperlyConfigured

# Cloudflare's published test keys. They work on localhost and always issue the dummy token.
# https://developers.cloudflare.com/turnstile/troubleshooting/testing/
INTERACTIVE_SITE_KEY = '3x00000000000000000000FF'
PASS_SECRET = '1x0000000000000000000000000000000AA'
DUMMY_TOKEN = 'XXXX.DUMMY.TOKEN.XXXX'
TEST_KEYS = frozenset({
    '1x00000000000000000000AA',
    '2x00000000000000000000AB',
    '1x00000000000000000000BB',
    '2x00000000000000000000BB',
    INTERACTIVE_SITE_KEY,
    PASS_SECRET,
    '2x0000000000000000000000000000000AA',
    '3x0000000000000000000000000000000AA',
})
SITEVERIFY_URL = 'https://challenges.cloudflare.com/turnstile/v0/siteverify'


class TurnstileError(Exception):
    """The visitor still needs to pass the human check."""


def resolve_keys(debug, site, secret):
    """Return the site key and secret. Local development uses Cloudflare's test widget."""
    site = (site or '').strip()
    secret = (secret or '').strip()
    if not site and not secret:
        if debug:
            return INTERACTIVE_SITE_KEY, PASS_SECRET
        raise ImproperlyConfigured(
            'Set TURNSTILE_SITE_KEY and TURNSTILE_SECRET_KEY before running with DJANGO_DEBUG=false.'
        )
    if not site or not secret:
        raise ImproperlyConfigured('Set both TURNSTILE_SITE_KEY and TURNSTILE_SECRET_KEY.')
    if not debug and (site in TEST_KEYS or secret in TEST_KEYS):
        raise ImproperlyConfigured(
            'Turnstile test keys cannot be used when DJANGO_DEBUG=false.'
        )
    return site, secret


def client_ip(request):
    """Use the same proxy rule as the login rate limit."""
    from rest_framework.settings import api_settings

    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    remote_addr = request.META.get('REMOTE_ADDR')
    num_proxies = api_settings.NUM_PROXIES
    if num_proxies is not None:
        if num_proxies == 0 or forwarded is None:
            return remote_addr
        addresses = forwarded.split(',')
        return addresses[-min(num_proxies, len(addresses))].strip()
    return ''.join(forwarded.split()) if forwarded else remote_addr


def verify_turnstile(token, remote_ip=None):
    """Confirm a widget token with Cloudflare. Test keys are accepted only in local development."""
    from django.conf import settings

    if not isinstance(token, str):
        token = ''
    token = token.strip()
    secret = settings.TURNSTILE_SECRET_KEY
    if not token:
        raise TurnstileError('Confirm you are human before signing in.')
    if not secret or not settings.TURNSTILE_SITE_KEY:
        raise TurnstileError('Human check is not configured.')
    # Cloudflare's test secret only accepts the dummy token. Production refuses these keys at startup.
    if secret == PASS_SECRET:
        if token == DUMMY_TOKEN:
            return
        raise TurnstileError('Human check failed. Try it again.')

    payload = {'secret': secret, 'response': token}
    if remote_ip:
        payload['remoteip'] = remote_ip
    request = urllib.request.Request(
        SITEVERIFY_URL,
        data=urllib.parse.urlencode(payload).encode(),
        method='POST',
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            body = json.loads(response.read().decode())
    except (urllib.error.URLError, TimeoutError, socket.timeout, json.JSONDecodeError, ValueError):
        raise TurnstileError('Human check could not be reached. Try again.')
    if body.get('success') is not True:
        raise TurnstileError('Human check failed. Try it again.')
