from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import case
from typing import List, Optional
from datetime import datetime
import time
from logging_config import get_logger
from cache_manager import invalidate_cache_pattern
from database import get_db  # Use unified get_db from database.py
import models
from routers.auth import get_current_user
from cache_manager import cache, cached
from websocket_manager import connection_manager
# Expose recommender at module level so tests can patch routers.movies.recommender
from recommenders import recommender  # type: ignore

router = APIRouter(prefix="/movies", tags=["movies"])
# Module-level logger for this router
logger = get_logger(__name__)


@router.get("", response_model=List[models.MovieResponse])
@router.get("/", response_model=List[models.MovieResponse])
@cached(ttl=300)  # Cache for 5 minutes
def get_movies(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    """Retrieve a paginated list of movies."""
    movies = db.query(models.Movie).offset(skip).limit(limit).all()
    for m in movies:
        # Add recommender type hint for client
        m.recommender_type = "general"
        # Mirror fields expected by tests
        m.genre = m.genres
        m.year = m.release_year
    return movies


@router.get("/popular")
@cached(ttl=600)  # Cache for 10 minutes
def get_popular_movies(db: Session = Depends(get_db)):
    """Return top 10 popular movies by interaction count with minimum support threshold."""
    from sqlalchemy import func
    
    # Set minimum support threshold (minimum number of interactions)
    min_support = 5
    
    # Calculate total interaction count per movie
    interaction_counts = db.query(
        models.Interaction.movie_id,
        func.count(models.Interaction.id).label('total_interactions'),
        func.avg(models.Interaction.value).label('avg_rating')
    ).filter(
        models.Interaction.action_type.in_(['rate', 'like', 'view'])
    ).group_by(
        models.Interaction.movie_id
    ).having(
        func.count(models.Interaction.id) >= min_support
    ).subquery()
    
    # Join with movies and order by interaction count, then by average rating
    movies = db.query(models.Movie).join(
        interaction_counts,
        models.Movie.movie_id == interaction_counts.c.movie_id
    ).order_by(
        interaction_counts.c.total_interactions.desc(),
        interaction_counts.c.avg_rating.desc()
    ).limit(10).all()
    
    for movie in movies:
        # Add recommender type and mirror fields
        movie.recommender_type = "popular"
        movie.genre = movie.genres
        movie.year = movie.release_year
    return movies


@router.get("/{movie_id}", response_model=models.MovieResponse)
@cached(ttl=1800)  # Cache for 30 minutes
def get_movie(movie_id: int, db: Session = Depends(get_db)):
    """Retrieve a single movie by its identifier with stats from movie_stats table."""
    # Get movie basic info
    movie = db.query(models.Movie).filter(models.Movie.movie_id == movie_id).first()
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    
    # Get stats from movie_stats table
    stats = db.query(models.MovieStats).filter(models.MovieStats.movie_id == movie_id).first()
    
    if stats:
        # Update movie object with stats from movie_stats table
        movie.like_count = stats.like_count
        movie.view_count = stats.view_count
        movie.comment_count = stats.comment_count
        # Calculate average rating from rating_sum and rating_count
        movie.average_rating = float(stats.rating_sum / stats.rating_count) if stats.rating_count > 0 else 0.0
    else:
        # Fallback to default values if no stats found
        movie.like_count = 0
        movie.view_count = 0
        movie.comment_count = 0
        movie.average_rating = 0.0
    
    # Mirror fields expected by tests
    movie.genre = movie.genres
    movie.year = movie.release_year
    
    movie.recommender_type = "single"
    return movie


def _update_movie_counters(db: Session, movie_id: int) -> None:
    """Recompute like/view/rating counters for a movie from interactions and update movie_stats table.
    Also sets transient counters (like_count, view_count, average_rating, comment_count) on the Movie instance
    so they are immediately available for use in code and tests.
    """
    max_retries = 3
    retry_delay = 0.1
    
    for attempt in range(max_retries):
        try:
            from sqlalchemy import func
            
            logger.debug(f"Updating movie stats for movie {movie_id} (attempt {attempt + 1})")
            
            # Calculate aggregates
            rating_result = db.query(
                func.sum(models.Interaction.value),
                func.count(models.Interaction.value)
            ).filter(
                models.Interaction.movie_id == movie_id,
                models.Interaction.action_type == "rate",
                models.Interaction.value.isnot(None),
            ).first()
            
            rating_sum = int(rating_result[0]) if rating_result[0] else 0
            rating_count = rating_result[1] if rating_result[1] else 0
            
            like_count = db.query(models.Interaction).filter(
                models.Interaction.movie_id == movie_id,
                models.Interaction.action_type == "like",
            ).count()
            
            view_count = db.query(models.Interaction).filter(
                models.Interaction.movie_id == movie_id,
                models.Interaction.action_type == "view",
            ).count()
            
            # Calculate comment count
            comment_count = db.query(models.Comment).filter(
                models.Comment.movie_id == movie_id
            ).count()
            
            # Update or create movie_stats record
            stats = db.query(models.MovieStats).filter(models.MovieStats.movie_id == movie_id).first()
            if stats:
                stats.like_count = like_count
                stats.view_count = view_count
                stats.rating_count = rating_count
                stats.rating_sum = rating_sum
                stats.comment_count = comment_count
                stats.updated_at = datetime.utcnow()
            else:
                stats = models.MovieStats(
                    movie_id=movie_id,
                    like_count=like_count,
                    view_count=view_count,
                    rating_count=rating_count,
                    rating_sum=rating_sum,
                    comment_count=comment_count
                )
                db.add(stats)
            
            # Ensure values are immediately visible on the Movie instance in the current session
            movie_instance = db.query(models.Movie).filter(models.Movie.movie_id == movie_id).first()
            if movie_instance is not None:
                # Set transient attributes for direct access without another query
                movie_instance.like_count = like_count
                movie_instance.view_count = view_count
                movie_instance.average_rating = float(rating_sum / rating_count) if rating_count > 0 else 0.0
                movie_instance.comment_count = comment_count
            
            db.flush()
            logger.debug(f"Successfully updated stats for movie {movie_id}: likes={like_count}, views={view_count}, rating_sum={rating_sum}, rating_count={rating_count}")
            
            return  # Success, exit the retry loop
            
        except Exception as e:
            error_msg = str(e).lower()
            
            # Check if it's a database lock error and we can retry
            if ("database is locked" in error_msg or "database locked" in error_msg) and attempt < max_retries - 1:
                logger.warning(f"Database lock detected while updating movie stats, retrying in {retry_delay}s (attempt {attempt + 1}/{max_retries})")
                time.sleep(retry_delay)
                retry_delay *= 2  # Exponential backoff
                continue
            else:
                logger.error(f"Failed to update movie stats for movie {movie_id} after {attempt + 1} attempts: {str(e)}")
                # Don't raise the exception, just log it to avoid breaking the main operation
                return


@router.get("/{movie_id}/liked")
@cached(ttl=60)  # Cache for 1 minute
def is_liked(movie_id: int, current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Check if the current user has liked the given movie."""
    interaction = db.query(models.Interaction).filter(
        models.Interaction.movie_id == movie_id,
        models.Interaction.user_id == current_user.id,
        models.Interaction.action_type == "like",
    ).first()
    return {"is_liked": interaction is not None}


@router.get("/{movie_id}/favorited")
@cached(ttl=60)  # Cache for 1 minute
def is_favorited(movie_id: int, current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Check if the current user has favorited the given movie."""
    interaction = db.query(models.Interaction).filter(
        models.Interaction.movie_id == movie_id,
        models.Interaction.user_id == current_user.id,
        models.Interaction.action_type == "favorite",
    ).first()
    return {"is_favorited": interaction is not None}


@router.post("/{movie_id}/like", status_code=202)
def like(movie_id: int, like_request: models.MovieLikeIdem, background_tasks: BackgroundTasks, current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Add a like interaction for the current user on the given movie (202 ACK + async processing)."""
    try:
        logger.info(f"User {current_user.id} liking movie {movie_id} with client_id {like_request.client_id}")
        
        # Check if movie exists
        movie = db.query(models.Movie).filter(models.Movie.movie_id == movie_id).first()
        if movie is None:
            logger.warning(f"Movie {movie_id} not found")
            raise HTTPException(status_code=404, detail="Movie not found")
        
        # Check for existing like with same client_id (idempotency)
        existing_client = db.query(models.Interaction).filter(
            models.Interaction.user_id == current_user.id,
            models.Interaction.client_id == like_request.client_id,
            models.Interaction.action_type == "like"
        ).first()
        
        if existing_client:
            logger.info(f"Duplicate like request with client_id {like_request.client_id}, re-sending confirmation")
            # Re-send WebSocket confirmation for idempotent request
            background_tasks.add_task(
                connection_manager.send_to_user,
                current_user.id,
                {
                    "event": "like_confirmed",
                    "client_id": like_request.client_id,
                    "movie_id": movie_id,
                    "server_id": existing_client.id,
                    "timestamp": existing_client.timestamp.isoformat(),
                }
            )
            return {"accepted": True, "client_id": like_request.client_id}
        
        # Schedule background task for persistence and confirmation
        background_tasks.add_task(_persist_like_and_confirm, current_user.id, movie_id, like_request.client_id)
        
        logger.info(f"Accepted like request for movie {movie_id}")
        return {"accepted": True, "client_id": like_request.client_id}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to process like request for movie {movie_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to process like request: {str(e)}")


@router.post("/{movie_id}/unlike", status_code=202)
def unlike(movie_id: int, unlike_request: models.MovieLikeIdem, background_tasks: BackgroundTasks, current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Remove a like interaction for the current user on the given movie (202 ACK + async processing)."""
    try:
        logger.info(f"User {current_user.id} unliking movie {movie_id} with client_id {unlike_request.client_id}")
        
        # Check if movie exists
        movie = db.query(models.Movie).filter(models.Movie.movie_id == movie_id).first()
        if movie is None:
            raise HTTPException(status_code=404, detail="Movie not found")
        
        # Schedule background task for persistence and confirmation
        background_tasks.add_task(_persist_unlike_and_confirm, current_user.id, movie_id, unlike_request.client_id)
        
        return {"accepted": True, "client_id": unlike_request.client_id}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to process unlike request for movie {movie_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to process unlike request: {str(e)}")


@router.post("/{movie_id}/favorite")
def favorite(movie_id: int, current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Add a favorite interaction for the current user on the given movie."""
    movie = db.query(models.Movie).filter(models.Movie.movie_id == movie_id).first()
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    
    interaction = db.query(models.Interaction).filter(
        models.Interaction.movie_id == movie_id,
        models.Interaction.user_id == current_user.id,
        models.Interaction.action_type == "favorite",
    ).first()
    
    if interaction:
        return {"message": "Movie already favorited", "created": False}
    
    interaction = models.Interaction(
        user_id=current_user.id,
        movie_id=movie_id,
        action_type="favorite"
    )
    db.add(interaction)
    db.commit()
    
    # Update cached stats
    _update_movie_counters(db, movie_id)
    invalidate_cache_pattern(f"movies:get_movie:{movie_id}")
    
    return {"message": "Movie favorited successfully", "created": True}


@router.post("/{movie_id}/unfavorite")
def unfavorite(movie_id: int, current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Remove a favorite interaction for the current user on the given movie."""
    movie = db.query(models.Movie).filter(models.Movie.movie_id == movie_id).first()
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    
    interaction = db.query(models.Interaction).filter(
        models.Interaction.movie_id == movie_id,
        models.Interaction.user_id == current_user.id,
        models.Interaction.action_type == "favorite",
    ).first()
    
    if not interaction:
        return {"deleted": 0}
    
    db.delete(interaction)
    db.commit()
    
    # Update cached stats
    _update_movie_counters(db, movie_id)
    invalidate_cache_pattern(f"movies:get_movie:{movie_id}")
    
    return {"deleted": 1}


class RatingRequest(BaseModel):
    rating: int


@router.post("/{movie_id}/rate", status_code=202)
def rate_movie(movie_id: int, rating_request: models.MovieRatingIdem, background_tasks: BackgroundTasks, current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Add or update a rating for the current user on the given movie (202 ACK + async processing)."""
    try:
        rating = rating_request.rating
        logger.info(f"User {current_user.id} rating movie {movie_id} with {rating}, client_id {rating_request.client_id}")
        
        # Validate rating range
        if rating < 1 or rating > 5:
            logger.warning(f"Invalid rating {rating} for movie {movie_id}")
            raise HTTPException(status_code=400, detail="Rating must be between 1 and 5")
        
        # Check if movie exists
        movie = db.query(models.Movie).filter(models.Movie.movie_id == movie_id).first()
        if movie is None:
            logger.warning(f"Movie {movie_id} not found")
            raise HTTPException(status_code=404, detail="Movie not found")
        
        # Check for existing rating with same client_id (idempotency)
        existing_client = db.query(models.Interaction).filter(
            models.Interaction.user_id == current_user.id,
            models.Interaction.client_id == rating_request.client_id,
            models.Interaction.action_type == "rate"
        ).first()
        
        if existing_client:
            logger.info(f"Duplicate rating request with client_id {rating_request.client_id}, re-sending confirmation")
            # Re-send WebSocket confirmation for idempotent request
            background_tasks.add_task(
                connection_manager.send_to_user,
                current_user.id,
                {
                    "event": "rating_confirmed",
                    "client_id": rating_request.client_id,
                    "movie_id": movie_id,
                    "rating": existing_client.value,
                    "server_id": existing_client.id,
                    "timestamp": existing_client.timestamp.isoformat(),
                }
            )
            return {"accepted": True, "client_id": rating_request.client_id}
        
        # Schedule background task for persistence and confirmation
        background_tasks.add_task(_persist_rating_and_confirm, current_user.id, movie_id, rating, rating_request.client_id)
        
        logger.info(f"Accepted rating request for movie {movie_id}")
        return {"accepted": True, "client_id": rating_request.client_id}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to process rating request for movie {movie_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to process rating request: {str(e)}")


@router.get("/{movie_id}/rating")
@cached(ttl=60)  # Cache for 1 minute
def get_user_rating(movie_id: int, current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get the current user's rating for the specified movie."""
    rating = db.query(models.Interaction.value).filter(
        models.Interaction.movie_id == movie_id,
        models.Interaction.user_id == current_user.id,
        models.Interaction.action_type == "rate",
    ).scalar()
    return {"rating": rating}


@router.post("/{movie_id}/view")
def record_view(movie_id: int, current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Record a view interaction when user clicks on movie card."""
    max_retries = 3
    retry_delay = 0.1
    
    for attempt in range(max_retries):
        try:
            logger.info(f"Recording view for movie {movie_id} by user {current_user.id} (attempt {attempt + 1})")
            
            # Check if movie exists
            movie = db.query(models.Movie).filter(models.Movie.movie_id == movie_id).first()
            if movie is None:
                logger.warning(f"Movie {movie_id} not found")
                raise HTTPException(status_code=404, detail="Movie not found")
            
            # Check if view interaction already exists
            existing_view = db.query(models.Interaction).filter(
                models.Interaction.user_id == current_user.id,
                models.Interaction.movie_id == movie_id,
                models.Interaction.action_type == "view"
            ).first()
            
            if existing_view:
                # Update timestamp for existing view
                logger.info(f"Updating existing view {existing_view.id} for movie {movie_id}")
                existing_view.timestamp = datetime.utcnow()
            else:
                # Create new view interaction
                logger.info(f"Creating new view interaction for movie {movie_id}")
                interaction = models.Interaction(
                    user_id=current_user.id,
                    movie_id=movie_id,
                    action_type="view",
                    value=None
                )
                db.add(interaction)
            
            # Commit the transaction
            db.commit()
            
            # Update movie counters in a separate transaction to avoid locks
            try:
                _update_movie_counters(db, movie_id)
                db.commit()
            except Exception as counter_error:
                logger.warning(f"Failed to update movie counters for movie {movie_id}: {str(counter_error)}")
                # Don't fail the entire operation if counter update fails
            
            # Invalidate related cache entries
            invalidate_cache_pattern(f"*movie_{movie_id}*")
            invalidate_cache_pattern(f"*user_{current_user.id}*")
            invalidate_cache_pattern("*popular*")
            
            logger.info(f"Successfully recorded view for movie {movie_id}")
            return {"message": "View recorded successfully"}
            
        except HTTPException:
            db.rollback()
            raise
        except Exception as e:
            db.rollback()
            error_msg = str(e).lower()
            
            # Check if it's a database lock error and we can retry
            if ("database is locked" in error_msg or "database locked" in error_msg) and attempt < max_retries - 1:
                logger.warning(f"Database lock detected while recording view, retrying in {retry_delay}s (attempt {attempt + 1}/{max_retries})")
                time.sleep(retry_delay)
                retry_delay *= 2  # Exponential backoff
                continue
            else:
                logger.error(f"Failed to record view for movie {movie_id} after {attempt + 1} attempts: {str(e)}")
                raise HTTPException(status_code=500, detail=f"Failed to record view: {str(e)}")
    
    # This should never be reached, but just in case
    logger.error(f"Exhausted all retries for recording view of movie {movie_id}")
    raise HTTPException(status_code=500, detail="Failed to record view after multiple attempts")


@router.get("/search/", response_model=List[models.MovieResponse])
def search_movies(query: str, k: int = 10, db: Session = Depends(get_db)):
    """Search movies using semantic search and preserve ordering of hits."""
    try:
        # Tests patch recommender without db arg
        recommender.load_data_and_build_models()
        movie_ids = recommender.search_movies(query, k)
        if not movie_ids:
            return []
        # Build CASE expression to preserve order
        ordering = case(
            [(models.Movie.movie_id == mid, idx) for idx, mid in enumerate(movie_ids)],
            else_=len(movie_ids)
        )
        movies = (
            db.query(models.Movie)
            .filter(models.Movie.movie_id.in_(movie_ids))
            .order_by(ordering)
            .all()
        )
        for m in movies:
            m.recommender_type = "search"
            m.genre = m.genres
            m.year = m.release_year
        return movies
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")


# Background task functions for async processing (kept for rating events)
def _persist_like_and_confirm(user_id: int, movie_id: int, client_id: str):
    """Background task to persist movie like and send WebSocket confirmation."""
    from database import get_db
    
    db = next(get_db())
    try:
        logger.info(f"Persisting like for user {user_id}, movie {movie_id}, client_id {client_id}")
        
        # Check if user already liked this movie (without client_id)
        existing_like = db.query(models.Interaction).filter(
            models.Interaction.user_id == user_id,
            models.Interaction.movie_id == movie_id,
            models.Interaction.action_type == "like"
        ).first()
        
        if existing_like:
            # Update existing like with client_id
            existing_like.client_id = client_id
            existing_like.timestamp = datetime.utcnow()
            db.commit()
            
            # Send WebSocket confirmation
            connection_manager.send_to_user(user_id, {
                "event": "like_confirmed",
                "client_id": client_id,
                "movie_id": movie_id,
                "server_id": existing_like.id,
                "timestamp": existing_like.timestamp.isoformat(),
            })
            return
        
        # Create new like interaction
        interaction = models.Interaction(
            user_id=user_id,
            movie_id=movie_id,
            action_type="like",
            value=None,
            client_id=client_id
        )
        db.add(interaction)
        db.commit()
        
        # Update movie counters
        _update_movie_counters(db, movie_id)
        
        # Invalidate related cache entries
        invalidate_cache_pattern(f"*movie_{movie_id}*")
        invalidate_cache_pattern(f"*user_{user_id}*")
        invalidate_cache_pattern("*popular*")
        
        # Send WebSocket confirmation
        connection_manager.send_to_user(user_id, {
            "event": "like_confirmed",
            "client_id": client_id,
            "movie_id": movie_id,
            "server_id": interaction.id,
            "timestamp": interaction.timestamp.isoformat(),
        })
        
        logger.info(f"Successfully persisted like for movie {movie_id}")
        
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to persist like for movie {movie_id}: {str(e)}")
        # Send error confirmation
        connection_manager.send_to_user(user_id, {
            "event": "like_error",
            "client_id": client_id,
            "movie_id": movie_id,
            "error": str(e)
        })
    finally:
        db.close()


def _persist_rating_and_confirm(user_id: int, movie_id: int, rating: int, client_id: str):
    """Background task to persist movie rating and send WebSocket confirmation."""
    from database import get_db
    
    db = next(get_db())
    try:
        interaction = db.query(models.Interaction).filter(
            models.Interaction.user_id == user_id,
            models.Interaction.movie_id == movie_id,
            models.Interaction.action_type == "rate"
        ).first()
        
        if interaction:
            # Update existing rating and client_id
            interaction.value = rating
            interaction.client_id = client_id
            interaction.timestamp = datetime.utcnow()
        else:
            # Create new rating interaction
            interaction = models.Interaction(
                user_id=user_id,
                movie_id=movie_id,
                action_type="rate",
                value=rating,
                client_id=client_id
            )
            db.add(interaction)
        
        db.commit()
        
        # WebSocket confirmation
        connection_manager.send_to_user(user_id, {
            "event": "rating_confirmed",
            "client_id": client_id,
            "movie_id": movie_id,
            "rating": rating,
            "server_id": interaction.id,
            "timestamp": interaction.timestamp.isoformat(),
        })
    except Exception as e:
        logger.error(f"Background rating persistence failed: {str(e)}")
    finally:
        try:
            _update_movie_counters(db, movie_id)
            invalidate_cache_pattern(f"movies:get_movie:{movie_id}")
        finally:
            db.close()


def _persist_unlike_and_confirm(user_id: int, movie_id: int, client_id: str):
    """Background task to remove a like interaction and send WebSocket confirmation."""
    from database import get_db
    
    db = next(get_db())
    try:
        interaction = db.query(models.Interaction).filter(
            models.Interaction.user_id == user_id,
            models.Interaction.movie_id == movie_id,
            models.Interaction.action_type == "like"
        ).first()
        
        if interaction:
            db.delete(interaction)
            db.commit()
            
            # Send WebSocket confirmation
            connection_manager.send_to_user(user_id, {
                "event": "unlike_confirmed",
                "client_id": client_id,
                "movie_id": movie_id,
            })
    except Exception as e:
        logger.error(f"Background unlike persistence failed: {str(e)}")
    finally:
        try:
            _update_movie_counters(db, movie_id)
            invalidate_cache_pattern(f"movies:get_movie:{movie_id}")
        finally:
            db.close()