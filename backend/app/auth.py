"""JWT authentication helpers for the CampusPilot API."""
from datetime import datetime, timedelta, timezone
import os
import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from .services.store import store

ALGORITHM = "HS256"
TOKEN_EXPIRY_HOURS = 24
security = HTTPBearer(auto_error=False)

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())

def create_access_token(user_id: str) -> str:
    secret = os.getenv("JWT_SECRET", "change-this-development-secret")
    payload = {"sub": user_id, "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_EXPIRY_HOURS)}
    return jwt.encode(payload, secret, algorithm=ALGORITHM)

def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(security)):
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Please sign in to continue")
    try:
        secret = os.getenv("JWT_SECRET", "change-this-development-secret")
        payload = jwt.decode(credentials.credentials, secret, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        user = store.get("users", user_id) if user_id else None
    except (JWTError, ValueError):
        user = None
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Your session has expired")
    return user
