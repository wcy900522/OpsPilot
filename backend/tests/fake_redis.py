"""Minimal in-memory Redis stand-in for auth-security tests.

Implements only the handful of commands ``auth_security_service`` uses, plus a
controllable clock so TTL expiry can be exercised without sleeping.
"""
from __future__ import annotations

from typing import Any


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.expiry: dict[str, float] = {}
        self.now: float = 1_000_000.0

    # -- test helpers ----------------------------------------------------- #
    def advance(self, seconds: float) -> None:
        self.now += seconds

    def _expire_due(self) -> None:
        for key, deadline in list(self.expiry.items()):
            if deadline <= self.now:
                self.store.pop(key, None)
                self.expiry.pop(key, None)

    # -- redis surface ---------------------------------------------------- #
    def ping(self) -> bool:
        return True

    def close(self) -> None:
        return None

    def get(self, key: str) -> str | None:
        self._expire_due()
        return self.store.get(key)

    def set(self, key: str, value: Any, *, nx: bool = False, ex: int | None = None) -> bool:
        self._expire_due()
        if nx and key in self.store:
            return False
        self.store[key] = str(value)
        if ex is not None:
            self.expiry[key] = self.now + ex
        else:
            self.expiry.pop(key, None)
        return True

    def eval(self, script: str, numkeys: int, *args: Any) -> int:
        from app.services.auth_security_service import _LOGIN_FAILURE_SCRIPT

        assert script == _LOGIN_FAILURE_SCRIPT and numkeys == 2
        fail_key, lock_key, window, threshold, cap = args
        failures = self.incr(fail_key)
        self.expire(fail_key, window)
        step = failures - threshold
        if step >= 0:
            delay = min((1, 2, 5, 10, 30)[min(step, 4)], cap)
            if self.ttl(lock_key) < delay:
                self.setex(lock_key, delay, "1")
        return failures

    def setex(self, key: str, ttl: int, value: Any) -> bool:
        self.store[key] = str(value)
        self.expiry[key] = self.now + int(ttl)
        return True

    def exists(self, key: str) -> int:
        self._expire_due()
        return 1 if key in self.store else 0

    def delete(self, *keys: str) -> int:
        removed = 0
        for key in keys:
            if self.store.pop(key, None) is not None:
                removed += 1
            self.expiry.pop(key, None)
        return removed

    def incr(self, key: str) -> int:
        self._expire_due()
        value = int(self.store.get(key, "0")) + 1
        self.store[key] = str(value)
        return value

    def expire(self, key: str, ttl: int) -> bool:
        if key not in self.store:
            return False
        self.expiry[key] = self.now + int(ttl)
        return True

    def ttl(self, key: str) -> int:
        """Seconds left, ``-2`` when missing and ``-1`` when persistent."""
        self._expire_due()
        if key not in self.store:
            return -2
        if key not in self.expiry:
            return -1
        return max(0, int(self.expiry[key] - self.now))

    def pipeline(self) -> "FakePipeline":
        return FakePipeline(self)


class FakePipeline:
    def __init__(self, client: FakeRedis) -> None:
        self._client = client
        self._queued: list[tuple[str, tuple[Any, ...]]] = []

    def incr(self, key: str) -> "FakePipeline":
        self._queued.append(("incr", (key,)))
        return self

    def expire(self, key: str, ttl: int) -> "FakePipeline":
        self._queued.append(("expire", (key, ttl)))
        return self

    def execute(self) -> list[Any]:
        return [getattr(self._client, name)(*args) for name, args in self._queued]
