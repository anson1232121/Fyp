from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from enum import Enum

from database import get_db
import models
from routers.auth import get_current_user
from cache_manager import cache, cached

# Expose dependencies at module level so tests can patch them
# NOTE: Tests use patch('routers.recommend.recommender') and patch('routers.recommend.recommender_factory')
from recommenders import recommender  # type: ignore
from recommender_factory import recommender_factory  # type: ignore

router = APIRouter(prefix="/recommend", tags=["recommend"]) 


@router.get("/content-based")
@cached(ttl=1800)  # Cache for 30 minutes
def get_content_recommendations(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    """Return content-based recommendations for the current user."""
    try:
        # Build models and fetch latest interactions
        recommender.load_data_and_build_models(db)
        recent_interactions = db.query(models.Interaction).filter(
            models.Interaction.user_id == current_user.id
        ).order_by(models.Interaction.timestamp.desc()).limit(5).all()
        if not recent_interactions:
            # Fallback to popular movies using available ORM fields
            popular_movies = (
                db.query(models.Movie)
                .order_by(models.Movie.popularity.desc(), models.Movie.vote_average.desc())
                .limit(10)
                .all()
            )
            for movie in popular_movies:
                movie.recommender_type = "content-based"
            return popular_movies
        latest_movie_id = recent_interactions[0].movie_id
        recommended_ids = recommender.get_recommendations(latest_movie_id, db, k=10, type='content')
        movies = db.query(models.Movie).filter(models.Movie.movie_id.in_(recommended_ids)).all()
        for movie in movies:
            movie.recommender_type = "content-based"
        return movies
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Content-based recommendation failed: {str(e)}")


@router.get("/collaborative")
@cached(ttl=1800)  # Cache for 30 minutes
def get_collaborative_recommendations(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    """Return collaborative filtering recommendations for the current user."""
    try:
        recommender.load_data_and_build_models(db)
        recent_interactions = db.query(models.Interaction).filter(
            models.Interaction.user_id == current_user.id
        ).order_by(models.Interaction.timestamp.desc()).limit(5).all()
        if not recent_interactions:
            # Fallback to popular movies using available ORM fields
            popular_movies = (
                db.query(models.Movie)
                .order_by(models.Movie.popularity.desc(), models.Movie.vote_average.desc())
                .limit(10)
                .all()
            )
            for movie in popular_movies:
                movie.recommender_type = "collaborative"
            return popular_movies
        latest_movie_id = recent_interactions[0].movie_id
        recommended_ids = recommender.get_recommendations(latest_movie_id, db, k=10, type='cf')
        movies = db.query(models.Movie).filter(models.Movie.movie_id.in_(recommended_ids)).all()
        for movie in movies:
            movie.recommender_type = "collaborative"
        return movies
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Collaborative recommendation failed: {str(e)}")


@router.get("/hybrid")
@cached(ttl=1800)  # Cache for 30 minutes
def get_hybrid_recommendations(
    alpha: float = 0.5, 
    k: int = 10,
    db: Session = Depends(get_db), 
    current_user: models.User = Depends(get_current_user)
):
    """Return hybrid recommendations for the current user with configurable alpha parameter.
    
    Args:
        alpha: Weight parameter for hybrid recommendation (0.0 = pure CF, 1.0 = pure content)
        k: Number of recommendations to return
    """
    try:
        recommender.load_data_and_build_models(db)
        recent_interactions = db.query(models.Interaction).filter(
            models.Interaction.user_id == current_user.id
        ).order_by(models.Interaction.timestamp.desc()).limit(5).all()
        if not recent_interactions:
            # Fallback to popular movies using available ORM fields
            popular_movies = (
                db.query(models.Movie)
                .order_by(models.Movie.popularity.desc(), models.Movie.vote_average.desc())
                .limit(k)
                .all()
            )
            for movie in popular_movies:
                movie.recommender_type = "hybrid"
            return popular_movies
        latest_movie_id = recent_interactions[0].movie_id
        recommended_ids = recommender.get_recommendations(latest_movie_id, db, k=k, type='hybrid', alpha=alpha)
        movies = db.query(models.Movie).filter(models.Movie.movie_id.in_(recommended_ids)).all()
        for movie in movies:
            movie.recommender_type = "hybrid"
        return movies
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Hybrid recommendation failed: {str(e)}")


class RecType(str, Enum):
    content = "content"
    cf = "cf"
    hybrid = "hybrid"


@router.get("/by-movie/{movie_id}")
@cached(ttl=3600)  # Cache for 1 hour
def get_movie_recommendations(
    movie_id: int, 
    type: RecType = RecType.hybrid, 
    k: int = 10, 
    alpha: float = 0.5,
    db: Session = Depends(get_db)
):
    """Return recommendations for a specified movie id using selected algorithm.
    
    Args:
        movie_id: The ID of the movie to get recommendations for
        type: Type of recommendation algorithm to use
        k: Number of recommendations to return
        alpha: Weight parameter for hybrid recommendation (0.0 = pure CF, 1.0 = pure content)
    """
    try:
        # Initialize desired recommender via factory
        recommender_factory.initialize_recommender(type.value, db)
        
        # Pass alpha parameter only for hybrid recommendations
        if type.value == 'hybrid':
            recommended_ids = recommender_factory.get_recommendations(
                type.value, movie_id=movie_id, db=db, k=k, alpha=alpha
            )
        else:
            recommended_ids = recommender_factory.get_recommendations(
                type.value, movie_id=movie_id, db=db, k=k
            )
            
        movies = db.query(models.Movie).filter(models.Movie.movie_id.in_(recommended_ids)).all()
        for movie in movies:
            movie.recommender_type = type.value
        return movies
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Recommendation failed: {str(e)}")


@router.get("/recommenders/info")
@cached(ttl=86400)  # Cache for 24 hours
def get_recommender_info_route():
    """Return information about available recommender types and their descriptions."""
    try:
        info = {}
        for recommender_type in recommender_factory.get_available_types():
            info[recommender_type] = recommender_factory.get_recommender_info(recommender_type)
        return info
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get recommender info: {str(e)}")