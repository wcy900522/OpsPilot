"""Authentication security state: brute-force lockout and token revocation.

Two concerns that a stateless JWT cannot cover on its own:

**Brute force** — failed logins are counted per username *and* per client IP in an
expiring failure window. At ``settings.login_max_failures`` progressive backoff
starts at 1s and grows to 30s. Counting both
dimensions stops single-account password spraying and single-host credential
stuffing across many accounts.

**Revocation** — a signed token is valid until it expires, which makes "log out",
"reset that user's password" and "disable that account" ineffective on their own.
Two markers fix that:

* a per-token denylist keyed by ``jti`` (used by ``/auth/logout``), and
* a per-user *epoch* — a timestamp before which every token is refused (used
  when a password changes, a role changes, or an account is disabled). This is
  the ``token_version`` semantics without a schema migration.

All state lives in Redis with TTLs, so nothing needs cleaning up. When Redis is
unreachable, protected environments refuse authentication. Fail-open is only an
explicit development/test opt-in and is disabled by default.
"""
from __future__ import annotations

import logging
import math
import time
from typing import Any

from app.core.config import _SECURITY_EXEMPT_ENVS, settings
from app.core.exceptions import AuthError
from app.core.redis_client import get_redis

logger = logging.getLogger(__name__)
security_alert_logger = logging.getLogger("security.alert")

_FAIL_KEY = "auth:loginfail:{scope}:{principal}"
_LOCK_KEY = "auth:lockout:{scope}:{principal}"
_REVOKED_KEY = "auth:revoked:{jti}"
_EPOCH_KEY = "auth:epoch:{user_id}"

# Epoch markers only need to outlive the longest token that could still carry an
# older ``iat``. One day of slack above the configured lifetime is plenty.
_EPOCH_TTL_SECONDS = 86400

# Increment and arm the delay atomically; concurrent failures cannot shorten it.
_LOGIN_FAILURE_SCRIPT = """
local failures = redis.call('INCR', KEYS[1])
redis.call('EXPIRE', KEYS[1], ARGV[1])
local delays = {1, 2, 5, 10, 30}
local step = failures - tonumber(ARGV[2]) + 1
if step > 0 then
    local delay = math.min(delays[math.min(step, #delays)], tonumber(ARGV[3]))
    if redis.call('TTL', KEYS[2]) < delay then
        redis.call('SET', KEYS[2], '1', 'EX', delay)
    end
end
return failures
"""


def _degraded(action: str) -> None:
    """Handle Redis being unavailable for ``action`` per the fail-open policy."""
    if settings.auth_security_fail_open and settings.app_env.lower() in _SECURITY_EXEMPT_ENVS:
        logger.warning(
            "Redis unavailable: %s skipped (auth_security_fail_open=true)", action
        )
        return
    raise AuthError("认证服务暂时不可用，请稍后重试")


# --------------------------------------------------------------------------- #
# Brute-force lockout
# --------------------------------------------------------------------------- #
def _principals(username: str, client_ip: str | None) -> list[tuple[str, str]]:
    """The (scope, principal) pairs a login attempt is counted against."""
    pairs = [("user", (username or "").strip().lower())]
    if client_ip:
        pairs.append(("ip", client_ip))
    return [(scope, principal) for scope, principal in pairs if principal]


def assert_login_allowed(username: str, client_ip: str | None = None) -> None:
    """Raise :class:`AuthError` when this username or IP is currently locked out."""
    client = get_redis()
    if client is None:
        _degraded("login lockout check")
        return

    try:
        for scope, principal in _principals(username, client_ip):
            ttl = client.ttl(_LOCK_KEY.format(scope=scope, principal=principal))
            if ttl is not None and ttl > 0:
                raise AuthError(
                    f"登录失败次数过多，请在 {ttl} 秒后重试"
                )
    except AuthError:
        raise
    except Exception:  # noqa: BLE001 - a Redis hiccup must not block login
        logger.warning("login lockout check failed", exc_info=True)
        _degraded("login lockout check")


def register_login_failure(username: str, client_ip: str | None = None) -> None:
    """Count a failed login and arm the lockout once the threshold is crossed."""
    client = get_redis()
    if client is None:
        _degraded("login failure counter")
        return

    try:
        for scope, principal in _principals(username, client_ip):
            fail_key = _FAIL_KEY.format(scope=scope, principal=principal)
            failures = client.eval(
                _LOGIN_FAILURE_SCRIPT, 2, fail_key,
                _LOCK_KEY.format(scope=scope, principal=principal),
                settings.login_failure_window_seconds, settings.login_max_failures,
                settings.login_lockout_seconds,
            )
            if int(failures) == settings.login_max_failures:
                # Emit one scrapeable alert event per principal/scope at the
                # threshold crossing. Never put the username or IP in the
                # event: the counter remains actionable by scope while avoiding
                # a sensitive identifier in broadly collected application logs.
                security_alert_logger.warning(
                    "security_alert=login_bruteforce_threshold scope=%s failures=%s window_seconds=%s",
                    scope,
                    failures,
                    settings.login_failure_window_seconds,
                )
    except Exception:  # noqa: BLE001 - never turn a Redis error into a 500 on login
        logger.warning("register_login_failure failed", exc_info=True)
        _degraded("login failure counter")


def clear_login_failures(username: str, client_ip: str | None = None) -> None:
    """Reset the account streak, never the shared IP attack counter."""
    client = get_redis()
    if client is None:
        _degraded("login counter reset")
        return
    try:
        keys = [
            _FAIL_KEY.format(scope=scope, principal=principal)
            for scope, principal in _principals(username, None)
        ]
        if keys:
            client.delete(*keys)
    except Exception:  # noqa: BLE001
        logger.warning("clear_login_failures failed", exc_info=True)
        _degraded("login counter reset")


def consume_admin_factor(user_id: int, interval: int) -> None:
    """Use each accepted TOTP interval at most once across workers."""
    client = get_redis()
    if client is None:
        raise AuthError("认证服务暂时不可用，请稍后重试")
    try:
        claimed = client.set(f"auth:admin-factor:{user_id}:{interval}", "1", nx=True, ex=90)
    except Exception:
        raise AuthError("认证服务暂时不可用，请稍后重试") from None
    if not claimed:
        raise AuthError("验证码已使用，请等待下一组验证码")


# --------------------------------------------------------------------------- #
# Token revocation
# --------------------------------------------------------------------------- #
def revoke_token(payload: dict[str, Any]) -> bool:
    """Deny-list a single token by its ``jti`` until it would have expired.

    Returns ``True`` when the marker was written. A token minted before this
    feature existed has no ``jti``; there is nothing to deny-list, so the caller
    should fall back to :func:`revoke_user_tokens`.
    """
    jti = payload.get("jti")
    exp = payload.get("exp")
    if not jti:
        return False

    client = get_redis()
    if client is None:
        _degraded("token revocation")
        return False

    ttl = math.ceil(exp - time.time()) if exp else min(60, settings.jwt_access_token_expire_minutes) * 60
    if ttl <= 0:
        return True  # already expired: nothing to remember
    try:
        client.setex(_REVOKED_KEY.format(jti=jti), ttl, "1")
        return True
    except Exception:  # noqa: BLE001
        logger.warning("revoke_token failed", exc_info=True)
        _degraded("token revocation")
        return False


def consume_token(payload: dict[str, Any]) -> None:
    """Atomically consume an access token for the compatibility refresh route."""
    client = get_redis()
    if client is None:
        # Refresh must never mint a replacement without retiring its predecessor.
        raise AuthError("认证服务暂时不可用，请稍后重试")
    ttl = math.ceil(payload["exp"] - time.time())
    if ttl <= 0 or not payload.get("jti"):
        raise AuthError("登录凭据已失效，请重新登录")
    try:
        claimed = client.set(_REVOKED_KEY.format(jti=payload["jti"]), "1", nx=True, ex=ttl)
    except Exception as exc:
        logger.warning("token rotation failed", exc_info=True)
        raise AuthError("认证服务暂时不可用，请稍后重试") from exc
    if not claimed:
        raise AuthError("登录凭据已失效，请重新登录")


def revoke_user_tokens(user_id: int) -> bool:
    """Invalidate every token issued to ``user_id`` before now.

    Call this whenever the user's security context changes: password reset, role
    change, or deactivation.
    """
    client = get_redis()
    if client is None:
        _degraded("user token invalidation")
        return False
    try:
        client.setex(
            _EPOCH_KEY.format(user_id=int(user_id)),
            _EPOCH_TTL_SECONDS,
            str(int(time.time())),
        )
        logger.info("revoked all tokens issued before now for user_id=%s", user_id)
        return True
    except Exception:  # noqa: BLE001
        logger.warning("revoke_user_tokens failed", exc_info=True)
        _degraded("user token invalidation")
        return False


def assert_token_active(payload: dict[str, Any]) -> None:
    """Raise :class:`AuthError` if the token was revoked individually or by epoch."""
    client = get_redis()
    if client is None:
        _degraded("token revocation check")
        return

    jti = payload.get("jti")
    subject = payload.get("sub")
    issued_at = payload.get("iat")

    try:
        if jti and client.exists(_REVOKED_KEY.format(jti=jti)):
            raise AuthError("登录凭据已失效，请重新登录")
        if subject is not None and issued_at is not None:
            epoch = client.get(_EPOCH_KEY.format(user_id=int(subject)))
            # ``<=`` not ``<``: JWT ``iat`` has one-second granularity, so a
            # token minted in the same second as the revocation would otherwise
            # survive for its full lifetime. The cost of the stricter comparison
            # is that a login landing in that same second is rejected once and
            # succeeds on retry — a far better trade than a leaked token
            # outliving the password change that was meant to kill it.
            if epoch is not None and int(issued_at) <= int(epoch):
                raise AuthError("账号安全信息已变更，请重新登录")
    except AuthError:
        raise
    except (TypeError, ValueError):
        # Malformed claims are an authentication failure, not a Redis problem.
        raise AuthError("无效的认证凭据")
    except Exception:  # noqa: BLE001
        logger.warning("assert_token_active failed", exc_info=True)
        _degraded("token revocation check")
