from django.contrib.auth import logout


class ActiveUserRequiredMiddleware:
    """
    Immediately invalidate any existing authenticated session once a user is deactivated.
    Ensures deactivated customers or staff cannot continue using active sessions.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and not user.is_active:
            logout(request)
        return self.get_response(request)
