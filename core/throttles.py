from rest_framework.throttling import UserRateThrottle


class AiChatRateThrottle(UserRateThrottle):
    scope = 'ai'
