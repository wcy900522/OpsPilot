"""WebSocket endpoints for real-time updates."""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.core.ws_manager import manager, create_event, EventType
from app.core.ws_auth import authenticate_websocket_message
import logging

logger = logging.getLogger(__name__)

ws_router = APIRouter(prefix="/ws", tags=["实时推送"])


@ws_router.websocket("/releases/{release_id}")
async def websocket_release_logs(
    websocket: WebSocket,
    release_id: int,
):
    """WebSocket endpoint for real-time release logs."""
    await websocket.accept()
    user = await authenticate_websocket_message(websocket)
    if user is None:
        await websocket.close(code=1008, reason="Unauthorized")
        return
    channel = f"release_{release_id}"
    user_id = user.id

    try:
        await manager.connect(websocket, channel, user_id, accepted=True)

        # Send initial connection message
        await websocket.send_json({
            "type": "connection",
            "status": "connected",
            "channel": channel,
        })

        while True:
            data = await websocket.receive_json()
            # Echo or process incoming messages if needed
            if data.get("type") == "ping":
                await websocket.send_json({"type": "pong"})

    except WebSocketDisconnect:
        manager.disconnect(websocket, channel, user_id)
        logger.info(f"Client disconnected from {channel}")
    except Exception as e:
        logger.error(f"WebSocket error on {channel}: {e}")
        manager.disconnect(websocket, channel, user_id)


@ws_router.websocket("/deployments/{deployment_id}")
async def websocket_deployment_logs(
    websocket: WebSocket,
    deployment_id: int,
):
    """WebSocket endpoint for real-time deployment logs."""
    await websocket.accept()
    user = await authenticate_websocket_message(websocket)
    if user is None:
        await websocket.close(code=1008, reason="Unauthorized")
        return
    channel = f"deployment_{deployment_id}"
    user_id = user.id

    try:
        await manager.connect(websocket, channel, user_id, accepted=True)

        await websocket.send_json({
            "type": "connection",
            "status": "connected",
            "channel": channel,
        })

        while True:
            data = await websocket.receive_json()
            if data.get("type") == "ping":
                await websocket.send_json({"type": "pong"})

    except WebSocketDisconnect:
        manager.disconnect(websocket, channel, user_id)
        logger.info(f"Client disconnected from {channel}")
    except Exception as e:
        logger.error(f"WebSocket error on {channel}: {e}")
        manager.disconnect(websocket, channel, user_id)


@ws_router.websocket("/events/{user_id}")
async def websocket_user_events(
    websocket: WebSocket,
    user_id: int,
):
    """WebSocket endpoint for user-specific events."""
    await websocket.accept()
    user = await authenticate_websocket_message(websocket)
    if user is None:
        await websocket.close(code=1008, reason="Unauthorized")
        return
    if user.id != user_id and user.role != "admin":
        await websocket.close(code=1008, reason="Forbidden")
        return
    channel = f"user_events_{user_id}"

    try:
        await manager.connect(websocket, channel, user_id, accepted=True)

        await websocket.send_json({
            "type": "connection",
            "status": "connected",
            "channel": channel,
        })

        while True:
            data = await websocket.receive_json()
            if data.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
            elif data.get("type") == "subscribe":
                # Allow client to subscribe to specific channels
                sub_channel = data.get("channel")
                if sub_channel:
                    if sub_channel not in manager.active_connections:
                        manager.active_connections[sub_channel] = []
                    manager.active_connections[sub_channel].append(websocket)
                    if f"user_{user_id}" not in manager.user_subscriptions:
                        manager.user_subscriptions[f"user_{user_id}"] = set()
                    manager.user_subscriptions[f"user_{user_id}"].add(sub_channel)

    except WebSocketDisconnect:
        manager.disconnect(websocket, channel, user_id)
        logger.info(f"Client {user_id} disconnected")
    except Exception as e:
        logger.error(f"WebSocket error for user {user_id}: {e}")
        manager.disconnect(websocket, channel, user_id)
