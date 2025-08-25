from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text, UniqueConstraint, Index, BigInteger
from sqlalchemy.orm import relationship
from pydantic import BaseModel, ConfigDict, Field
from typing import List, Optional
from datetime import datetime

from database import Base

# Database Models

class User(Base):
    """User model matching the new database schema."""
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Movie(Base):
    """Movie model matching the new database schema."""
    __tablename__ = "movies"
    movie_id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False, index=True)
    genres = Column(String(255), nullable=True)
    release_year = Column(Integer, nullable=True)
    director = Column(String(255), nullable=True)
    cast_members = Column(Text, nullable=True)
    plot_summary = Column(Text, nullable=True)
    poster_url = Column(String(500), nullable=True)
    imdb_id = Column(String(20), nullable=True)
    tmdb_id = Column(Integer, nullable=True)
    vote_average = Column(Float, default=0.0)
    vote_count = Column(Integer, default=0)
    popularity = Column(Float, default=0.0)
    runtime = Column(Integer, nullable=True)
    language = Column(String(10), default='en')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Interaction(Base):
    """Interaction model to log user activities like ratings and likes."""
    __tablename__ = "interactions"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    movie_id = Column(Integer, ForeignKey("movies.movie_id"))
    action_type = Column(String)
    value = Column(Float, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    # NEW: client-side idempotency key (UUID as string)
    client_id = Column(String, nullable=True, index=True)
    __table_args__ = (
        # Removed unique constraint on (user_id, movie_id, action_type) to allow multiple ratings per user/movie
        # Unique per user per client submission to prevent duplicates
        UniqueConstraint('user_id', 'client_id', name='uix_interaction_user_client'),
        Index('ix_interactions_user', 'user_id'),
        Index('ix_interactions_movie', 'movie_id'),
    )

class Comment(Base):
    """Comment model for user reviews on movies."""
    __tablename__ = "comments"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    movie_id = Column(Integer, ForeignKey("movies.movie_id"))
    content = Column(String, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)
    # NEW: client-side idempotency key (UUID as string)
    client_id = Column(String, nullable=True, index=True)
    user = relationship("User")
    __table_args__ = (
        Index('ix_comments_movie_time', 'movie_id', 'timestamp'),
        # Unique per user per client submission to prevent duplicates
        UniqueConstraint('user_id', 'client_id', name='uix_comment_user_client'),
    )

# NEW: Like relation for comments
class CommentLike(Base):
    """Like mapping for user likes on comments."""
    __tablename__ = "comment_likes"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True)
    comment_id = Column(Integer, ForeignKey("comments.id"), index=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    __table_args__ = (
        UniqueConstraint('user_id', 'comment_id', name='uix_user_comment_like'),
        Index('ix_comment_likes_user', 'user_id'),
        Index('ix_comment_likes_comment', 'comment_id'),
    )

class CommentStats(Base):
    """Comment statistics table for denormalized data."""
    __tablename__ = "comment_stats"
    comment_id = Column(Integer, ForeignKey("comments.id", ondelete="CASCADE"), primary_key=True, index=True)
    like_count = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class MovieStats(Base):
    """Movie statistics table for denormalized data to avoid read-time aggregation."""
    __tablename__ = "movie_stats"
    movie_id = Column(Integer, ForeignKey("movies.movie_id", ondelete="CASCADE"), primary_key=True, index=True)
    like_count = Column(Integer, default=0, nullable=False)
    view_count = Column(BigInteger, default=0, nullable=False)
    rating_count = Column(Integer, default=0, nullable=False)
    rating_sum = Column(Integer, default=0, nullable=False)
    comment_count = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

# Pydantic Models for API validation and response

class UserCreate(BaseModel):
    """Schema for user registration input (aligns with new schema)."""
    email: str
    username: str
    password: str

class UserResponse(BaseModel):
    """Schema for returning user profile using 'nickname' to match tests (maps from ORM 'username')."""
    id: int
    email: str
    nickname: str = Field(alias="username")
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

class Token(BaseModel):
    access_token: str
    token_type: str

class MovieResponse(BaseModel):
    movie_id: int
    title: str
    genres: str
    # Additional fields expected by some tests for compatibility
    genre: Optional[str] = None  # mirror of genres
    year: Optional[int] = None   # mirror of release_year
    overview: Optional[str] = None
    director: Optional[str] = None
    cast: Optional[str] = None
    keywords: Optional[str] = None
    release_date: Optional[str] = None
    tagline: Optional[str] = None
    homepage: Optional[str] = None
    popularity: Optional[float] = None
    vote_count: Optional[int] = None
    vote_average: Optional[float] = None
    runtime: Optional[int] = None
    production_companies: Optional[str] = None
    production_countries: Optional[str] = None
    languages: Optional[str] = None
    average_rating: float = 0.0
    view_count: int = 0
    like_count: int = 0
    comment_count: int = 0
    recommender_type: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)

class CommentCreate(BaseModel):
    movie_id: int
    content: str

# NEW: Idempotent comment creation request with client_id
class CommentCreateIdem(BaseModel):
    movie_id: int
    content: str
    client_id: str  # UUID string from client

class CommentResponse(BaseModel):
    id: int
    movie_id: int
    user_id: int
    content: str
    timestamp: datetime
    user: UserResponse
    like_count: int = 0  # number of likes on this comment
    liked_by_me: bool = False  # whether current user has liked this comment
    model_config = ConfigDict(from_attributes=True)

# NEW: List wrapper for paginated comments
class CommentListResponse(BaseModel):
    """Paginated comment response with total count."""
    items: List[CommentResponse]
    total: int

# NEW: Idempotent comment like request with client_id
class CommentLikeIdem(BaseModel):
    client_id: str  # UUID string from client

# NEW: Response for like/unlike action on comments
class CommentLikeResponse(BaseModel):
    """Response for comment like/unlike with current like count."""
    message: str
    like_count: int

# NEW: Idempotent movie like request with client_id
class MovieLikeIdem(BaseModel):
    client_id: str  # UUID string from client

# NEW: Idempotent movie rating request with client_id
class MovieRatingIdem(BaseModel):
    rating: int
    client_id: str  # UUID string from client

class InteractionCreate(BaseModel):
    """Request schema to create or update a user interaction, supporting optional idempotency."""
    movie_id: int
    action_type: str
    value: Optional[float] = None
    client_id: Optional[str] = None

class InteractionResponse(BaseModel):
    """Response schema representing a persisted user interaction.
    Matches the Interaction ORM so FastAPI can serialize ORM rows directly.
    """
    id: int
    user_id: int
    movie_id: int
    action_type: str
    value: Optional[float] = None
    timestamp: datetime
    client_id: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)

class ChatMessage(BaseModel):
    content: str

class ChatReply(BaseModel):
    content: str