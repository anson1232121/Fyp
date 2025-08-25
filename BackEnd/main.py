# Backend/main.py
from __future__ import annotations

import json
import logging
import sys
import os
import time
from contextlib import asynccontextmanager
from typing import Optional, Dict, List

from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

# 確保相對 import 可用
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# 本地模組
import models
from database import SessionLocal, engine, get_db  # 注意：不要在這裡 create_all
from settings import settings
from cache_manager import cached
from websocket_manager import connection_manager  # global WS connection manager

# 服務/工具/Schema
from utils.auth import verify_token_and_get_email
from schemas.ws import ChatMessage, ChatReply
from models import MovieResponse, Movie, Interaction, User
from services.recommendation import get_popular_movies, get_similar_movies_by_genre

# 路由
from routers import auth, movies, interactions, comments, recommend, users

# 外部：推薦器工廠
from recommender_factory import recommender_factory

# ------------------------------------------------------------------------------
# Logging
# ------------------------------------------------------------------------------
from logging_config import setup_logging_from_env, get_logger

# Setup centralized logging configuration
setup_logging_from_env()
log = get_logger("app")

# ------------------------------------------------------------------------------
# FastAPI lifespan（取代 @app.on_event("startup")）
# ------------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Starting up recommendation system...")

    # 建置索引（idempotent, with retry to avoid transient SQLite locks）
    try:
        max_attempts = 5
        delay = 0.2
        for attempt in range(max_attempts):
            try:
                with engine.begin() as conn:
                    conn.execute(text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS uix_user_movie_action ON interactions(user_id, movie_id, action_type)"
                    ))
                    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_interactions_user ON interactions(user_id)"))
                    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_interactions_movie ON interactions(movie_id)"))
                    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_comments_movie_time ON comments(movie_id, timestamp)"))
                    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_movies_like ON movies(like_count)"))
                    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_movies_view ON movies(view_count)"))

                    # Ensure comments.client_id column exists and unique index (environment aware)
                    db_type = engine.dialect.name
                    if db_type == "sqlite":
                        # SQLite doesn't support IF NOT EXISTS for ADD COLUMN reliably across versions
                        try:
                            conn.execute(text("ALTER TABLE comments ADD COLUMN client_id TEXT"))
                        except Exception as e:
                            # Ignore if column already exists
                            if "duplicate column name" not in str(e).lower():
                                raise
                        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uix_comment_user_client ON comments(user_id, client_id)"))
                        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_comment_client_id ON comments(client_id)"))
                    else:
                        # PostgreSQL path
                        try:
                            conn.execute(text("ALTER TABLE IF EXISTS comments ADD COLUMN IF NOT EXISTS client_id TEXT"))
                        except Exception:
                            pass
                        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uix_comment_user_client ON comments(user_id, client_id)"))
                        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_comment_client_id ON comments(client_id)"))
                log.info("Indexes ensured.")
                break
            except Exception as e:
                msg = str(e).lower()
                if ("database is locked" in msg or "database locked" in msg) and attempt < max_attempts - 1:
                    log.warning(f"DB locked while ensuring indexes, retrying in {delay}s (attempt {attempt + 1}/{max_attempts})")
                    time.sleep(delay)
                    delay *= 2
                    continue
                raise
    except Exception as e:
        log.error(f"Failed to ensure DB indexes: {e}")

    # 預載推薦器（避免冷啟動, with retry for DB lock）
    try:
        max_attempts = 3
        delay = 0.3
        for attempt in range(max_attempts):
            try:
                with SessionLocal() as db:
                    log.info("Initializing hybrid recommender...")
                    recommender_factory.initialize_recommender("hybrid", db)
                    log.info("Hybrid recommender initialized successfully.")
                log.info("Recommender warmup completed.")
                break
            except Exception as e:
                msg = str(e).lower()
                if ("database is locked" in msg or "database locked" in msg) and attempt < max_attempts - 1:
                    log.warning(f"DB locked during recommender warmup, retrying in {delay}s (attempt {attempt + 1}/{max_attempts})")
                    time.sleep(delay)
                    delay *= 2
                    continue
                raise
    except Exception as e:
        log.error(f"Recommender warmup failed: {e}")
        log.warning("System will continue without pre-loaded models.")

    yield  # ---- Application runs here ----

    # 可在這裡釋放資源（目前不需要）


# ------------------------------------------------------------------------------
# App 初始化
# ------------------------------------------------------------------------------
app = FastAPI(
    title="Movie Recommender API",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS（確保是 list）
cors_origins = settings.CORS_ORIGINS
if isinstance(cors_origins, str):
    # 允許用逗號分隔的字串
    cors_origins = [o.strip() for o in cors_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins or ["http://localhost:5173", "http://localhost:5174"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 掛載路由
app.include_router(auth.router)
app.include_router(movies.router)
app.include_router(interactions.router)
app.include_router(comments.router)
app.include_router(recommend.router)
app.include_router(users.router)

# ------------------------------------------------------------------------------
# WebSocket（使用 query 參數 token，更安全；加上節流與長度限制）
# ------------------------------------------------------------------------------
# In-memory simple session history store (can be replaced by DB/Redis)
_session_history: Dict[str, List[Dict[str, str]]] = {}

# Helper: build markdown rationale text for recommendations
def _build_rationale_markdown(user_input: str, movies: List[Movie]) -> str:
    """Compose a concise markdown explanation for why these movies are recommended.
    This is a lightweight heuristic; can be replaced by a proper LLM call later.
    """
    bullets = []
    for m in movies:
        g = (m.genres or '').replace('|', ', ')
        bullets.append(f"- **{m.title}** — Genres: {g} • Rating: {m.average_rating or 0:.1f}")
    prefix = f"You asked: '{user_input}'. Based on your recent interactions and genre affinity, here are curated picks:\n"
    return prefix + "\n".join(bullets)

# New: LLM rationale generator with context
def _llm_rationale_with_context(user_input: str, movies: List[Movie], session_id: Optional[str]) -> str:
    """Generate a markdown rationale using an LLM with chat history context.
    - Falls back to the heuristic rationale when OpenAI is not available or API key is missing.
    - Includes a structured summary of the recommended movies to ground the model.
    """
    try:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY not set")
        # Lazy import to avoid hard dependency if not installed
        import openai  # type: ignore
        openai.api_key = api_key

        # Prepare movies context
        movie_lines = []
        for m in movies:
            genres = (m.genres or '').replace('|', ', ')
            movie_lines.append(f"- {m.title} (Genres: {genres}, Rating: {m.average_rating or 0:.1f})")
        movies_context = "\n".join(movie_lines) if movie_lines else "- (no movies available)"

        # Build system prompt
        system_prompt = (
            "You are a senior movie recommendation assistant. "
            "Given a user's request and a list of candidate movies, respond in markdown with: "
            "1) A concise overview of the recommendation strategy, 2) A numbered list of top picks with one-sentence reasons, "
            "3) A short closing tip. Be friendly, precise, and avoid hallucinations. Only reference movies provided below."
        )

        # Prepare limited chat history for context (last 6 turns max)
        history_msgs: List[Dict[str, str]] = []
        if session_id and session_id in _session_history:
            history = _session_history[session_id][-12:]  # up to last 12 role-content pairs
            for h in history:
                role = h.get("role", "user")
                content = h.get("content", "")
                if role in ("user", "assistant") and content:
                    history_msgs.append({"role": role, "content": content})

        messages = (
            [{"role": "system", "content": system_prompt}] +
            history_msgs +
            [{
                "role": "user",
                "content": (
                    "User request: " + user_input + "\n\n" +
                    "Candidate movies to consider (title, genres, rating):\n" + movies_context + "\n\n" +
                    "Please explain the picks clearly in markdown."
                ),
            }]
        )

        # Call OpenAI ChatCompletion
        resp = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=messages,
            temperature=0.6,
            max_tokens=500,
        )
        return resp.choices[0].message["content"].strip()
    except Exception as e:
        # On any error, return heuristic explanation
        log.debug(f"LLM rationale fallback due to: {e}")
        return _build_rationale_markdown(user_input, movies)

# ----------------------------------------------------------------------------
# WebSocket (use query token; throttling + length limit; now returns movie cards)
# ----------------------------------------------------------------------------
MAX_MSG_LEN = 512       # 每則訊息長度上限
MIN_INTERVAL_MS = 300   # 節流：每 300ms 才允許一則

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()

    token = websocket.query_params.get("token", "public")
    last_ts = 0.0

    # session id from client for chat history
    session_id = websocket.query_params.get("session_id")

    # 已登入：驗證 JWT，取得 email
    email: Optional[str] = None
    user_id: Optional[int] = None
    if token != "public":
        email = verify_token_and_get_email(token)
        if not email:
            await websocket.send_text(ChatReply(content="Invalid or expired token").model_dump_json())
            await websocket.close()
            return
        # map to user id and register connection
        with SessionLocal() as db:
            u = db.query(User).filter(User.email == email).first()
            if u:
                user_id = u.id
                await connection_manager.connect_user(websocket, user_id)
    elif session_id:
        # register anonymous session
        await connection_manager.connect_anonymous(websocket, session_id)

    try:
        while True:
            data = await websocket.receive_text()

            # 長度限制
            if len(data) > MAX_MSG_LEN:
                await websocket.send_text(ChatReply(content="Message too long").model_dump_json())
                continue

            # 簡單節流
            now = time.time() * 1000
            if now - last_ts < MIN_INTERVAL_MS:
                await websocket.send_text(ChatReply(content="Too many requests").model_dump_json())
                continue
            last_ts = now

            # 解析 payload
            try:
                msg = ChatMessage.model_validate_json(data)
            except Exception:
                await websocket.send_text(ChatReply(content="Invalid payload").model_dump_json())
                continue

            user_input = (msg.content or "").strip()
            if msg.session_id:
                session_id = msg.session_id

            # Initialize history bucket
            if session_id:
                _session_history.setdefault(session_id, []).append({"role": "user", "content": user_input})

            # 匿名：提供熱門電影（快取），附卡片
            if token == "public":
                with SessionLocal() as db:
                    movies_ = get_popular_movies(db, limit=5)
                    # Use LLM-based rationale when possible, fallback otherwise
                    reply_text = _llm_rationale_with_context(user_input, movies_, session_id)
                    payload = ChatReply(
                        content=reply_text,
                        movies=[MovieResponse.model_validate(m) for m in movies_],
                        session_id=session_id,
                    )
                await websocket.send_text(payload.model_dump_json())
                if session_id:
                    _session_history[session_id].append({"role": "assistant", "content": reply_text})
                continue

            # 已登入：用最近互動 + 類型簡單相似，附卡片
            with SessionLocal() as db:
                user = db.query(User).filter(User.email == email).first()
                if not user:
                    await websocket.send_text(ChatReply(content="User not found").model_dump_json())
                    await websocket.close()
                    return

                recent = (
                    db.query(Interaction)
                    .filter(Interaction.user_id == user.id)
                    .order_by(Interaction.timestamp.desc())
                    .limit(5)
                    .all()
                )

                if not recent:
                    movies_ = get_popular_movies(db, limit=5)
                    reply_text = _llm_rationale_with_context(user_input, movies_, session_id)
                    payload = ChatReply(
                        content=reply_text,
                        movies=[MovieResponse.model_validate(m) for m in movies_],
                        session_id=session_id,
                    )
                    await websocket.send_text(payload.model_dump_json())
                    if session_id:
                        _session_history[session_id].append({"role": "assistant", "content": reply_text})
                    continue

                latest_movie_id = recent[0].movie_id
                latest_movie = db.query(Movie).filter(Movie.movie_id == latest_movie_id).first()
                similar = get_similar_movies_by_genre(db, latest_movie, limit=5)
                if not similar:
                    similar = get_popular_movies(db, limit=5)

                reply_text = _llm_rationale_with_context(user_input, similar, session_id)
                payload = ChatReply(
                    content=reply_text,
                    movies=[MovieResponse.model_validate(m) for m in similar],
                    session_id=session_id,
                )
                await websocket.send_text(payload.model_dump_json())
                if session_id:
                    _session_history[session_id].append({"role": "assistant", "content": reply_text})

    except WebSocketDisconnect:
        # 可加入統計/清理
        if user_id is not None:
            try:
                await connection_manager.disconnect_user(websocket, user_id)
            except Exception:
                pass
        elif session_id:
            try:
                await connection_manager.disconnect_anonymous(session_id)
            except Exception:
                pass
        pass
    except Exception as e:
        log.exception(f"[WS] error: {e}")
        try:
            await websocket.send_text(ChatReply(content="Connection error").model_dump_json())
        except Exception:
            pass

# ------------------------------------------------------------------------------
# 健康檢查（含 DB 與推薦器狀態）
# ------------------------------------------------------------------------------
@app.get("/healthz")
def healthz():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_type = engine.dialect.name
        # 嘗試檢查推薦器是否可取
        hybrid_ready = False
        try:
            hybrid_ready = bool(recommender_factory.get_recommender("hybrid"))
        except Exception:
            hybrid_ready = False
        return {"ok": True, "db": db_type, "recommender_hybrid_ready": hybrid_ready}
    except Exception:
        return {"ok": False, "error": "db_unreachable"}

# ------------------------------------------------------------------------------
# 評估 / 效能（保留你原本的端點 + cache）
# ------------------------------------------------------------------------------
@app.get("/evaluate")
@cached(ttl=1800)
def evaluate_recommender_system(db: Session = Depends(get_db)):
    try:
        from evaluation import evaluator
        recommender_factory.initialize_recommender('hybrid', db)
        rec = recommender_factory.get_recommender('hybrid')
        results = evaluator.evaluate_recommender(db, rec)
        return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Evaluation failed: {str(e)}")

@app.get("/evaluate/compare")
@cached(ttl=3600)
def compare_algorithms(db: Session = Depends(get_db)):
    try:
        from evaluation import evaluator
        results = {}
        for algo in ['content', 'cf', 'hybrid']:
            log.info(f"Evaluating {algo} algorithm...")
            recommender_factory.initialize_recommender(algo, db)
            rec = recommender_factory.get_recommender(algo)
            results[algo] = evaluator.evaluate_recommender(db, rec)
        return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Algorithm comparison failed: {str(e)}")

@app.get("/performance/stats")
@cached(ttl=300)
def get_performance_stats():
    try:
        from evaluation import performance_monitor
        return performance_monitor.get_performance_stats()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Performance stats failed: {str(e)}")

# ------------------------------------------------------------------------------
# 開發本地啟動
# ------------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
