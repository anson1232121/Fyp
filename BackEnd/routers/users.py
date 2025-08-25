from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List
import models
from database import get_db
from routers.auth import get_current_user

router = APIRouter(
    prefix="/users",
    tags=["users"]
)

@router.get("/me/likes")
def get_user_likes(current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get all movies liked by the current user.
    Returns a list of movie summaries liked by the user.
    """
    # Query for all liked movies by the current user
    liked_interactions = db.query(models.Interaction).filter(
        models.Interaction.user_id == current_user.id,
        models.Interaction.action_type == "like"
    ).all()

    # Get the movie details for each liked interaction
    movie_ids = [interaction.movie_id for interaction in liked_interactions]

    if not movie_ids:
        return []

    liked_movies = db.query(models.Movie).filter(
        models.Movie.movie_id.in_(movie_ids)
    ).all()

    return [{
        "movie_id": movie.movie_id,
        "title": movie.title,
        "genres": movie.genres,
        "average_rating": movie.average_rating,
        "like_count": movie.like_count,
        "view_count": movie.view_count
    } for movie in liked_movies]

@router.get("/me/favorites")
def get_user_favorites(current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get all movies favorited by the current user.
    Returns a list of movie summaries favorited by the user.
    """
    # Query for all favorited movies by the current user
    favorited_interactions = db.query(models.Interaction).filter(
        models.Interaction.user_id == current_user.id,
        models.Interaction.action_type == "favorite"
    ).all()

    # Get the movie details for each favorited interaction
    movie_ids = [interaction.movie_id for interaction in favorited_interactions]

    if not movie_ids:
        return []

    favorited_movies = db.query(models.Movie).filter(
        models.Movie.movie_id.in_(movie_ids)
    ).all()

    return [{
        "movie_id": movie.movie_id,
        "title": movie.title,
        "genres": movie.genres,
        "average_rating": movie.average_rating,
        "like_count": movie.like_count,
        "view_count": movie.view_count
    } for movie in favorited_movies]

# NEW: Get current user's comments with pagination
@router.get("/me/comments", response_model=models.CommentListResponse)
def get_my_comments(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return paginated comments created by the current authenticated user.
    Includes server-calculated like_count for each comment for UI display.
    """
    q = db.query(models.Comment).filter(models.Comment.user_id == current_user.id)
    total = q.count()
    items = (
        q.order_by(models.Comment.timestamp.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    # Attach like_count similar to /comments endpoints
    if items:
        ids = [c.id for c in items]
        counts = dict(
            db.query(models.CommentLike.comment_id, func.count(models.CommentLike.id))
            .filter(models.CommentLike.comment_id.in_(ids))
            .group_by(models.CommentLike.comment_id)
            .all()
        )
        for c in items:
            setattr(c, "like_count", int(counts.get(c.id, 0)))

    return models.CommentListResponse(items=items, total=total)