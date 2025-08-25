from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List, Optional
import time
import threading
from logging_config import get_logger
import json
import asyncio

from cache_manager import invalidate_cache_pattern, cached
from database import get_db, SessionLocal
import models
from routers.auth import get_current_user, get_current_user_optional
from websocket_manager import connection_manager, WriteConfirmation

logger = get_logger(__name__)
router = APIRouter(prefix="/comments", tags=["comments"])


def _attach_like_counts(db: Session, comments: List[models.Comment]) -> None:
    """Attach like_count to each comment object in-place for response serialization from comment_stats table."""
    if not comments:
        return
    ids = [c.id for c in comments]
    # Read from comment_stats table for better performance
    counts = dict(
        db.query(models.CommentStats.comment_id, models.CommentStats.like_count)
        .filter(models.CommentStats.comment_id.in_(ids))
        .all()
    )
    for c in comments:
        setattr(c, "like_count", int(counts.get(c.id, 0)))


def _attach_liked_by_me(db: Session, comments: List[models.Comment], user_id: Optional[int]) -> None:
    """Attach liked_by_me flag in-place for the given user id."""
    if not comments or not user_id:
        return
    ids = [c.id for c in comments]
    liked = set(
        cid for (cid,) in db.query(models.CommentLike.comment_id)
        .filter(
            models.CommentLike.comment_id.in_(ids),
            models.CommentLike.user_id == user_id,
        )
        .all()
    )
    for c in comments:
        setattr(c, "liked_by_me", c.id in liked)


@router.post("", status_code=202)
def create_comment(
    comment: models.CommentCreateIdem,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Accept comment creation with idempotency (client_id) and return 202 ACK.
    The actual DB write is performed asynchronously; a WebSocket confirmation will be pushed.
    """
    # Fast idempotency short-circuit: if same client_id already exists, ACK and return
    exists = (
        db.query(models.Comment)
        .filter(
            models.Comment.user_id == current_user.id,
            models.Comment.client_id == comment.client_id,
            models.Comment.movie_id == comment.movie_id,
        )
        .first()
    )
    if exists:
        # Already created previously; send confirmation again for robustness
        try:
            threading.Thread(
                target=lambda: asyncio.run(connection_manager.send_write_confirmation(
                    current_user.id,
                    WriteConfirmation(event_type="comment_created", client_id=comment.client_id, resource_id=exists.id, success=True),
                )),
                daemon=True,
            ).start()
        except Exception:
            pass
        return {"ack": True, "client_id": comment.client_id}

    # Fire-and-forget background task to persist and notify
    def _persist_and_notify():
        try:
            with SessionLocal() as s:
                # Double-check idempotency in task
                dup = (
                    s.query(models.Comment)
                    .filter(
                        models.Comment.user_id == current_user.id,
                        models.Comment.client_id == comment.client_id,
                        models.Comment.movie_id == comment.movie_id,
                    ).first()
                )
                if dup:
                    c = dup
                else:
                    c = models.Comment(
                        user_id=current_user.id,
                        movie_id=comment.movie_id,
                        content=comment.content,
                        client_id=comment.client_id,
                    )
                    s.add(c)
                    s.commit()
                    s.refresh(c)
                # Invalidate caches
                invalidate_cache_pattern(f"*movie_{comment.movie_id}*")
                invalidate_cache_pattern(f"*comments*")
                # Send confirmation via WS
                try:
                    asyncio.run(connection_manager.send_write_confirmation(
                        current_user.id,
                        WriteConfirmation(event_type="comment_created", client_id=comment.client_id, resource_id=c.id, success=True),
                    ))
                except Exception as e:
                    logger.warning(f"WS confirmation failed: {e}")
        except Exception as e:
            logger.error(f"Persist comment failed: {e}")
            try:
                asyncio.run(connection_manager.send_write_confirmation(
                    current_user.id,
                    WriteConfirmation(event_type="comment_created", client_id=comment.client_id, success=False, error_message=str(e)),
                ))
            except Exception:
                pass

    threading.Thread(target=_persist_and_notify, daemon=True).start()
    return Response(content=json.dumps({"ack": True, "client_id": comment.client_id}), media_type="application/json")


@router.get("/{movie_id}", response_model=List[models.CommentResponse])
@cached(ttl=300)
def get_comments(movie_id: int, db: Session = Depends(get_db), current_user_opt: Optional[models.User] = Depends(get_current_user_optional)):
    """Retrieve all comments for a movie, newest first, including like_count and liked_by_me."""
    comments = (
        db.query(models.Comment)
        .filter(models.Comment.movie_id == movie_id)
        .order_by(models.Comment.timestamp.desc())
        .all()
    )
    _attach_like_counts(db, comments)
    _attach_liked_by_me(db, comments, getattr(current_user_opt, "id", None))
    return comments


@router.get("/{movie_id}/paged", response_model=models.CommentListResponse)
def get_comments_paged(
    movie_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user_opt: Optional[models.User] = Depends(get_current_user_optional),
):
    """Retrieve paginated comments for a movie, ordered by newest first, including like_count and liked_by_me."""
    q = db.query(models.Comment).filter(models.Comment.movie_id == movie_id)
    total = q.count()
    items = (
        q.order_by(models.Comment.timestamp.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    _attach_like_counts(db, items)
    _attach_liked_by_me(db, items, getattr(current_user_opt, "id", None))
    return models.CommentListResponse(items=items, total=total)


@router.delete("/{comment_id}")
def delete_comment(
    comment_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Delete a comment by ID; only the author can delete their comment."""
    comment = db.query(models.Comment).filter(models.Comment.id == comment_id).first()
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    if comment.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not allowed to delete this comment")

    try:
        movie_id = comment.movie_id
        db.delete(comment)
        db.commit()
        invalidate_cache_pattern(f"*movie_{movie_id}*")
        invalidate_cache_pattern(f"*comments*")
        return {"message": "Comment deleted"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to delete comment: {e}")


@router.post("/{comment_id}/like", status_code=202)
def like_comment(
    comment_id: int,
    like_req: models.CommentLikeIdem,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Accept comment like with idempotency (client_id) and return 202 ACK.
    The actual DB write is performed asynchronously; a WebSocket confirmation will be pushed.
    """
    # Fast idempotency short-circuit: if same client_id already exists, ACK and return
    exists = (
        db.query(models.CommentLike)
        .filter(
            models.CommentLike.user_id == current_user.id,
            models.CommentLike.client_id == like_req.client_id,
            models.CommentLike.comment_id == comment_id,
        )
        .first()
    )
    if exists:
        # Already liked previously; send confirmation again for robustness
        try:
            threading.Thread(
                target=lambda: asyncio.run(connection_manager.send_write_confirmation(
                    current_user.id,
                    WriteConfirmation(event_type="comment_liked", client_id=like_req.client_id, resource_id=exists.id, success=True),
                )),
                daemon=True,
            ).start()
        except Exception:
            pass
        return {"ack": True, "client_id": like_req.client_id}

    # Fire-and-forget background task to persist and notify
    def _persist_and_notify():
        try:
            with SessionLocal() as s:
                # Double-check idempotency in task
                dup = (
                    s.query(models.CommentLike)
                    .filter(
                        models.CommentLike.user_id == current_user.id,
                        models.CommentLike.client_id == like_req.client_id,
                        models.CommentLike.comment_id == comment_id,
                    ).first()
                )
                if dup:
                    like_obj = dup
                else:
                    like_obj = models.CommentLike(
                        user_id=current_user.id,
                        comment_id=comment_id,
                        client_id=like_req.client_id,
                    )
                    s.add(like_obj)
                    s.commit()
                    s.refresh(like_obj)
                # Invalidate caches
                invalidate_cache_pattern(f"*comments*")
                # Send confirmation via WS
                try:
                    asyncio.run(connection_manager.send_write_confirmation(
                        current_user.id,
                        WriteConfirmation(event_type="comment_liked", client_id=like_req.client_id, resource_id=like_obj.id, success=True),
                    ))
                except Exception as e:
                    logger.warning(f"WS confirmation failed: {e}")
        except Exception as e:
            logger.error(f"Persist comment like failed: {e}")
            try:
                asyncio.run(connection_manager.send_write_confirmation(
                    current_user.id,
                    WriteConfirmation(event_type="comment_liked", client_id=like_req.client_id, success=False, error_message=str(e)),
                ))
            except Exception:
                pass

    threading.Thread(target=_persist_and_notify, daemon=True).start()
    return Response(content=json.dumps({"ack": True, "client_id": like_req.client_id}), media_type="application/json")


@router.post("/{comment_id}/unlike", status_code=202)
def unlike_comment(
    comment_id: int,
    unlike_req: models.CommentLikeIdem,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Accept comment unlike with idempotency (client_id) and return 202 ACK.
    The actual DB write is performed asynchronously; a WebSocket confirmation will be pushed.
    """
    # Fast idempotency short-circuit: if same client_id already processed, ACK and return
    exists = (
        db.query(models.CommentLike)
        .filter(
            models.CommentLike.user_id == current_user.id,
            models.CommentLike.client_id == unlike_req.client_id,
            models.CommentLike.comment_id == comment_id,
        )
        .first()
    )
    if not exists:
        # Already processed or never existed; send confirmation for robustness
        try:
            threading.Thread(
                target=lambda: asyncio.run(connection_manager.send_write_confirmation(
                    current_user.id,
                    WriteConfirmation(event_type="comment_unliked", client_id=unlike_req.client_id, success=True),
                )),
                daemon=True,
            ).start()
        except Exception:
            pass
        return {"ack": True, "client_id": unlike_req.client_id}

    # Fire-and-forget background task to persist and notify
    def _persist_and_notify():
        try:
            with SessionLocal() as s:
                # Find and delete the like
                like_to_delete = (
                    s.query(models.CommentLike)
                    .filter(
                        models.CommentLike.user_id == current_user.id,
                        models.CommentLike.client_id == unlike_req.client_id,
                        models.CommentLike.comment_id == comment_id,
                    ).first()
                )
                if like_to_delete:
                    s.delete(like_to_delete)
                    s.commit()
                # Invalidate caches
                invalidate_cache_pattern(f"*comments*")
                # Send confirmation via WS
                try:
                    asyncio.run(connection_manager.send_write_confirmation(
                        current_user.id,
                        WriteConfirmation(event_type="comment_unliked", client_id=unlike_req.client_id, success=True),
                    ))
                except Exception as e:
                    logger.warning(f"WS confirmation failed: {e}")
        except Exception as e:
            logger.error(f"Persist comment unlike failed: {e}")
            try:
                asyncio.run(connection_manager.send_write_confirmation(
                    current_user.id,
                    WriteConfirmation(event_type="comment_unliked", client_id=unlike_req.client_id, success=False, error_message=str(e)),
                ))
            except Exception:
                pass

    threading.Thread(target=_persist_and_notify, daemon=True).start()
    return Response(content=json.dumps({"ack": True, "client_id": unlike_req.client_id}), media_type="application/json")