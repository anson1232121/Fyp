from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from pydantic import BaseModel
from datetime import datetime, timedelta
from typing import Optional
from jose import jwt, JWTError
from passlib.context import CryptContext

from database import SessionLocal, get_db
import models
from settings import settings

# NEW: robust retry for transient DB errors
import time
from sqlalchemy.exc import OperationalError

router = APIRouter(prefix="/auth", tags=["auth"])

# OAuth2 scheme
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")

# Password hashing context
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class Token(BaseModel):
    """Response schema for access token issuance."""
    access_token: str
    token_type: str


class TokenData(BaseModel):
    """Token payload data for current user retrieval."""
    email: Optional[str] = None


# get_db function is now imported from database.py


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify provided password against stored hash."""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Hash the user provided password for storage."""
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a signed JWT access token with expiration."""
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt


async def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> models.User:
    """Decode JWT token and fetch the corresponding user entity."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
        token_data = TokenData(email=email)
    except JWTError:
        raise credentials_exception
    user = db.query(models.User).filter(models.User.email == token_data.email).first()
    if user is None:
        raise credentials_exception
    return user


async def get_current_user_optional(request: Request, db: Session = Depends(get_db)) -> Optional[models.User]:
    """Return current user if a valid Bearer token is provided; otherwise return None.
    This helper enables endpoints to personalize responses (e.g., liked_by_me) without requiring authentication.
    """
    auth = request.headers.get("Authorization")
    if not auth or not auth.lower().startswith("bearer "):
        return None
    token = auth.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        email: Optional[str] = payload.get("sub")
        if not email:
            return None
    except JWTError:
        return None
    user = db.query(models.User).filter(models.User.email == email).first()
    return user


@router.post("/register", response_model=models.UserResponse)
def register(user: models.UserCreate, db: Session = Depends(get_db)):
    """Register a new user with hashed password and return the profile.
    Validates both email and username are unique and stores password_hash.
    Includes a retry loop to gracefully handle transient SQLite 'database is locked' errors.
    """
    # Check if email or username is already registered
    if db.query(models.User).filter(models.User.email == user.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    if db.query(models.User).filter(models.User.username == user.username).first():
        raise HTTPException(status_code=400, detail="Username already taken")

    # Create and add user entity
    hashed = get_password_hash(user.password)
    db_user = models.User(email=user.email, username=user.username, password_hash=hashed)
    db.add(db_user)

    # Commit with retry on transient lock
    max_retries = 5
    delay = 0.1
    for attempt in range(max_retries):
        try:
            db.commit()
            break
        except OperationalError as e:
            # Retry only on lock-related errors
            if ("database is locked" in str(e).lower() or "database locked" in str(e).lower()) and attempt < max_retries - 1:
                db.rollback()
                time.sleep(delay)
                delay *= 2
                continue
            db.rollback()
            raise HTTPException(status_code=500, detail="Database is busy, please try again.")
        except Exception:
            db.rollback()
            raise

    # Refresh and return
    db.refresh(db_user)
    return db_user


@router.post("/token", response_model=Token)
async def login_for_access_token(
    form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)
):
    """Issue an access token upon successful email/password verification."""
    user = db.query(models.User).filter(models.User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_access_token(data={"sub": user.email})
    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/users/me", response_model=models.UserResponse)
@router.get("/users/me/", response_model=models.UserResponse)
async def read_users_me(current_user: models.User = Depends(get_current_user)):
    """Return the currently authenticated user profile."""
    return current_user