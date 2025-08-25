# Backend/services/recommendation.py
import time
from typing import List
from sqlalchemy.orm import Session
import models

POPULAR_CACHE_TTL = 5.0  # seconds
_popular_cache = {"ts": 0.0, "data": []}

def get_popular_movies(db: Session, limit: int = 5) -> List[models.Movie]:
    """
    Return top N movies by average_rating, cached briefly to reduce load.
    """
    now = time.time()
    if now - _popular_cache["ts"] < POPULAR_CACHE_TTL and _popular_cache["data"]:
        return _popular_cache["data"][:limit]

    movies = (
        db.query(models.Movie)
        .order_by(models.Movie.average_rating.desc())
        .limit(limit)
        .all()
    )
    _popular_cache["data"] = movies
    _popular_cache["ts"] = now
    return movies

def get_similar_movies_by_genre(db: Session, movie: models.Movie, limit: int = 5) -> List[models.Movie]:
    """
    Simple similarity by first genre token (string contains).
    TODO: Mid-term improvement: use a normalized genre association table + indexes / Postgres JSONB + GIN / vector search.
    """
    if not movie or not movie.genres:
        return []

    first_genre = movie.genres.split("|")[0].strip()
    if not first_genre:
        return []

    similar = (
        db.query(models.Movie)
        .filter(models.Movie.genres.contains(first_genre), models.Movie.movie_id != movie.movie_id)
        .order_by(models.Movie.average_rating.desc())
        .limit(limit)
        .all()
    )
    return similar
