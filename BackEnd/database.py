import os
from sqlalchemy import create_engine, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import OperationalError
import time
from dotenv import load_dotenv
from settings import settings
from logging_config import get_logger
from sqlalchemy import event

# Load environment variables from BackEnd/.env explicitly through settings.py
load_dotenv()

# Configure logging
logger = get_logger(__name__)

# Get database URL from environment variables
SQLALCHEMY_DATABASE_URL = settings.DATABASE_URL
logger.info(f"Booting with DATABASE_URL: {SQLALCHEMY_DATABASE_URL}")

# NEW: Validate DATABASE_URL
def validate_database_url(url: str) -> str:
    """Ensure the DATABASE_URL is valid for SQLAlchemy."""
    valid_protocols = ("sqlite://", "postgresql://", "mysql://", "oracle://")
    if not any(url.startswith(protocol) for protocol in valid_protocols):
        logger.warning(f"Invalid DATABASE_URL: {url}. Falling back to SQLite.")
        return "sqlite:///./BackEnd/test.db"
    return url

SQLALCHEMY_DATABASE_URL = validate_database_url(settings.DATABASE_URL)

# --- NEW: robust SQLite path resolution -------------------------------------
def _resolve_sqlite_url(url: str) -> str:
    """Return a normalized absolute SQLite database URL."""
    try:
        prefix = "sqlite:///"
        if not url.startswith(prefix):
            return url
        rel_path = url[len(prefix):]
        if rel_path.replace("\\", "/").startswith("./BackEnd/"):
            repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            abs_path = os.path.abspath(os.path.join(repo_root, rel_path[2:]))
        else:
            backend_dir = os.path.dirname(os.path.abspath(__file__))
            abs_path = os.path.abspath(os.path.join(backend_dir, rel_path.lstrip("./")))
        abs_path = abs_path.replace("\\", "/")
        return f"sqlite:///{abs_path}"
    except Exception as e:
        logger.warning(f"SQLite URL resolution failed, using original URL. Error: {e}")
        return url

# Configure engine based on database type
if SQLALCHEMY_DATABASE_URL.startswith("postgresql"):
    # Enforce Postgres-only mode: no fallback to SQLite
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_size=5,
        max_overflow=5,
        echo=False,
        connect_args={
            "sslmode": "require",
            "connect_timeout": 5
        }
    )
    logger.info("Using PostgreSQL engine (Supabase)")
else:
    SQLALCHEMY_DATABASE_URL = _resolve_sqlite_url(SQLALCHEMY_DATABASE_URL)
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        connect_args={
            "check_same_thread": False,
            "timeout": 30
        },
        pool_pre_ping=True,
        pool_recycle=3600,
        echo=False
    )
    logger.info("Using SQLite engine (development mode)")

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
Base = declarative_base()


def get_db():
    """Yield a DB session; in Postgres mode, do NOT fallback to SQLite.
    This ensures consistent behavior and avoids silent environment switching.
    """
    db = SessionLocal()
    try:
        # Quick connectivity probe
        db.execute(text("SELECT 1"))
        yield db
    except Exception as e:
        logger.error(f"Database error: {e}")
        db.rollback()
        # If we are in Postgres mode, raise immediately (no fallback)
        if SQLALCHEMY_DATABASE_URL.startswith("postgresql"):
            raise
        else:
            # SQLite mode: re-raise too to surface issues during development
            raise
    finally:
        db.close()


def get_db_connection():
    """Return a low-level DB-API connection for compatibility with legacy tests.
    This uses the SQLAlchemy engine to acquire a raw connection and should only be
    used in test utilities that require a psycopg2-like connection object.
    """
    return engine.raw_connection()