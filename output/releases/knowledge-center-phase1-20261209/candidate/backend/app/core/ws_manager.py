"""WebSocket connection manager for real-time events."""
import json
from typing import List, Dict, Set
from fastapi import WebSocket, WebSocketDisconnect
import logging

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manage WebSocket connections for real-time updates."""

    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}
        self.user_subscriptions: Dict[str, Set[str]] = {}
        self.connection_users = {}
        self.connection_authorizers = {}

    async def connect(self, websocket: WebSocket, channel: str, user_id: int, *, accepted: bool = False, authorize=None):
        """Connect a user to a channel."""
        if not accepted:
            await websocket.accept()
        if channel not in self.active_connections:
            self.active_connections[channel] = []
        if websocket not in self.active_connections[channel]:
            self.active_connections[channel].append(websocket)
        self.connection_users[websocket] = user_id
        if authorize is not None:
            self.connection_authorizers[websocket] = authorize

        user_key = f"user_{user_id}"
        if user_key not in self.user_subscriptions:
            self.user_subscriptions[user_key] = set()
        self.user_subscriptions[user_key].add(channel)

        logger.info(f"User {user_id} connected to channel {channel}")

    def disconnect(self, websocket: WebSocket, channel: str, user_id: int):
        """Disconnect a user from a channel."""
        user_id = self.connection_users.pop(websocket, user_id)
        self.connection_authorizers.pop(websocket, None)
        for name, connections in list(self.active_connections.items()):
            if websocket in connections:
                connections.remove(websocket)
            if not connections:
                del self.active_connections[name]

        user_key = f"user_{user_id}"
        if user_key in self.user_subscriptions:
            self.user_subscriptions[user_key] = {
                name for name, connections in self.active_connections.items()
                if any(self.connection_users.get(connection) == user_id for connection in connections)
            }
            if not self.user_subscriptions[user_key]:
                del self.user_subscriptions[user_key]

        logger.info(f"User {user_id} disconnected from channel {channel}")

    async def broadcast_to_channel(self, channel: str, message: dict):
        """Broadcast a message to all users in a channel."""
        if channel not in self.active_connections:
            return

        for connection in list(self.active_connections[channel]):
            await self._send(connection, channel, message)

    async def _send(self, connection, channel: str, message: dict) -> None:
        try:
            authorize = self.connection_authorizers.get(connection)
            if authorize is not None and not authorize(channel):
                await connection.close(code=1008, reason="Forbidden")
                self.disconnect(connection, channel, self.connection_users.get(connection))
                return
            await connection.send_json(message)
        except Exception:
            logger.warning("WebSocket delivery failed; removing connection")
            self.disconnect(connection, channel, self.connection_users.get(connection))

    async def broadcast_to_user(self, user_id: int, message: dict):
        """Broadcast a message to all connections of a user."""
        private_channel = f"user_events_{user_id}"
        connections = list(self.active_connections.get(private_channel, []))
        if not connections:
            return
        # A user's subscriptions can include shared release channels. Sending
        # private events to those channels would disclose them to other users.
        for connection in connections:
            await self._send(connection, private_channel, message)

    async def broadcast_to_all(self, message: dict):
        """Broadcast a message to all connected users."""
        channels = list(self.active_connections.keys())
        for channel in channels:
            await self.broadcast_to_channel(channel, message)


# Global connection manager
manager = ConnectionManager()


class EventType:
    """Event type constants."""

    RELEASE_STARTED = "release_started"
    RELEASE_PROGRESS = "release_progress"
    RELEASE_COMPLETED = "release_completed"
    RELEASE_FAILED = "release_failed"
    RELEASE_ROLLED_BACK = "release_rolled_back"

    DEPLOYMENT_STARTED = "deployment_started"
    DEPLOYMENT_PROGRESS = "deployment_progress"
    DEPLOYMENT_COMPLETED = "deployment_completed"
    DEPLOYMENT_FAILED = "deployment_failed"

    LOG_LINE = "log_line"
    STATUS_UPDATE = "status_update"
    ERROR_OCCURRED = "error_occurred"


def create_event(event_type: str, data: dict, source: str = "system") -> dict:
    """Create a standardized event message."""
    return {
        "type": event_type,
        "source": source,
        "data": data,
        "timestamp": None,
    }
