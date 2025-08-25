# Backend/utils/auth.py
from typing import Optional
from jose import jwt, JWTError
from settings import settings

def verify_token_and_get_email(token: str) -> Optional[str]:
    """
    Decode JWT and return email (sub). Return None if invalid/expired.
    """
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload.get("sub")
    except JWTError:
        return None
