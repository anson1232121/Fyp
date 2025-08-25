from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime
import logging
import time
from database import get_db
import models
from routers.auth import get_current_user
from cache_manager import cache, cached, invalidate_cache_pattern

# Configure logging
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/interactions", tags=["interactions"])


@router.post("/")
def create_interaction(interaction: models.InteractionCreate, current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Create or upsert a user interaction with optional idempotency.
    If client_id is provided, the request becomes idempotent per (user_id, client_id, action_type).
    Otherwise, it falls back to upserting by (user_id, movie_id, action_type).
    """
    max_retries = 3
    retry_delay = 0.1
    
    for attempt in range(max_retries):
        try:
            logger.info(f"Creating interaction for user {current_user.id}, movie {interaction.movie_id}, action {interaction.action_type} (attempt {attempt + 1})")
            
            # Validate movie exists
            movie = db.query(models.Movie).filter(models.Movie.movie_id == interaction.movie_id).first()
            if not movie:
                logger.warning(f"Movie {interaction.movie_id} not found")
                raise HTTPException(status_code=404, detail="Movie not found")
            
            # If client_id provided, first check idempotent duplicate
            if interaction.client_id:
                existing_client = db.query(models.Interaction).filter(
                    models.Interaction.user_id == current_user.id,
                    models.Interaction.client_id == interaction.client_id,
                    models.Interaction.action_type == interaction.action_type
                ).first()
                if existing_client:
                    logger.info(f"Idempotent interaction detected (client_id={interaction.client_id}), returning existing {existing_client.id}")
                    return existing_client
            
            # Check if interaction already exists by (user, movie, action)
            existing = db.query(models.Interaction).filter(
                models.Interaction.user_id == current_user.id,
                models.Interaction.movie_id == interaction.movie_id,
                models.Interaction.action_type == interaction.action_type
            ).first()
            
            if existing:
                # Update existing interaction
                logger.info(f"Updating existing interaction {existing.id}")
                existing.value = interaction.value
                existing.timestamp = datetime.utcnow()
                # Optionally attach client_id if newly provided
                if interaction.client_id and not existing.client_id:
                    existing.client_id = interaction.client_id
                db.commit()
                db.refresh(existing)
                
                # Invalidate related cache entries
                invalidate_cache_pattern(f"*user_{current_user.id}*")
                invalidate_cache_pattern(f"*movie_{interaction.movie_id}*")
                invalidate_cache_pattern("*popular*")
                invalidate_cache_pattern("*recommend*")
                
                return existing
            else:
                # Create new interaction
                logger.info(f"Creating new interaction")
                db_interaction = models.Interaction(
                    user_id=current_user.id,
                    movie_id=interaction.movie_id,
                    action_type=interaction.action_type,
                    value=interaction.value,
                    client_id=interaction.client_id
                )
                db.add(db_interaction)
                db.commit()
                db.refresh(db_interaction)
                
                # Invalidate related cache entries
                invalidate_cache_pattern(f"*user_{current_user.id}*")
                invalidate_cache_pattern(f"*movie_{interaction.movie_id}*")
                invalidate_cache_pattern("*popular*")
                invalidate_cache_pattern("*recommend*")
                
                logger.info(f"Successfully created interaction {db_interaction.id}")
                return db_interaction
                
        except HTTPException:
            db.rollback()
            raise
        except Exception as e:
            db.rollback()
            error_msg = str(e).lower()
            
            # Check if it's a database lock error and we can retry
            if ("database is locked" in error_msg or "database locked" in error_msg) and attempt < max_retries - 1:
                logger.warning(f"Database lock detected while creating interaction, retrying in {retry_delay}s (attempt {attempt + 1}/{max_retries})")
                time.sleep(retry_delay)
                retry_delay *= 2  # Exponential backoff
                continue
            else:
                logger.error(f"Failed to create interaction after {attempt + 1} attempts: {str(e)}")
                raise HTTPException(status_code=500, detail=f"Failed to create interaction: {str(e)}")


@router.get("/{user_id}", response_model=List[models.InteractionResponse])
@cached(ttl=300)  # Cache for 5 minutes
def get_interactions(user_id: int, db: Session = Depends(get_db)):
    """Retrieve all interactions for a given user id."""
    interactions = db.query(models.Interaction).filter(models.Interaction.user_id == user_id).all()
    return interactions