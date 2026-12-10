"""Shared FastAPI dependencies."""

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import AuthError
from app.core.security import decode_access_token
from app.db.models import User
from app.db.session import get_db

_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)
) -> User:
    """Reads 'Authorization: Bearer <jwt>' and returns the logged-in user."""
    if creds is None:
        raise AuthError("Not authenticated.")
    user = db.get(User, decode_access_token(creds.credentials))
    if user is None:
        raise AuthError("User no longer exists.")
    return user
