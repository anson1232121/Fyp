# Backend/schemas/ws.py
# Function-level comments are in English as requested.
from pydantic import BaseModel
from typing import List, Optional

# Import MovieResponse for rich movie card payloads in chat replies
from models import MovieResponse

class ChatMessage(BaseModel):
    """Incoming chat message payload from client over WebSocket.
    - content: the user prompt or query text
    - session_id: optional chat session identifier to maintain context across turns
    """
    content: str
    session_id: Optional[str] = None

class ChatReply(BaseModel):
    """Outgoing chat reply payload to client over WebSocket.
    - content: assistant's markdown explanation text
    - movies: optional list of recommended movies to render as cards
    - session_id: the session identifier used for this conversation turn
    """
    content: str
    movies: Optional[List[MovieResponse]] = None
    session_id: Optional[str] = None
