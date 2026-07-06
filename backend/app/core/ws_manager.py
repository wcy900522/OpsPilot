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

    async def connect(self, websocket: WebSocket, channel: str, user_id: int, *, accepted: bool = False):
        """Connect a user to a channel."""
        if not accepted:
            await websocket.accept()
        if channel not in self.active_connections:
            self.active_connections[channel] = []
        self.active_connections[channel].append(websocket)

        user_key = f"user_{user_id}"
        if user_key not in self.user_subscriptions:
            self.user_subscriptions[user_key] = set()
        self.user_subscriptions[user_key].add(channel)

        logger.info(f"User {user_id} connected to channel {channel}")

    def disconnect(self, websocket: WebSocket, channel: str, user_id: int):
        """Disconnect a user from a channel."""
        if channel in self.active_connections:
            self.active_connections[channel].remove(websocket)
            if not self.active_connections[channel]:
                del self.active_connections[channel]

        user_key = f"user_{user_id}"
        if user_key in self.user_subscriptions:
            self.user_subscriptions[user_key].discard(channel)
            if not self.user_subscriptions[user_key]:
                del self.user_subscriptions[user_key]

        logger.info(f"User {user_id} disconnected from channel {channel}")

    async def broadcast_to_channel(self, channel: str, message: dict):
        """Broadcast a message to all users in a channel."""
        if channel not in self.active_connections:
            return

        disconnected = []
        for connection in self.active_connections[channel]:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.error(f"Error sending message to channel {channel}: {e}")
                disconnected.append(connection)

        for connection in disconnected:
            self.active_connections[channel].remove(connection)

    async def broadcast_to_user(self, user_id: int, message: dict):
        """Broadcast a message to all connections of a user."""
        user_key = f"user_{user_id}"
        if user_key not in self.user_subscriptions:
            return

        channels = list(self.user_subscriptions[user_key])
        for channel in channels:
            await self.broadcast_to_channel(channel, message)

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
