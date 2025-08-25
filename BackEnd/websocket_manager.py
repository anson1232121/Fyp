# BackEnd/websocket_manager.py
"""
Global WebSocket connection manager for handling 202 ACK confirmations.
Allows pushing events to connected clients after async operations complete.
"""
import json
import logging
from typing import Dict, Optional, Set
from fastapi import WebSocket
from dataclasses import dataclass
from datetime import datetime

logger = logging.getLogger(__name__)

@dataclass
class WriteConfirmation:
    """Confirmation event payload for optimistic write operations."""
    event_type: str  # "comment_created", "like_added", "rating_updated", etc.
    client_id: str   # UUID for idempotency matching
    resource_id: Optional[int] = None  # ID of created/updated resource
    success: bool = True
    error_message: Optional[str] = None
    timestamp: str = datetime.utcnow().isoformat()

class ConnectionManager:
    """Manages active WebSocket connections for real-time updates."""
    
    def __init__(self):
        # Map user_id -> Set of WebSocket connections
        self.user_connections: Dict[int, Set[WebSocket]] = {}
        # Map client session -> user_id for anonymous connections
        self.anonymous_connections: Dict[str, WebSocket] = {}
    
    async def connect_user(self, websocket: WebSocket, user_id: int) -> None:
        """Register a user's WebSocket connection."""
        if user_id not in self.user_connections:
            self.user_connections[user_id] = set()
        self.user_connections[user_id].add(websocket)
        logger.info(f"User {user_id} connected via WebSocket")
    
    async def connect_anonymous(self, websocket: WebSocket, session_id: str) -> None:
        """Register an anonymous session's WebSocket connection."""
        self.anonymous_connections[session_id] = websocket
        logger.info(f"Anonymous session {session_id} connected via WebSocket")
    
    async def disconnect_user(self, websocket: WebSocket, user_id: int) -> None:
        """Remove a user's WebSocket connection."""
        if user_id in self.user_connections:
            self.user_connections[user_id].discard(websocket)
            if not self.user_connections[user_id]:
                del self.user_connections[user_id]
        logger.info(f"User {user_id} disconnected from WebSocket")
    
    async def disconnect_anonymous(self, session_id: str) -> None:
        """Remove an anonymous session's WebSocket connection."""
        if session_id in self.anonymous_connections:
            del self.anonymous_connections[session_id]
        logger.info(f"Anonymous session {session_id} disconnected from WebSocket")
    
    async def send_to_user(self, user_id: int, message: dict) -> int:
        """Send a message to all of a user's active connections."""
        if user_id not in self.user_connections:
            return 0
        
        connections = self.user_connections[user_id].copy()
        sent_count = 0
        dead_connections = set()
        
        for websocket in connections:
            try:
                await websocket.send_text(json.dumps(message))
                sent_count += 1
            except Exception as e:
                logger.warning(f"Failed to send to user {user_id}: {e}")
                dead_connections.add(websocket)
        
        # Clean up dead connections
        for dead_conn in dead_connections:
            self.user_connections[user_id].discard(dead_conn)
        
        return sent_count
    
    async def send_write_confirmation(self, user_id: int, confirmation: WriteConfirmation) -> None:
        """Send a write operation confirmation to a user."""
        message = {
            "type": "write_confirmation",
            "payload": {
                "event_type": confirmation.event_type,
                "client_id": confirmation.client_id,
                "resource_id": confirmation.resource_id,
                "success": confirmation.success,
                "error_message": confirmation.error_message,
                "timestamp": confirmation.timestamp,
            }
        }
        sent = await self.send_to_user(user_id, message)
        logger.info(f"Sent {confirmation.event_type} confirmation to user {user_id} ({sent} connections)")
    
    def get_stats(self) -> dict:
        """Get connection statistics."""
        total_user_connections = sum(len(conns) for conns in self.user_connections.values())
        return {
            "authenticated_users": len(self.user_connections),
            "total_user_connections": total_user_connections,
            "anonymous_sessions": len(self.anonymous_connections),
        }

# Global connection manager instance
connection_manager = ConnectionManager()