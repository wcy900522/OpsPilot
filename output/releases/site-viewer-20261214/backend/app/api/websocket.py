"""WebSocket endpoints for real-time updates."""
import asyncio
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, PositiveInt, ValidationError

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.core.ws_manager import manager
from app.core.ws_auth import authenticate_websocket_message
from app.database.session import SessionLocal
from app.models.user import User
from app.services.rbac_service import RBACService
from app.services.kubernetes_access_service import KubernetesAccessService
from app.services import auth_security_service
from app.core.exceptions import AuthError
from app.models.application import Application
from app.models.release_process import ReleaseProcess
from app.models.k8s import K8sDeployment
import logging

logger = logging.getLogger(__name__)

ws_router = APIRouter(prefix="/ws", tags=["实时推送"])


# Channel name → the RBAC permission required to receive its broadcasts.
# Anything not matched here is refused: broadcast channels carry build output,
# deployment logs and per-user events, so an unknown channel must fail closed
# rather than be opened to every authenticated user.
_CHANNEL_PATTERN = re.compile(r"(release|deployment|user_events)_([1-9][0-9]*)")


class SubscriptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["subscribe"]
    resource_type: Literal["release", "deployment", "user_events"]
    resource_id: PositiveInt


def may_access_channel(user: User, channel: str) -> bool:
    """Whether ``user`` may receive broadcasts on ``channel``.

    Previously any authenticated user could subscribe to any channel string —
    including another user's private event channel — because ``subscribe`` took
    the client's channel name on trust.
    """
    if not isinstance(channel, str) or not user or not user.is_active:
        return False
    match = _CHANNEL_PATTERN.fullmatch(channel)
    if not match:
        return False
    kind, object_id = match.group(1), int(match.group(2))
    with SessionLocal() as db:
        current = db.get(User, user.id)
        if current is None or not current.is_active or current.must_change_password:
            return False
        if kind == "user_events":
            return db.get(User, object_id) is not None and (current.role == "admin" or current.id == object_id)
        if kind == "release":
            release = db.get(ReleaseProcess, object_id)
            if release is None or not RBACService.check_permission(db, current.id, "release", "read"):
                return False
            application = db.get(Application, release.application_id)
            return current.role == "admin" or current.id in {release.created_by, release.approved_by} or (
                application is not None and application.owner_id == current.id
            )
        deployment = db.get(K8sDeployment, object_id)
        if deployment is None or not RBACService.check_permission(db, current.id, "k8s", "read"):
            return False
        scope = KubernetesAccessService.scope_for_cluster(db, current, deployment.cluster_id)
        return scope["allowed"] and (scope["all_namespaces"] or deployment.namespace in scope["namespaces"])


async def _reject(websocket: WebSocket, reason: str) -> None:
    await websocket.close(code=1008, reason=reason)


async def _serve_channel(websocket: WebSocket, channel: str, *, subscriptions: bool = False) -> None:
    await websocket.accept()
    user = await authenticate_websocket_message(websocket)
    if user is None:
        await _reject(websocket, "Unauthorized")
        return

    def authorized(target: str) -> bool:
        payload = getattr(user, "_ws_token_payload", None)
        if payload is None:
            return False
        try:
            import time

            if payload["exp"] <= time.time():
                return False
            auth_security_service.assert_token_active(payload)
        except AuthError:
            return False
        return may_access_channel(user, target)

    if not authorized(channel):
        await _reject(websocket, "Forbidden")
        return
    try:
        await manager.connect(websocket, channel, user.id, accepted=True, authorize=authorized)
        await websocket.send_json({"type": "connection", "status": "connected", "channel": channel})
        while True:
            if not authorized(channel):
                await _reject(websocket, "Forbidden")
                return
            try:
                data = await asyncio.wait_for(websocket.receive_json(), timeout=30)
            except asyncio.TimeoutError:
                continue
            if not isinstance(data, dict):
                await _reject(websocket, "Invalid message")
                return
            if data.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
            elif data.get("type") == "subscribe" and subscriptions:
                try:
                    request = SubscriptionRequest.model_validate(data)
                except ValidationError:
                    await _reject(websocket, "Invalid subscription")
                    return
                target = f"{request.resource_type}_{request.resource_id}"
                if not authorized(target):
                    logger.warning("WebSocket subscription refused user_id=%s", user.id)
                    await _reject(websocket, "Forbidden")
                    return
                await manager.connect(websocket, target, user.id, accepted=True, authorize=authorized)
    except (WebSocketDisconnect, RuntimeError):
        pass
    except (ValueError, TypeError):
        await _reject(websocket, "Invalid message")
    finally:
        manager.disconnect(websocket, channel, user.id)


@ws_router.websocket("/releases/{release_id}")
async def websocket_release_logs(
    websocket: WebSocket,
    release_id: int,
):
    """WebSocket endpoint for real-time release logs."""
    await _serve_channel(websocket, f"release_{release_id}")


@ws_router.websocket("/deployments/{deployment_id}")
async def websocket_deployment_logs(
    websocket: WebSocket,
    deployment_id: int,
):
    """WebSocket endpoint for real-time deployment logs."""
    await _serve_channel(websocket, f"deployment_{deployment_id}")


@ws_router.websocket("/events/{user_id}")
async def websocket_user_events(
    websocket: WebSocket,
    user_id: int,
):
    """WebSocket endpoint for user-specific events."""
    await _serve_channel(websocket, f"user_events_{user_id}", subscriptions=True)
