"""Authentication helpers for WebSocket endpoints."""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable, Coroutine
from typing import Any

import jwt
from fastapi import WebSocket
from sqlalchemy.orm import Session

from app.core.admin_access import require_admin_session
from app.core.config import settings
from app.core.exceptions import AuthError
from app.core.security import decode_access_token
from app.database.session import SessionLocal
from app.models.user import User


SESSION_AUTH_CHECK_SECONDS = 5.0


async def run_sync_off_loop(callback, *args, **kwargs):
    """Run blocking socket work and drain it before cancellation cleanup.

    Cancelling ``asyncio.to_thread`` only cancels the awaiter; the database
    operation keeps running. A socket must not tear down its audit/session
    state while that blocking operation is still using it.
    """
    work = asyncio.create_task(asyncio.to_thread(callback, *args, **kwargs))
    try:
        return await asyncio.shield(work)
    except asyncio.CancelledError:
        try:
            await asyncio.shield(work)
        except Exception:
            # Cancellation is the outcome; a late auth error cannot turn it
            # into a successful continuation or expose security details.
            pass
        raise


class WebSocketSessionGuard:
    """Revalidate live shells using fresh account, token and object grants."""

    def __init__(self, user: User, authorize: Callable[[Session, User], bool]):
        self.user_id = user.id
        self.payload = getattr(user, "_ws_token_payload", None)
        self.client_address = getattr(user, "_ws_client_ip", None)
        self.authorize = authorize
        self.last_checked = float("-inf")
        self._check_lock = asyncio.Lock()

    def check(self, *, force: bool = False) -> None:
        if not force and time.monotonic() - self.last_checked < SESSION_AUTH_CHECK_SECONDS:
            return
        try:
            from app.services import auth_security_service

            if not self.payload or float(self.payload["exp"]) <= time.time():
                raise AuthError("Session authorization expired")
            auth_security_service.assert_token_active(self.payload)
            # Never reuse a long-lived ORM identity map for authorization.
            with SessionLocal() as db:
                user = db.get(User, self.user_id)
                if user is None or not user.is_active or getattr(user, "must_change_password", False) or not self.authorize(db, user):
                    raise AuthError("Session authorization revoked")
                require_admin_session(user.id, user.role, self.payload, self.client_address)
        except AuthError:
            raise
        except Exception as exc:
            # A database/security-state outage must stop an existing shell too.
            raise AuthError("Session authorization unavailable") from exc
        self.last_checked = time.monotonic()

    async def check_async(self, *, force: bool = False) -> None:
        """Keep Redis and synchronous SQLAlchemy authorization off the event loop."""
        # The input, output and monitor pumps can all recheck at once. Keep
        # each session's authorization queries serialized, including under
        # cancellation, so no two workers race on the same security state.
        async with self._check_lock:
            await run_sync_off_loop(self.check, force=force)

    async def monitor(self) -> None:
        while True:
            await self.check_async(force=True)
            await asyncio.sleep(SESSION_AUTH_CHECK_SECONDS)


async def run_websocket_session(*operations: Coroutine[Any, Any, None]) -> None:
    """Stop all pumps when one exits, including on handler cancellation."""
    tasks = [asyncio.create_task(operation) for operation in operations]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def authenticate_websocket_token(token: str | None, *, client_address: str | None = None) -> User | None:
    """Return the active user for a bearer token passed during WS handshake."""
    if not isinstance(token, str) or not token:
        return None
    token = token.removeprefix("Bearer ").strip()
    if not token:
        return None
    try:
        payload = decode_access_token(token)
        # Terminals are the highest-privilege surface on the platform, so the
        # same revocation checks the HTTP API runs must apply here: a token that
        # was logged out, or predates a password/role change, must not open a
        # shell. Imported lazily to keep this module free of service-layer
        # imports at collection time.
        from app.services import auth_security_service

        auth_security_service.assert_token_active(payload)
        subject = payload.get("sub")
        if subject is None:
            return None
        user_id = int(subject)
    except (jwt.PyJWTError, AuthError, TypeError, ValueError):
        return None

    with SessionLocal() as db:
        user = db.get(User, user_id)
        if user is None or not user.is_active or getattr(user, "must_change_password", False):
            return None
        try:
            require_admin_session(user.id, user.role, payload, client_address)
        except AuthError:
            return None
        db.expunge(user)
        user._ws_token_payload = payload
        user._ws_client_ip = client_address
        return user


async def authenticate_websocket_message(
    websocket: WebSocket,
    *,
    timeout_seconds: int = 10,
) -> User | None:
    """Authenticate a WebSocket via its first JSON message.

    Browser WebSocket clients cannot set an Authorization header. Passing JWTs
    in the URL leaks them to access logs, so authenticated sockets must send
    ``{"type": "auth", "token": "..."}`` immediately after the handshake.
    """
    try:
        raw_message = await asyncio.wait_for(
            websocket.receive_text(),
            timeout=timeout_seconds,
        )
        message = json.loads(raw_message)
    except (asyncio.TimeoutError, json.JSONDecodeError, RuntimeError):
        return None

    if not isinstance(message, dict) or message.get("type") != "auth":
        return None
    if settings.admin_access_cidrs:
        from app.api.deps import client_ip

        return await run_sync_off_loop(authenticate_websocket_token, message.get("token"), client_address=client_ip(websocket))
    return await run_sync_off_loop(authenticate_websocket_token, message.get("token"))
