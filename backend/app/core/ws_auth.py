"""Authentication helpers for WebSocket endpoints."""
from __future__ import annotations

import asyncio
import json

import jwt
from fastapi import WebSocket

from app.core.security import decode_access_token
from app.database.session import SessionLocal
from app.models.user import User


def authenticate_websocket_token(token: str | None) -> User | None:
    """Return the active user for a bearer token passed during WS handshake."""
    if not token:
        return None
    token = token.removeprefix("Bearer ").strip()
    if not token:
        return None
    try:
        payload = decode_access_token(token)
        subject = payload.get("sub")
        if subject is None:
            return None
        user_id = int(subject)
    except (jwt.PyJWTError, TypeError, ValueError):
        return None

    with SessionLocal() as db:
        user = db.get(User, user_id)
        if user is None or not user.is_active:
            return None
        db.expunge(user)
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
    return authenticate_websocket_token(message.get("token"))
