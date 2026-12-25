"""
URL configuration for backend project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from pathlib import Path

from django.conf import settings
from django.contrib import admin
from django.http import FileResponse, Http404
from django.urls import path, include, re_path
from rest_framework.routers import DefaultRouter
from core.account_views import (
    AccountDeleteView, AccountEmailView, AccountExportView, AiConsentView,
    PasswordResetConfirmView, PasswordResetRequestView, SignupView, SiteConfigView,
)
from core.auth_views import (
    ChangePasswordView, CookieLoginView, CookieLogoutView, CookieRefreshView, CsrfView, SessionView,
    TurnstileConfigView,
)
from core.views import (
    StatusViewSet, RecurrenceViewSet, CategoryViewSet, BankAccountViewSet,
    BankAccountInstanceViewSet, BillViewSet, DueBillViewSet, AuditLogViewSet,
    MonthPlanView,
    AiChatView,
)

router = DefaultRouter()
router.register(r'statuses', StatusViewSet)
router.register(r'recurrences', RecurrenceViewSet)
router.register(r'categories', CategoryViewSet)
router.register(r'bankaccounts', BankAccountViewSet, basename='bankaccount')
router.register(r'bankaccountinstances', BankAccountInstanceViewSet, basename='bankaccountinstance')
router.register(r'bills', BillViewSet, basename='bill')
router.register(r'duebills', DueBillViewSet, basename='duebill')
router.register(r'auditlogs', AuditLogViewSet, basename='auditlog')

urlpatterns = [
    path('api/csrf/', CsrfView.as_view(), name='csrf'),
    path('api/turnstile/', TurnstileConfigView.as_view(), name='turnstile_config'),
    path('api/session/', SessionView.as_view(), name='session'),
    path('api/month-plan/', MonthPlanView.as_view(), name='month_plan'),
    path('api/ai/chat/', AiChatView.as_view(), name='ai_chat'),
    path('api/', include(router.urls)),
    path('api/token/', CookieLoginView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', CookieRefreshView.as_view(), name='token_refresh'),
    path('api/token/logout/', CookieLogoutView.as_view(), name='token_logout'),
    path('api/account/password/', ChangePasswordView.as_view(), name='change_password'),
    path('api/account/signup/', SignupView.as_view(), name='signup'),
    path('api/account/email/', AccountEmailView.as_view(), name='account_email'),
    path('api/account/export/', AccountExportView.as_view(), name='account_export'),
    path('api/account/delete/', AccountDeleteView.as_view(), name='account_delete'),
    path('api/account/ai-consent/', AiConsentView.as_view(), name='ai_consent'),
    path('api/account/password-reset/', PasswordResetRequestView.as_view(), name='password_reset'),
    path('api/account/password-reset/confirm/', PasswordResetConfirmView.as_view(), name='password_reset_confirm'),
    path('api/site/', SiteConfigView.as_view(), name='site_config'),
]

if settings.ADMIN_ENABLED:
    urlpatterns.insert(0, path('admin/', admin.site.urls))


def spa_index(request, resource=''):
    index = Path(settings.BASE_DIR) / 'frontend' / 'dist' / 'index.html'
    if not index.is_file():
        raise Http404('The app is not built.')
    return FileResponse(index.open('rb'), content_type='text/html')


if (Path(settings.BASE_DIR) / 'frontend' / 'dist' / 'index.html').is_file():
    urlpatterns.append(re_path(r'^(?!api/|admin/|static/).*$', spa_index))
