from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path

# Resolve BackEnd directory to always load the correct .env for backend runtime
BACKEND_DIR = Path(__file__).resolve().parent

class Settings(BaseSettings):
    # Configuration for environment loading and ignoring unknown env vars (e.g., VITE_* from frontend)
    # Force using BackEnd/.env so DATABASE_URL for Postgres is always discovered correctly.
    model_config = SettingsConfigDict(env_file=str(BACKEND_DIR / ".env"), env_file_encoding="utf-8", extra="ignore")
    
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    DATABASE_URL: str = "sqlite:///./BackEnd/test.db"
    SUPABASE_URL: Optional[str] = None
    SUPABASE_SERVICE_ROLE_KEY: Optional[str] = None
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
    ]

settings = Settings()