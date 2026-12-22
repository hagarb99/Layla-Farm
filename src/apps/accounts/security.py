import copy
import hashlib
import time

from django.conf import settings
from django.contrib.auth import login
from django.core.cache import cache

from apps.orders.cart import CART_SESSION_KEY


def get_client_ip(request):
    """
    Resolve client IP safely.
    Only honors X-Forwarded-For when AUTH_TRUST_X_FORWARDED_FOR is enabled and the direct
    peer (REMOTE_ADDR) matches AUTH_TRUSTED_PROXY_IPS (when configured), walking right-to-left
    to ignore spoofed leftmost client headers.
    """
    remote_addr = (request.META.get("REMOTE_ADDR") or "").strip()
    trust_xff = bool(getattr(settings, "AUTH_TRUST_X_FORWARDED_FOR", False))
    trusted_proxies = {ip.strip() for ip in getattr(settings, "AUTH_TRUSTED_PROXY_IPS", []) if ip.strip()}

    if trust_xff and (not trusted_proxies or remote_addr in trusted_proxies):
        xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if xff:
            parts = [part.strip() for part in xff.split(",") if part.strip()]
            for ip in reversed(parts):
                if ip not in trusted_proxies:
                    return ip
            if parts:
                return parts[0]

    return remote_addr or "unknown"


def _rate_limit_keys(scope, client_ip, identifier):
    norm_id = (identifier or "").strip().lower()
    digest = hashlib.sha256(f"{scope}:{client_ip}:{norm_id}".encode("utf-8")).hexdigest()
    return f"lf:rl:count:{digest}", f"lf:rl:lock:{digest}"


def _is_scope_locked(scope, client_ip, identifier):
    _, lock_key = _rate_limit_keys(scope, client_ip, identifier)
    lock_until = cache.get(lock_key)
    if not lock_until:
        return False, 0
    return True, max(1, int(lock_until - time.time()))


def _increment_scope_counter(scope, client_ip, identifier, *, window):
    count_key, lock_key = _rate_limit_keys(scope, client_ip, identifier)
    cache.add(count_key, 0, timeout=window)
    try:
        attempts = cache.incr(count_key)
    except ValueError:
        cache.set(count_key, 1, timeout=window)
        attempts = 1
    return attempts, count_key, lock_key


def is_login_rate_limited(request, *, scope, identifier):
    """Return (is_locked, retry_after_seconds) for (client_ip + normalized identifier)."""
    return _is_scope_locked(scope, get_client_ip(request), identifier)


def record_failed_login(request, *, scope, identifier):
    """
    Record a failed login attempt keyed on (client_ip + normalized identifier).
    Locks the pair once AUTH_RATE_LIMIT_MAX_ATTEMPTS is reached.
    """
    max_attempts = int(getattr(settings, "AUTH_RATE_LIMIT_MAX_ATTEMPTS", 5))
    window = int(getattr(settings, "AUTH_RATE_LIMIT_WINDOW_SECONDS", 900))
    client_ip = get_client_ip(request)
    attempts, _, lock_key = _increment_scope_counter(scope, client_ip, identifier, window=window)

    locked = attempts >= max_attempts
    if locked:
        cache.set(lock_key, time.time() + window, timeout=window)
    return attempts, locked


def consume_action_rate_limit(
    request,
    *,
    scope,
    identifier="",
    max_attempts=None,
    window=None,
):
    """
    Enforce a per-(IP + optional identifier) request budget for public auth actions
    such as registration and password reset. Allows up to `max_attempts` requests in `window`,
    then locks further attempts until the window expires. Returns (is_throttled, retry_after).
    """
    limit = int(max_attempts or getattr(settings, "AUTH_RATE_LIMIT_MAX_ATTEMPTS", 5))
    win = int(window or getattr(settings, "AUTH_RATE_LIMIT_WINDOW_SECONDS", 900))
    client_ip = get_client_ip(request)

    locked, retry_after = _is_scope_locked(scope, client_ip, identifier)
    if locked:
        return True, retry_after

    attempts, _, lock_key = _increment_scope_counter(scope, client_ip, identifier, window=win)
    if attempts > limit:
        cache.set(lock_key, time.time() + win, timeout=win)
        return True, win
    return False, 0


def clear_login_failures(request, *, scope, identifier):
    """Clear rate-limit counters for (client_ip + normalized identifier) after login success."""
    client_ip = get_client_ip(request)
    count_key, lock_key = _rate_limit_keys(scope, client_ip, identifier)
    cache.delete_many([count_key, lock_key])


def login_preserving_cart(request, user):
    """
    Log in `user` while ensuring any session cart survives both anonymous session rotation
    and session flush when another user was previously authenticated in the same browser.
    """
    saved_cart = copy.deepcopy(request.session.get(CART_SESSION_KEY))
    login(request, user)
    if isinstance(saved_cart, dict) and saved_cart:
        request.session[CART_SESSION_KEY] = saved_cart
        request.session.modified = True
